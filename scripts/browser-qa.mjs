import { chromium } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { createServer } from 'vite';
import { mkdir, writeFile, readFile, readdir } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import path from 'node:path';
import { requestPolicy, responseFor, gate } from './qa-fixtures.mjs';
import { runForms } from './qa-forms.mjs';
import { runKeyboardAndFallback } from './qa-interactions.mjs';
import { compareBefore } from './qa-comparison.mjs';

// Each run owns its loopback server and ephemeral contexts. No persistent profile.
const label = process.argv[2] || `run-${new Date().toISOString().replaceAll(':', '-')}`;
if (!/^[\w.-]+$/.test(label)) throw new Error('Use an alphanumeric run label');
// Targeted investigation mode: npm run qa -- <label> --only="landscape|form retry".
// It never counts as acceptance evidence; only a full run may pass the gate.
const onlyArg = process.argv.slice(3).find(a => a.startsWith('--only='));
const only = onlyArg ? new RegExp(onlyArg.slice('--only='.length), 'i') : null;
const groupMatches = prefix => !only || only.test(prefix);
const partial = Boolean(only);
const out = path.resolve('reports/browser-qa', label);
await mkdir(path.dirname(out), { recursive: true });
await mkdir(out, { recursive: false });
const results = { runnerVersion:2, label, partial, started: new Date().toISOString(), source: {}, checks: [], skipped: [], layouts: [], forms: [], smoke: [] };
for (const file of ['index.html', 'styles.css', 'app.js', 'package-lock.json','scripts/browser-qa.mjs',
  'scripts/qa-fixtures.mjs','scripts/qa-forms.mjs','scripts/qa-interactions.mjs','scripts/qa-comparison.mjs']) {
  results.source[file] = createHash('sha256').update(await readFile(file)).digest('hex');
}
const check = (name, pass, evidence) => {
  if (only && !only.test(name)) { results.skipped.push(name); return; }
  results.checks.push({ name, pass: !!pass, evidence });
};
const server = await createServer({ server: { host: '127.0.0.1', port: 4178, strictPort: true, open: false, hmr: false } });
await server.listen();
const origin = 'http://127.0.0.1:4178';
let browser;
async function fresh(viewport, formMode = 'blocked', options = {}) {
  const context = await browser.newContext({ viewport, serviceWorkers: 'block', ...options });
  context.setDefaultTimeout(5000);
  const fixtureGate=gate();
  const telemetry = { blocked: [], consoleErrors: [], pageErrors: [], localErrors: [], posts: [], fixtureErrors: [] };
  await context.route('**/*', async route => {
    const req = route.request();
    const policy=requestPolicy(req.url(),req.method(),origin,formMode);
    if (policy==='fixture') {
      // Check fixture payload in memory. Persist booleans only, never raw values.
      const body=req.postData() || '';
      telemetry.posts.push({ method:req.method(),url:req.url(),resourceType:req.resourceType(),
        accept:req.headers().accept, syntheticFieldsValid:body.includes('QA SYNTHETIC') &&
          body.includes('LOCAL QA FIXTURE') && ['source','subject','name','phone','request_type','message','consent'].every(n=>body.includes(`name="${n}"`)) });
      if (formMode === 'network-error') return route.abort('failed');
      if (['timeout','delayed-double'].includes(formMode)) await fixtureGate.pending;
      try {
        return await route.fulfill({ ...responseFor(formMode,telemetry.posts.length),
          headers: { 'Access-Control-Allow-Origin': origin } });
      } catch(e) { telemetry.fixtureErrors.push({message:e.message,cancelled:req.failure()?.errorText}); }
    }
    if (policy==='deny') {
      telemetry.blocked.push({ url: req.url(), method: req.method() });
      return route.abort('blockedbyclient');
    }
    return route.continue();
  });
  await context.tracing.start({ screenshots: true, snapshots: true });
  const page = await context.newPage();
  page.on('console', m => { if (m.type() === 'error') telemetry.consoleErrors.push(m.text()); });
  page.on('pageerror', e => telemetry.pageErrors.push(e.message));
  page.on('response', r => { if (r.url().startsWith(origin) && r.status() >= 400) telemetry.localErrors.push({ url: r.url(), status: r.status() }); });
  await page.addInitScript(() => {
    window.__qa = { shifts: [], longtasks: [], submits: [] };
    for (const type of ['layout-shift', 'longtask']) {
      try { new PerformanceObserver(list => list.getEntries().forEach(e => {
        window.__qa[type === 'layout-shift' ? 'shifts' : 'longtasks'].push({ value: e.value, duration: e.duration, hadRecentInput: e.hadRecentInput });
      })).observe({ type, buffered: true }); } catch {}
    }
    document.addEventListener('submit', e => window.__qa.submits.push({ disabled: e.submitter?.disabled }), false);
  });
  return { context, page, telemetry, fixtureGate };
}
async function finish(session, name) {
  await session.context.tracing.stop({ path: `${out}/${name}.trace.zip` });
  await session.context.close();
}
try {
  browser = await chromium.launch();
  results.browser = browser.version();
  const layoutNames=[['desktop',1440,900],['desktop1280',1280,900],['tablet',768,1024],
    ['mobile320',320,800],['mobile360',360,800],['mobile390',390,844],['mobile430',430,932],
    ['landscape',667,375],['zoom200-equivalent',720,450]].map(([n])=>n);
  const layoutPlan=[['desktop',1440,900],['desktop1280',1280,900],['tablet',768,1024],
    ['mobile320',320,800],['mobile360',360,800],['mobile390',390,844],['mobile430',430,932],
    ['landscape',667,375],['zoom200-equivalent',720,450]];
  const linksNeedDesktop = !only || only.test('local link');
  if(linksNeedDesktop || only.test(layoutNames.join(' ')))
  for (const [name, width, height] of layoutPlan) {
    // Targeted mode visits only matching viewports, plus desktop when link
    // validation needs a baseline. A full run has no filter and is unchanged.
    if (only && !only.test(name) && !(name === 'desktop' && linksNeedDesktop)) continue;
    const s = await fresh({ width, height }), { page } = s;
    await page.goto(origin, { waitUntil: 'networkidle' });
    await page.screenshot({ path: `${out}/${name}.hero.png` });
    await page.screenshot({ path: `${out}/${name}.full.png`, fullPage: true });
    const layout = await page.evaluate(() => {
      const box = e => { const r = e.getBoundingClientRect(); return { x:r.x,y:r.y,width:r.width,height:r.height,bottom:r.bottom }; };
      return { viewport: { width: innerWidth, height: innerHeight }, documentWidth: document.documentElement.scrollWidth,
        overflowElements: [...document.querySelectorAll('body *')].filter(e => {
          const r=e.getBoundingClientRect();
          return r.width && (r.right>innerWidth+1 || r.left < -1) && !e.closest('.table-wrap');
        }).map(e=>({tag:e.tagName,class:e.className,text:e.textContent.trim().slice(0,100),box:box(e)})),
        h1: box(document.querySelector('h1')), primaryCTA: box(document.querySelector('.hero .btn--primary')),
        table: { width: document.querySelector('.table-wrap').clientWidth, scrollWidth: document.querySelector('.table-wrap').scrollWidth },
        headings: [...document.querySelectorAll('h1,h2')].map(e=>e.textContent),
        performance: { navigation: performance.getEntriesByType('navigation')[0].toJSON(), resources: performance.getEntriesByType('resource').map(e=>({name:e.name,transferSize:e.transferSize,duration:e.duration})), observations:window.__qa },
        links: [...document.querySelectorAll('a[href]')].map(e=>e.getAttribute('href')) };
    });
    check(`${name}: no document horizontal overflow`, layout.documentWidth <= width, layout.documentWidth);
    // Keep BEFORE's exact assertion, including short landscape, even if a
    // below-fold CTA is an accepted design tradeoff rather than a release blocker.
    check(`${name}: primary CTA visible in first viewport`, layout.primaryCTA.bottom <= height, layout.primaryCTA);
    const axe = await new AxeBuilder({ page }).analyze();
    await writeFile(`${out}/${name}.axe.json`, JSON.stringify(axe.violations,null,2));
    check(`${name}: axe no serious/critical violations`, !axe.violations.some(v=>['serious','critical'].includes(v.impact)), axe.violations.map(v=>({id:v.id,impact:v.impact,count:v.nodes.length})));
    check(`${name}: bounded axe contrast and target size`, !axe.violations.some(v=>['color-contrast','target-size'].includes(v.id)),
      {violations:axe.violations.filter(v=>['color-contrast','target-size'].includes(v.id)),
        incomplete:axe.incomplete.filter(v=>['color-contrast','target-size'].includes(v.id)).map(v=>({id:v.id,count:v.nodes.length}))});
    const targets=await page.locator('.hero .btn,.header-phone,.nav-menu > summary,.cta-mobile').evaluateAll(es=>es
      .filter(e=>e.getBoundingClientRect().height>0).map(e=>{ const r=e.getBoundingClientRect();
        return {text:e.textContent.trim(),width:r.width,height:r.height}; }));
    check(`${name}: primary controls 44 CSS px targets`,targets.every(t=>t.width>=44 && t.height>=44),targets);
    const focus = [];
    for (let i=0;i<42;i++) {
      await page.keyboard.press('Tab');
      // Native smooth focus scrolling is asynchronous. Wait for geometry to settle,
      // not a hard sleep, before deciding whether sticky UI obscures focus.
      await page.evaluate(() => new Promise(resolve => {
        let last='', stable=0;
        const tick=()=>{ const r=document.activeElement.getBoundingClientRect();
          const current=`${r.top},${r.left},${scrollY}`;
          stable=current===last?stable+1:0; last=current;
          if(stable>=3) resolve(); else requestAnimationFrame(tick);
        }; requestAnimationFrame(tick);
      }));
      focus.push(await page.evaluate(() => {
        const e=document.activeElement, r=e.getBoundingClientRect(), c=getComputedStyle(e);
        const x=Math.min(innerWidth-1,Math.max(0,r.x+r.width/2)), y=Math.min(innerHeight-1,Math.max(0,r.y+r.height/2));
        const hit=document.elementFromPoint(x,y);
        return { tag:e.tagName,text:(e.getAttribute('aria-label')||e.textContent||e.name||'').trim().slice(0,90),
          top:r.top,bottom:r.bottom, outline:c.outlineStyle, occluded:!!hit && !e.contains(hit) && !hit.contains(e) };
      }));
    }
    check(`${name}: keyboard focus not occluded`, !focus.some(f=>f.occluded), focus.filter(f=>f.occluded));
    await page.evaluate(()=>scrollTo(0,0));
    if (width <= 1000) {
      const menu = page.locator('.nav-menu');
      await menu.locator('summary').click();
      check(`${name}: menu opens`, await menu.getAttribute('open') !== null);
      await page.keyboard.press('Escape');
      check(`${name}: Escape closes menu`, await menu.getAttribute('open') === null, {open:await menu.getAttribute('open') !== null});
      if (await menu.getAttribute('open') === null) await menu.locator('summary').click();
      await page.getByRole('navigation', { name:'Основная навигация' }).getByRole('link', {name:'Цена', exact:true}).click();
      check(`${name}: menu closes after anchor`, await menu.getAttribute('open') === null);
      await menu.locator('summary').click();
      await page.mouse.click(2, 2); // Empty header edge, outside disclosure; no link navigation.
      check(`${name}: outside click closes menu`, await menu.getAttribute('open') === null);
    } else {
      check(`${name}: navigation links keyboard reachable`, focus.some(f=>f.text==='Цена'), focus.slice(0,10));
    }
    await page.emulateMedia({ reducedMotion:'reduce' });
    check(`${name}: reduced-motion disables smooth scroll`, await page.evaluate(()=>getComputedStyle(document.documentElement).scrollBehavior==='auto'));
    await page.locator('.hero .btn--primary').click();
    await page.waitForFunction(()=>location.hash==='#contacts');
    check(`${name}: CTA reaches contact section`, await page.locator('#contacts').evaluate(e=>e.getBoundingClientRect().top>=0 && e.getBoundingClientRect().top<innerHeight));
    await page.locator('.table-wrap').focus();
    await page.keyboard.press('ArrowRight');
    if (layout.table.scrollWidth > layout.table.width) {
      await page.waitForFunction(()=>document.querySelector('.table-wrap').scrollLeft>0);
      check(`${name}: table keyboard scroll`, true);
    } else if(['mobile360','mobile390','mobile430'].includes(name)) {
      check(`${name}: table keyboard scroll`,true,{scrollRequired:false,reason:'Table now fits region; BEFORE scrolling precondition is false.'});
    }
    await page.locator('.table-wrap').screenshot({path:`${out}/${name}.table.png`});
    check(`${name}: no JS exceptions or local HTTP errors`, !s.telemetry.pageErrors.length && !s.telemetry.localErrors.length, s.telemetry);
    results.layouts.push({ name, ...layout, focus, telemetry:s.telemetry });
    await finish(s,name);
  }
  if(!only || only.test('keyboard') || only.test('no-JS'))
    await runKeyboardAndFallback({fresh,finish,origin,out,check});
  if(groupMatches('form '))
    await runForms({fresh,finish,origin,out,results,check});
  if(groupMatches('smoke '))
  for(const pathname of ['/harakteristiki/','/lizing/','/shanmon-388/','/zapchasti-shanmon/']) {
    for(const viewport of [{width:1440,height:900},{width:390,height:844}]) {
      const s=await fresh(viewport), response=await s.page.goto(origin+pathname,{waitUntil:'networkidle'});
      const data=await s.page.evaluate(()=>({title:document.title,h1:document.querySelector('h1')?.textContent,width:document.documentElement.scrollWidth,viewport:innerWidth}));
      check(`smoke ${pathname} ${viewport.width}: render`, response.status()===200 && !!data.h1 && !s.telemetry.pageErrors.length,{...data,telemetry:s.telemetry});
      const baselineMax=viewport.width===390?596:1440;
      check(`smoke ${pathname} ${viewport.width}: width does not worsen BEFORE`,data.width<=baselineMax,{actual:data.width,viewport:viewport.width,baselineMax});
      await s.page.screenshot({path:`${out}/smoke-${pathname.split('/')[1]}-${viewport.width}.png`});
      results.smoke.push({pathname,...data,telemetry:s.telemetry});
      await finish(s,`smoke-${pathname.split('/')[1]}-${viewport.width}`);
    }
  }
  // Validate local links without visiting any external destination.
  if(groupMatches('local link ')) {
  const s=await fresh({width:1440,height:900});
  await s.page.goto(origin,{waitUntil:'networkidle'});
    const hrefs=[...new Set(results.layouts[0]?.links ?? [])];
  for(const href of hrefs) {
    const url=new URL(href,origin);
    if(url.origin!==origin) continue;
    const data=await s.page.evaluate(async ({pathname,hash})=>{
      const r=await fetch(pathname); const doc=new DOMParser().parseFromString(await r.text(),'text/html');
      return {status:r.status,anchor:!hash || !!doc.getElementById(decodeURIComponent(hash.slice(1)))};
    },{pathname:url.pathname,hash:url.hash});
    check(`local link ${href}`,data.status===200 && data.anchor,data);
  }
  await finish(s,'local-links');
  }
} catch(e) { results.fatal={message:e.message,stack:e.stack}; }
finally {
  results.sourceAtEnd={};
  for(const file of ['index.html','styles.css','app.js']) {
    results.sourceAtEnd[file]=createHash('sha256').update(await readFile(file)).digest('hex');
  }
  check('source stable throughout run',Object.entries(results.sourceAtEnd).every(([f,hash])=>results.source[f]===hash),results.sourceAtEnd);
  const comparison=await compareBefore(results.checks);
  results.beforeComparison=comparison.summary;
  results.expandedSummary={total:comparison.expanded.length,passed:comparison.expanded.filter(c=>c.pass).length,
    failed:comparison.expanded.filter(c=>!c.pass).length};
  await writeFile(`${out}/comparison-91.json`,JSON.stringify(comparison,null,2));
  await writeFile(`${out}/expanded-checks.json`,JSON.stringify({summary:results.expandedSummary,checks:comparison.expanded},null,2));
  await writeFile(`${out}/comparison-91.md`, '# BEFORE → AFTER: 91 original checks\n\n'+
    JSON.stringify(comparison.summary)+'\n\n| ID | Original check | BEFORE | AFTER | Fixture / equivalence |\n|---|---|---|---|---|\n'+
    comparison.rows.map(r=>`| ${r.id} | ${r.name} | ${r.before?'PASS':'FAIL'} | ${r.executed?(r.after?'PASS':'FAIL'):'NOT EXECUTED'} | ${r.adaptation} |`).join('\n')+'\n');
  if(!partial) check('all 91 BEFORE checks executed and mapped',comparison.summary.executed===91 && comparison.summary.missing===0,comparison.summary);
  await browser?.close();
  await server.close();
  results.finished=new Date().toISOString();
  results.summary={total:results.checks.length,passed:results.checks.filter(c=>c.pass).length,
    failed:results.checks.filter(c=>!c.pass).length,skipped:results.skipped.length};
  const defects=results.checks.filter(c=>!c.pass).map(c=>({name:c.name,evidence:c.evidence}));
  const representative=['desktop.hero.png','tablet.hero.png','mobile390.hero.png','landscape.hero.png',
    'desktop.full.png','mobile390.full.png','form-success.success.png','form-server-error.error.png']
    .map(name=>({name,path:`${out}/${name}`}));
  const allScreenshots=(await readdir(out)).filter(f=>f.endsWith('.png')).sort();
  await writeFile(`${out}/screenshots.json`,JSON.stringify({
    note:'Representative screenshots for model review only. All others remain local; open only when diagnosing a specific failure.',
    representative,all:allScreenshots},null,2));
  await writeFile(`${out}/results.json`,JSON.stringify(results,null,2));
  await writeFile(`${out}/report.json`,JSON.stringify({label,partial,summary:results.summary,
    beforeComparison:results.beforeComparison,expandedSummary:results.expandedSummary,
    sourceStable:Object.entries(results.sourceAtEnd).every(([f,h])=>results.source[f]===h),
    defects,fatal:results.fatal??null},null,2));
  await writeFile(`${out}/summary.md`, `# Browser QA ${label}${partial?' (TARGETED, not acceptance)':''}\n\n`+
    `Total ${results.summary.total}; passed ${results.summary.passed}; failed ${results.summary.failed}; skipped ${results.summary.skipped}.\n\n`+
    `Original 91 mapping: ${JSON.stringify(results.beforeComparison)}\n\nExpanded only: ${JSON.stringify(results.expandedSummary)}\n\n`+
    (defects.length?defects.map(c=>`- FAIL ${c.name}: ${JSON.stringify(c.evidence)}`).join('\n'):'No failures.')+
    (results.fatal?`\n\nFATAL: ${results.fatal.message}`:'')+'\n');
  console.log(JSON.stringify({out,partial,summary:results.summary,beforeComparison:results.beforeComparison,
    expandedSummary:results.expandedSummary,defects,fatal:results.fatal??null},null,2));
  process.exitCode=results.fatal || results.summary.failed ? 1 : 0;
}
