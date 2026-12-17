import { chromium, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { createServer } from 'vite';
import { readFile, mkdir, writeFile, stat } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { createServer as createHttpServer } from 'node:http';
import path from 'node:path';

// Local editorial QA for the JCB comparison route. The route is now a production
// input; this test checks local build inclusion, while never visiting its public URL.
const label = process.argv[2];
if (!label || !/^[a-zA-Z0-9._-]+$/.test(label))
  throw new Error('Usage: node scripts/draft-guide-qa.mjs UNIQUE-LABEL');
const route = '/sravnenie/shanmon-388h-jcb-4cx/';
const sourceFile = `.${route}index.html`;
const out = path.resolve('reports/browser-qa', label);
await mkdir(path.dirname(out), { recursive: true });
await mkdir(out);
const sourceHash = createHash('sha256').update(await readFile(sourceFile)).digest('hex');
const checks = [], cases = [];
const check = (scope, name, pass, evidence) =>
  checks.push({ scope, name, pass: Boolean(pass), ...(evidence === undefined ? {} : { evidence }) });
const exists = file => stat(file).then(s => s.isFile(), () => false);
check('build', 'comparison route included in production dist',
  await exists(`dist${route}index.html`));
check('build', 'comparison route included in production sitemap',
  (await readFile('dist/sitemap.xml', 'utf8')).includes(route));

let server, httpServer, browser, context;
try {
  server = await createServer({
    server: { middlewareMode: true, hmr: false },
  });
  // Vite treats port:0 as its default 5173; middleware mode lets the OS
  // assign an actually ephemeral loopback port to our own HTTP listener.
  httpServer = createHttpServer(server.middlewares);
  await new Promise((resolve, reject) =>
    httpServer.once('error', reject).listen(0, '127.0.0.1', resolve));
  const address = httpServer.address();
  if (!address || typeof address === 'string') throw new Error('Vite dev has no TCP address');
  const origin = `http://127.0.0.1:${address.port}`;
  browser = await chromium.launch();
  for (const width of [390, 1440]) for (const jsEnabled of [true, false]) {
    const scope = `${width}/${jsEnabled ? 'js' : 'nojs'}`;
    const blocked = [], requests = [], posts = [], errors = [], httpErrors = [];
    context = await browser.newContext({
      viewport: { width, height: 900 }, javaScriptEnabled: jsEnabled,
      reducedMotion: 'reduce', serviceWorkers: 'block',
    });
    // Install policy before newPage/goto; even analytics pixels are denied.
    await context.route('**/*', requestRoute => {
      const request = requestRoute.request(), url = request.url();
      requests.push({ method: request.method(), url });
      if (request.method() === 'POST') posts.push(url);
      if (new URL(url).origin === origin && ['GET', 'HEAD'].includes(request.method()))
        return requestRoute.continue();
      blocked.push(url);
      return requestRoute.abort('blockedbyclient');
    });
    const page = await context.newPage();
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => {
      if (m.type() === 'error' && !/ERR_BLOCKED_BY_CLIENT/.test(m.text())) errors.push(m.text());
    });
    page.on('response', r => {
      if (new URL(r.url()).origin === origin && r.status() >= 400)
        httpErrors.push([r.url(), r.status()]);
    });
    const response = await page.goto(origin + route, { waitUntil: 'networkidle' });
    check(scope, 'comparison route HTTP 200 on local Vite', response?.status() === 200, response?.status());
    check(scope, 'source-only title and self canonical',
      /SHANMON 388H/i.test(await page.title()) &&
      /JCB 4CX/i.test(await page.title()) &&
      await page.locator('link[rel=canonical]').getAttribute('href') ===
        `https://shanmon74.ru${route}`);
    check(scope, 'one visible comparative H1 and substantial static content',
      await page.getByRole('heading', { level: 1 }).count() === 1 &&
      /SHANMON 388H/i.test(await page.getByRole('heading', { level: 1 }).innerText()) &&
      /JCB 4CX/i.test(await page.getByRole('heading', { level: 1 }).innerText()) &&
      (await page.locator('main').innerText()).length > 1800);
    check(scope, 'comparison parameters, scenarios, source headings',
      await page.locator('#parameters h2').count() > 0 &&
      await page.locator('#scenarios h2').count() > 0 &&
      await page.locator('#sources h2').count() > 0);
    const table = page.getByRole('region', { name: /Характеристики SHANMON 388H и каталожного JCB 4CX/i });
    const count = await table.getByRole('table').locator('tbody tr').count();
    check(scope, 'comparison has at least eight data rows', count >= 8, count);
    const rows = await table.getByRole('table').locator('tbody tr').evaluateAll(nodes =>
      nodes.map(row => ({
        cells: row.querySelectorAll('th[scope=row],td').length,
        citation: [...row.querySelectorAll('td:last-child a[href]')].some(link =>
          /jcb|4cx/i.test(link.href) && /\.pdf(?:[?#]|$)/i.test(link.href) &&
          /#page=\d+/.test(link.href)),
      })));
    check(scope, 'every comparison row cites a JCB brochure page and two model cells',
      rows.length >= 8 && rows.every(row => row.cells === 3 && row.citation), rows);
    const brochureHref = await table.locator('tbody a[href*=".pdf"]').first().getAttribute('href');
    check(scope, 'JCB brochure link is explicit and not visited',
      /jcb|4cx/i.test(brochureHref || '') && /\.pdf#page=\d+/i.test(brochureHref || ''),
      brochureHref);
    check(scope, 'same-page anchor targets exist', await page.locator('a[href^="#"]').evaluateAll(anchors =>
      anchors.every(a => !!a.hash.slice(1) && !!document.getElementById(decodeURIComponent(a.hash.slice(1))))));
    check(scope, 'no viewport-wide overflow', await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth + 1),
      await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]));
    check(scope, 'table region is keyboard focusable', await table.getAttribute('tabindex') === '0');
    if (width === 390) {
      check(scope, 'table scroll confined to labelled region',
        await table.evaluate(e => e.scrollWidth > e.clientWidth &&
          !!e.getAttribute('aria-label') && !!e.getAttribute('aria-describedby')));
      await table.focus();
      await page.keyboard.press('ArrowRight');
      // Playwright's page.waitForFunction cannot execute in a no-JS document;
      // poll through the test driver instead, for both browser modes.
      const scrolled = await expect.poll(() => table.evaluate(e => e.scrollLeft),
        { timeout: 3000 }).toBeGreaterThan(0).then(() => true, () => false);
      check(scope, 'keyboard right arrow scrolls table', scrolled,
        await table.evaluate(e => ({ scrollLeft: e.scrollLeft, scrollWidth: e.scrollWidth, clientWidth: e.clientWidth })));
      const menu = page.locator('.nav-menu > summary');
      await menu.click();
      check(scope, 'mobile menu closes', await page.locator('.nav-menu').evaluate(e => !e.open));
      await menu.press('Enter');
      check(scope, 'keyboard menu reopens', await page.locator('.nav-menu').evaluate(e => e.open));
    }
    if (jsEnabled) {
      const axe = await new AxeBuilder({ page }).analyze();
      check(scope, 'axe no serious/critical violations',
        !axe.violations.some(v => ['serious', 'critical'].includes(v.impact)),
        axe.violations.map(v => ({ id: v.id, impact: v.impact, nodes: v.nodes.length })));
    }
    await page.getByRole('link', { name: 'Смотреть сравнение' }).click();
    check(scope, 'section jump reaches parameters',
      new URL(page.url()).hash === '#parameters' && await page.locator('#parameters').isVisible());
    check(scope, 'comparison draft contains no form', await page.locator('form').count() === 0);
    await page.getByRole('link', { name: 'Перейти к форме SHANMON 388H' }).click();
    check(scope, 'CTA reaches existing homepage form without submitting',
      new URL(page.url()).pathname === '/' && new URL(page.url()).hash === '#contacts' &&
      await page.locator('#request-form').isVisible(), page.url());
    const unexpectedExternal = blocked.filter(url => !/^https:\/\/mc\.yandex\.ru\/(?:metrika\/|watch\/)/.test(url));
    check(scope, 'no unexpected external request attempted; all external requests denied',
      unexpectedExternal.length === 0, { blocked, unexpectedExternal });
    check(scope, 'zero outbound POSTs', posts.length === 0, posts);
    check(scope, 'no local HTTP/page/console errors', errors.length === 0 && httpErrors.length === 0,
      { errors, httpErrors });
    cases.push({ scope, blocked, requests, posts, errors, httpErrors });
    await context.close(); context = null;
  }
  check('source', 'comparison page unchanged during QA',
    createHash('sha256').update(await readFile(sourceFile)).digest('hex') === sourceHash);
} finally {
  await context?.close();
  await browser?.close();
  if (httpServer?.listening)
    await new Promise((resolve, reject) => httpServer.close(error => error ? reject(error) : resolve()));
  await server?.close();
  await writeFile(`${out}/results.json`, JSON.stringify({
    label, sourceHash, browser: browser?.version(), checks, cases,
    limitations: 'Local Vite source draft only; all external requests blocked, no source URL visited. No live form delivery, indexing, field CWV or screen-reader certification.',
  }, null, 2));
}
console.log(JSON.stringify({ out, passed: checks.filter(c => c.pass).length,
  failed: checks.filter(c => !c.pass) }, null, 2));
if (checks.some(c => !c.pass)) process.exitCode = 1;
