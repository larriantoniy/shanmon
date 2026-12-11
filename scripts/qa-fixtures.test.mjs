import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FORM_ENDPOINT, requestPolicy, responseFor, gate } from './qa-fixtures.mjs';
import { compareBefore } from './qa-comparison.mjs';
const origin = 'http://127.0.0.1:4178';
test('only exact own origin read requests are permitted through', () => {
  assert.equal(requestPolicy(`${origin}/`, 'GET', origin, 'blocked'), 'local');
  for (const [url, method] of [
    ['https://mc.yandex.ru/tag.js','GET'], ['https://shanmon74.ru/','GET'],
    ['http://127.0.0.1:9999/','GET'], ['http://localhost:4178/','GET'],
    [`${origin}/lead`,'POST'], [FORM_ENDPOINT,'POST'],
    ['https://formspree.io/f/other','POST']
  ]) assert.equal(requestPolicy(url, method, origin, 'blocked'), 'deny');
});
test('only explicit exact form fixture is intercepted, never continued', () => {
  assert.equal(requestPolicy(FORM_ENDPOINT, 'POST', origin, 'success'), 'fixture');
  for (const url of [FORM_ENDPOINT+'?tracking=1', FORM_ENDPOINT+'/', 'https://formspree.io/f/other']) {
    assert.equal(requestPolicy(url, 'POST', origin, 'success'), 'deny');
  }
});
test('acknowledgement and negative fixture contracts remain distinct', () => {
  assert.deepEqual(JSON.parse(responseFor('success').body), {ok:true});
  assert.equal(responseFor('http-error-ok-json').status, 500);
  assert.equal(JSON.parse(responseFor('http-error-ok-json').body).ok, true);
  assert.equal(JSON.parse(responseFor('ok-false').body).ok, false);
  assert.deepEqual(JSON.parse(responseFor('unacknowledged').body), {});
  assert.throws(()=>JSON.parse(responseFor('malformed').body));
  assert.equal(responseFor('html').contentType, 'text/html');
});
test('manual retry fixture transitions only by request index', () => {
  assert.equal(responseFor('retry',1).status,500);
  assert.equal(responseFor('retry',2).status,200);
  assert.equal(JSON.parse(responseFor('retry',2).body).ok,true);
});
test('delayed fixture releases only when explicitly signalled', async () => {
  const g=gate(); let settled=false;
  const p=g.pending.then(()=>{settled=true;});
  await Promise.resolve();
  assert.equal(settled,false);
  g.release(); await p;
  assert.equal(settled,true);
});
test('all 91 original checks get stable ordinal IDs; missing execution is not a pass',async()=>{
  const c=await compareBefore([]);
  assert.equal(c.rows.length,91);
  assert.equal(c.rows[0].id,'B001');
  assert.equal(c.rows[90].id,'B091');
  assert.equal(c.summary.missing,91);
  assert.equal(c.summary.executed,0);
  assert.equal(c.summary.passed,0);
});
test('comparison separates expanded checks and preserves failed original criterion',async()=>{
  const empty=await compareBefore([]);
  const checks=empty.rows.map(r=>({name:r.afterCheck,pass:r.name!=='form: malformed phone rejected'}));
  checks.push({name:'expanded example',pass:true});
  const c=await compareBefore(checks);
  assert.equal(c.summary.executed,91);
  assert.equal(c.summary.passed,90);
  assert.equal(c.summary.failed,1);
  assert.equal(c.expanded.length,1);
  assert.equal(c.rows.find(r=>r.name==='form: malformed phone rejected').after,false);
  assert.match(c.rows.find(r=>r.name==='form success: stays on local site with accessible feedback').adaptation,/HTML.*JSON/);
});
test('duplicate assertion names cannot manufacture a mapped pass',async()=>{
  const c=await compareBefore([{name:'desktop: no document horizontal overflow',pass:true},
    {name:'desktop: no document horizontal overflow',pass:true}]);
  assert.equal(c.summary.executed,0);
});
