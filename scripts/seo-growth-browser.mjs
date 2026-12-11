import { preview } from 'vite';
import { chromium } from '@playwright/test';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import path from 'node:path';

// Exercises the actual build, with every non-local request blocked before load.
const label = process.argv[2] || `growth-browser-${Date.now()}`;
if (!/^[\w.-]+$/.test(label)) throw new Error('Use an alphanumeric artifact label');
const out = path.resolve('reports/seo', label);
await mkdir(path.dirname(out), { recursive: true });
await mkdir(out, { recursive: false });
const routes = ['/', '/harakteristiki/', '/lizing/', '/shanmon-388/', '/zapchasti-shanmon/'];
const sourceFiles = routes.map(r => `${r === '/' ? '' : r.slice(1)}index.html`).concat(['styles.css', 'app.js']);
const fingerprint = async () => Object.fromEntries(await Promise.all(sourceFiles.map(async f =>
  [f, createHash('sha256').update(await readFile(f)).digest('hex')])) );
const results = {
  sourceBefore: await fingerprint(), cases: [], checks: [],
  limitations: ['Built localhost Chromium only; not production HTTP/indexing or Google Rich Results certification.',
    'Metrika loader is blocked: initialization queue is tested, not account delivery, configured goals or leads.',
    'No real submissions, field CWV, INP, rankings or SEO uplift measured.',
    'LCP/CLS are initial-load localhost diagnostics: fresh contexts, no network/CPU throttling, external scripts blocked; not CrUX or a Lighthouse score.'],
};
const check = (scope, name, pass, evidence) => results.checks.push({ scope, name, pass: Boolean(pass), evidence });
let server, browser, context;
try {
  server = await preview({ preview: { host: '127.0.0.1', port: 4178, strictPort: true, open: false } });
  const origin = 'http://127.0.0.1:4178';
  browser = await chromium.launch();
  results.browser = browser.version();
  for (const route of routes) for (const width of [390, 1440]) {
    const scope = `${route} ${width}`, blocked = [], errors = [], posts = [];
    context = await browser.newContext({ viewport: { width, height: 900 }, serviceWorkers: 'block', reducedMotion: 'reduce' });
    await context.addInitScript(() => {
      window.__seoGrowthLab = { lcp: [], shifts: [] };
      for (const [type, field] of [['largest-contentful-paint', 'lcp'], ['layout-shift', 'shifts']]) {
        try {
          new PerformanceObserver(list => list.getEntries().forEach(e => {
            window.__seoGrowthLab[field].push({ startTime: e.startTime, value: e.value, hadRecentInput: e.hadRecentInput });
          })).observe({ type, buffered: true });
        } catch { window.__seoGrowthLab[field] = null; }
      }
    });
    await context.route('**/*', requestRoute => {
      const req = requestRoute.request();
      if (req.method() === 'POST') posts.push(req.url());
      if (new URL(req.url()).origin === origin && ['GET', 'HEAD'].includes(req.method())) return requestRoute.continue();
      blocked.push(req.url());
      return requestRoute.abort('blockedbyclient');
    });
    const page = await context.newPage();
    page.on('pageerror', e => errors.push(e.message));
    const response = await page.goto(origin + route, { waitUntil: 'networkidle' });
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const lab = await page.evaluate(() => {
      const { lcp, shifts } = window.__seoGrowthLab;
      let cls = 0, windowScore = 0, start = 0, last = 0;
      for (const e of (shifts || []).filter(e => !e.hadRecentInput)) {
        if (!windowScore || e.startTime - last > 1000 || e.startTime - start > 5000) { start = e.startTime; windowScore = 0; }
        windowScore += e.value; last = e.startTime; cls = Math.max(cls, windowScore);
      }
      return { initialLcpMs: lcp?.at(-1)?.startTime ?? null, initialCls: shifts === null ? null : cls,
        observationEndMs: performance.now(), inp: null, method: 'Initial load, localhost, no throttling, external resources blocked' };
    });
    check(scope, 'built route HTTP 200', response.status() === 200);
    check(scope, 'self canonical', await page.locator('link[rel=canonical]').getAttribute('href') === `https://shanmon74.ru${route}`);
    check(scope, 'one buffered original counter initialization', await page.evaluate(() => {
      const calls = [...(window.ym?.a || [])].map(a => [...a]);
      return calls.filter(a => a[1] === 'init').length === 1 &&
        calls.some(a => a[0] === 107081419 && a[1] === 'init');
    }));
    check(scope, 'one original loader attempt blocked', blocked.filter(u => u.startsWith('https://mc.yandex.ru/metrika/tag.js?id=107081419')).length === 1, blocked);
    check(scope, 'no document overflow', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    if (route !== '/') {
      const crumb = page.getByRole('navigation', { name: 'Хлебные крошки' });
      check(scope, 'breadcrumbs visible', await crumb.isVisible());
      check(scope, 'breadcrumb home destination', await crumb.locator('a').first().getAttribute('href') === '/');
      check(scope, 'breadcrumb current page named', Boolean((await crumb.locator('[aria-current=page]').innerText()).trim()));
    }
    const footerContact = page.locator('footer').getByRole('link', { name: 'Контакты', exact: true });
    check(scope, 'footer contact destination', await footerContact.getAttribute('href') === (route === '/harakteristiki/' ? '/#contacts' : '#contacts'));
    if (width === 390) {
      await page.locator('.nav-menu > summary').click();
      check(scope, 'mobile contact shortcut visible', await page.locator('.menu__contact').isVisible());
      await page.keyboard.press('Escape');
    }
    if (route === '/harakteristiki/') {
      const jump = page.locator('a[href="#dimensions"]');
      await jump.click();
      check(scope, 'dimension navigation reaches real section', new URL(page.url()).hash === '#dimensions' &&
        await page.locator('#dimensions').evaluate(e => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.top < innerHeight; }));
      check(scope, 'dimension answer retained in rendered content', (await page.locator('main').innerText()).includes('6450 ±50 мм'));
    }
    if (route === '/shanmon-388/') {
      const hint = page.locator('#comparison-scroll-hint'), wrap = page.locator('#comparison .table-wrap');
      check(scope, 'comparison hint responsive', await hint.isVisible() === (width < 650));
      check(scope, 'hint associated with table region', await wrap.getAttribute('aria-describedby') === 'comparison-scroll-hint');
      if (width === 390) {
        await wrap.focus();
        await page.keyboard.press('ArrowRight');
        await page.waitForFunction(() => document.querySelector('#comparison .table-wrap').scrollLeft > 0);
        check(scope, 'comparison keyboard scroll works', await wrap.evaluate(e => e.scrollLeft > 0));
      }
    }
    if (route === '/') {
      check(scope, 'delivery shortcut reaches existing section', await page.locator('#price a[href="#delivery"]').count() > 0);
      const faq = page.locator('#faq details').filter({ has: page.getByText('Какая цена на SHANMON 388H?', { exact: true }) });
      await faq.locator('summary').click();
      check(scope, 'price answer no internal editorial artifact', (await faq.innerText()).includes('Цена предоставляется по запросу.') &&
        !(await faq.innerText()).includes('В КП цена не указана'));
    }
    await page.evaluate(() => scrollTo(0, 0));
    const stem = `${route === '/' ? 'home' : route.split('/')[1]}-${width}`;
    await page.screenshot({ path: `${out}/${stem}.png` });
    check(scope, 'no page exceptions', errors.length === 0, errors);
    check(scope, 'no POST attempts', posts.length === 0, posts);
    results.cases.push({ route, width, blocked, errors, posts, lab });
    await context.close(); context = null;
  }
} catch (error) {
  results.fatal = { message: error.message, stack: error.stack };
} finally {
  await context?.close();
  await browser?.close();
  if (server) await new Promise(resolve => server.httpServer.close(resolve));
  results.sourceAfter = await fingerprint();
  results.sourceStable = JSON.stringify(results.sourceBefore) === JSON.stringify(results.sourceAfter);
  check('all', 'source stable', results.sourceStable);
  results.summary = { passed: results.checks.filter(c => c.pass).length, failed: results.checks.filter(c => !c.pass).length };
  await writeFile(`${out}/report.json`, JSON.stringify(results, null, 2) + '\n');
  console.log(JSON.stringify({ out, summary: results.summary, sourceStable: results.sourceStable, fatal: results.fatal || null,
    defects: results.checks.filter(c => !c.pass) }, null, 2));
  if (results.fatal || results.summary.failed) process.exitCode = 1;
}
