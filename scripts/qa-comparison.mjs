import { readFile } from 'node:fs/promises';
const fixtureNote='Adapted HTML positive fixture to HTTP-200 JSON {ok:true}; negative HTTP/network fixtures retain their purpose. HTML-200 is separately tested as an error (never confirmed success).';
const aliases={
  'form: empty required fields block POST':'form invalid: no POST',
  'form success: stays on local site with accessible feedback':'form success: original feedback goal',
  'form server-error: stays on local site with accessible feedback':'form server-error: original feedback goal',
  'form network-error: stays on local site with accessible feedback':'form network-error: original feedback goal',
  'form: duplicate submit prevented':'form delayed-double: original duplicate guard goal',
  'form double-submit: stays on local site with accessible feedback':'form delayed-double: original feedback goal'
};
export async function compareBefore(checks, baselinePath=new URL('./fixtures/browser-before.json', import.meta.url)) {
  const baseline=JSON.parse(await readFile(baselinePath,'utf8'));
  if(baseline.checks.length!==91) throw new Error('Immutable BEFORE must contain exactly 91 checks');
  const rows=baseline.checks.map((b,i)=>{
    const target=aliases[b.name] || b.name;
    const matches=checks.filter(c=>c.name===target);
    const c=matches.length===1?matches[0]:null;
    let adaptation='Same assertion/goal and viewport.';
    if(b.name.startsWith('form ') || b.name==='form: duplicate submit prevented') adaptation=fixtureNote;
    if(b.name==='form: malformed phone rejected') adaptation='Exact original checkValidity(abc) assertion retained. May FAIL under approved no-rigid-phone-regex contract; not silently exempted.';
    if(c?.evidence?.scrollRequired===false) adaptation='Conditional original scroll assertion: no scrolling required because table fits. Keyboard-focus traversal remains separately executed.';
    return {id:`B${String(i+1).padStart(3,'0')}`,name:b.name,before:b.pass,executed:!!c,
      after:c?.pass ?? null,afterCheck:target,adaptation,evidence:c?.evidence ?? null};
  });
  return {baselinePath,summary:{total:91,executed:rows.filter(r=>r.executed).length,
    passed:rows.filter(r=>r.after===true).length,failed:rows.filter(r=>r.after===false).length,
    missing:rows.filter(r=>!r.executed).length},rows,
    expanded:checks.filter(c=>!rows.some(r=>r.afterCheck===c.name))};
}
