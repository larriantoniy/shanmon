import { chromium } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { preview } from 'vite';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';

const label = process.argv[2];
if (!label || !/^[\w.-]+$/.test(label)) throw new Error('Usage: node scripts/guide-qa.mjs UNIQUE-LABEL');
const out = path.resolve('reports/browser-qa', label);
await mkdir(path.dirname(out), { recursive: true });
await mkdir(out, { recursive: false });
const route = '/sravnenie/shanmon-388h-jcb-4cx/';
let origin;
const checks = [], cases = [];
const check = (scope, name, pass, evidence) => checks.push({ scope, name, pass: Boolean(pass), evidence });
let server, browser, context;
try {
  server = await preview({ preview: { host: '127.0.0.1', port: 0, strictPort: true, open: false } });
  const address = server.httpServer.address();
  if (!address || typeof address === 'string') throw new Error('Preview did not expose TCP address');
  origin = `http://127.0.0.1:${address.port}`;
  browser = await chromium.launch();
  for (const width of [390, 1440]) for (const jsEnabled of [true, false]) {
    const scope = `${width}/${jsEnabled ? 'js' : 'nojs'}`, blocked = [], posts = [], errors = [], localErrors = [];
    context = await browser.newContext({ viewport: { width, height: 900 }, javaScriptEnabled: jsEnabled,
      serviceWorkers: 'block', reducedMotion: 'reduce' });
    await context.route('**/*', reqRoute => {
      const request = reqRoute.request(), url = request.url();
      if (request.method() === 'POST') posts.push(url);
      if (new URL(url).origin === origin && ['GET', 'HEAD'].includes(request.method())) return reqRoute.continue();
      blocked.push(url);
      return reqRoute.abort('blockedbyclient');
    });
    if (jsEnabled) await context.addInitScript(() => {
      window.__guideLab = { lcp: [], shifts: [] };
      for (const [type, field] of [['largest-contentful-paint', 'lcp'], ['layout-shift', 'shifts']]) {
        try {
          new PerformanceObserver(list => list.getEntries().forEach(e =>
            window.__guideLab[field].push({ ms: e.startTime, value: e.value, hadRecentInput: e.hadRecentInput })))
            .observe({ type, buffered: true });
        } catch { window.__guideLab[field] = null; }
      }
    });
    const page = await context.newPage();
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error' && !m.text().includes('ERR_BLOCKED_BY_CLIENT')) errors.push(m.text()); });
    page.on('response', r => { if (new URL(r.url()).origin === origin && r.status() >= 400) localErrors.push([r.url(), r.status()]); });
    const response = await page.goto(origin + route, { waitUntil: 'networkidle' });
    check(scope, 'built HTTP 200', response.status() === 200, response.status());
    check(scope, 'self canonical', await page.locator('link[rel=canonical]').getAttribute('href') === 'https://shanmon74.ru' + route);
    check(scope, 'single H1 and static comparison article', await page.getByRole('heading', { level: 1 }).count() === 1 &&
      await page.getByRole('heading', { name: 'Характеристики 388H и каталожного 4CX' }).isVisible());
    check(scope, 'breadcrumb home and current', await page.getByRole('navigation', { name: 'Хлебные крошки' }).getByRole('link', { name: 'Главная' }).getAttribute('href') === '/' &&
      await page.locator('.breadcrumbs [aria-current=page]').getAttribute('href') === route);
    check(scope, 'all same-page anchors resolve', await page.locator('a[href^="#"]').evaluateAll(anchors =>
      anchors.every(a => document.getElementById(a.getAttribute('href').slice(1)))));
    check(scope, 'internal specifications link', await page.getByRole('link', { name: 'описанной на сайте комплектации 388H' }).getAttribute('href') === '/harakteristiki/');
    check(scope, 'analytics blocked before navigation', jsEnabled
      ? blocked.some(url => url.startsWith('https://mc.yandex.ru/metrika/tag.js?id=107081419'))
      : blocked.some(url => url.startsWith('https://mc.yandex.ru/watch/107081419')), blocked);
    check(scope, 'no document overflow', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]));
    const table = page.getByRole('region', { name: /Характеристики SHANMON 388H и каталожного JCB 4CX/ });
    check(scope, 'labelled comparison table', await table.getAttribute('aria-describedby') === 'guide-scroll-hint' &&
      await table.getByRole('table').count() === 1);
    if (width === 390) {
      check(scope, 'table overflows within region', await table.evaluate(e => e.scrollWidth > e.clientWidth));
      if (jsEnabled) {
        await table.focus();
        await page.keyboard.press('ArrowRight');
        await page.waitForFunction(() => document.querySelector('.guide-table').closest('.table-wrap').scrollLeft > 0);
        check(scope, 'keyboard scrolls table', await table.evaluate(e => e.scrollLeft > 0));
      }
      const menu = page.locator('.nav-menu > summary');
      await menu.click();
      check(scope, 'mobile menu toggles closed', await page.locator('.nav-menu').evaluate(e => !e.open));
      await menu.press('Enter');
      check(scope, 'mobile menu keyboard opens', await page.locator('.nav-menu').evaluate(e => e.open));
      await menu.press('Enter');
      check(scope, 'mobile menu keyboard closes again', await page.locator('.nav-menu').evaluate(e => !e.open));
    }
    if (jsEnabled) {
      check(scope, 'original counter initialized once', await page.evaluate(() =>
        [...(window.ym?.a || [])].filter(a => a[0] === 107081419 && a[1] === 'init').length === 1));
      const axe = await new AxeBuilder({ page }).analyze();
      await writeFile(`${out}/${scope.replace('/', '-')}.axe.json`, JSON.stringify(axe.violations, null, 2));
      check(scope, 'axe no serious/critical', !axe.violations.some(v => ['serious', 'critical'].includes(v.impact)),
        axe.violations.map(v => ({ id: v.id, impact: v.impact, count: v.nodes.length })));
      const focus = await page.evaluate(() => { const el = document.querySelector('.skip-link'); el.focus(); return document.activeElement === el; });
      check(scope, 'skip link focusable', focus);
      check(scope, 'local navigation timing available', await page.evaluate(() =>
        performance.getEntriesByType('navigation').length === 1));
      const lab = await page.evaluate(() => ({
        initialLcpMs: window.__guideLab.lcp?.at(-1)?.ms ?? null,
        initialClsSum: window.__guideLab.shifts?.filter(e => !e.hadRecentInput).reduce((sum, e) => sum + e.value, 0) ?? null,
      }));
      check(scope, 'initial paint/shift lab metrics recorded', lab.initialLcpMs !== null && lab.initialClsSum !== null, lab);
      await page.getByRole('link', { name: 'Смотреть сравнение' }).click();
      check(scope, 'section jump target', new URL(page.url()).hash === '#parameters' && await page.locator('#parameters').isVisible());
    }
    await page.getByRole('link', { name: 'Перейти к форме SHANMON 388H' }).click();
    check(scope, 'CTA reaches existing home form without query data', new URL(page.url()).pathname === '/' &&
      new URL(page.url()).hash === '#contacts' && !new URL(page.url()).search &&
      await page.locator('#request-form').isVisible());
    check(scope, 'no outbound POST', posts.length === 0, posts);
    check(scope, 'no page/local errors', errors.length === 0 && localErrors.length === 0, { errors, localErrors });
    cases.push({ scope, blocked, posts, errors, localErrors });
    await context.close(); context = null;
  }
} finally {
  await context?.close();
  await browser?.close();
  await server?.httpServer.close();
  await writeFile(`${out}/results.json`, JSON.stringify({ label, browser: browser?.version(), checks, cases,
    limitations: 'Local built Chromium only; blocked analytics and external sources; no live forms, field CWV, real screen reader or indexing.' }, null, 2));
}
console.log(JSON.stringify({ out, passed: checks.filter(c => c.pass).length, failed: checks.filter(c => !c.pass) }, null, 2));
if (checks.some(c => !c.pass)) process.exitCode = 1;
