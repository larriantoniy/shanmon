import { chromium } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { preview } from 'vite';
import { mkdir, readFile, stat, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import path from 'node:path';

// Built-local QA for the published editorial routes. Never permits external requests or POSTs.
const label = process.argv[2];
if (!label || !/^[a-zA-Z0-9._-]+$/.test(label))
  throw new Error('Usage: node scripts/eight-routes-qa.mjs UNIQUE-LABEL');
const out = path.resolve('reports/browser-qa', label);
await mkdir(path.dirname(out), { recursive: true });
await mkdir(out, { recursive: false });
const routes = [
  '/pokupka/proverka-ekskavatora-pogruzchika/',
  '/instrumenty/raschet-prostoya-ekskavatora-pogruzchika/',
];
const checks = [];
const check = (scope, name, pass, evidence) =>
  checks.push({ scope, name, pass: Boolean(pass), ...(evidence === undefined ? {} : { evidence }) });
const release = JSON.parse(await readFile('scripts/fixtures/seo-eight-routes.json', 'utf8'));
const comparison = '/sravnenie/shanmon-388h-jcb-4cx/';
const exists = async file => stat(file).then(s => s.isFile(), () => false);
check('release', 'eight unique published routes including comparison',
  release.paths.length === 8 && new Set(release.paths).size === 8 &&
  release.paths.includes(comparison) &&
  routes.every(route => release.paths.includes(route)));
check('release', 'comparison HTML remains in source', await exists(`.${comparison}index.html`));
check('release', 'comparison HTML exists in built dist', await exists(`dist${comparison}index.html`));
const sitemap = await readFile('dist/sitemap.xml', 'utf8');
const sitemapRoutes = [...sitemap.matchAll(/<loc>https:\/\/shanmon74\.ru(\/[^<]*)<\/loc>/g)].map(([, route]) => route);
check('release', 'built sitemap contains exactly eight published routes',
  sitemapRoutes.length === 8 && release.paths.every(route => sitemapRoutes.includes(route)),
  sitemapRoutes);
const specs = await readFile('dist/harakteristiki/index.html', 'utf8');
check('release', 'published specifications page links to comparison',
  [...specs.matchAll(/<a\b[^>]*\bhref=["']([^"']+)/gi)].some(([, href]) => href === comparison));
for (const route of release.paths) {
  const file = `dist/${route.slice(1)}index.html`;
  check('release', `published HTML exists ${route}`, await exists(file));
}
const files = routes.map(route => `${route.slice(1)}index.html`);
const hashes = Object.fromEntries(await Promise.all(files.map(async file =>
  [file, createHash('sha256').update(await readFile(file)).digest('hex')])));
const analyticsPattern = /mc\.yandex|metrika|webvisor|ym\s*\(|google-analytics|googletagmanager|gtag\s*\(/i;
for (const file of files) {
  const source = await readFile(file, 'utf8');
  const heading = source.match(/<h1(?:\s[^>]*)?>([^<]+)<\/h1>/i)?.[1];
  for (const [kind, filepath] of [['source', file], ['dist', `dist/${file}`]]) {
    const html = await readFile(filepath, 'utf8');
    check(file, `${kind}: no analytics script/pixel/queue`, !analyticsPattern.test(html),
      analyticsPattern.exec(html)?.[0] ?? null);
    if (kind === 'dist') check(file, 'dist corresponds to current route heading', Boolean(heading) &&
      html.includes(heading), { heading });
    for (const [, url] of html.matchAll(/<script\b[^>]*\bsrc="([^"]+)"/gi)) {
      check(file, `${kind}: script origin local ${url}`, url.startsWith('/'), url);
      if (url.startsWith('/')) {
        const content = await readFile(kind === 'dist' ? `dist${url}` : `.${url}`, 'utf8');
        check(file, `${kind}: linked script has no analytics ${url}`,
          !analyticsPattern.test(content), analyticsPattern.exec(content)?.[0] ?? null);
      }
    }
  }
}
let server, browser, context;
const cases = [];
try {
  // Port zero asks the OS for a free loopback listener; do not assume port 5173/4173.
  server = await preview({ preview: { host: '127.0.0.1', port: 0, strictPort: true, open: false } });
  const address = server.httpServer.address();
  if (!address || typeof address === 'string') throw new Error('Preview did not expose a TCP address');
  const origin = `http://127.0.0.1:${address.port}`;
  browser = await chromium.launch();
  for (const route of routes) for (const width of [390, 1440]) for (const javaScriptEnabled of [true, false]) {
    const scope = `${route} ${width} ${javaScriptEnabled ? 'JS' : 'noJS'}`;
    const blocked = [], posts = [], requests = [], errors = [], httpErrors = [];
    context = await browser.newContext({
      viewport: { width, height: 900 }, javaScriptEnabled, serviceWorkers: 'block',
      reducedMotion: 'reduce', acceptDownloads: true,
    });
    await context.route('**/*', requestRoute => {
      const request = requestRoute.request();
      const url = request.url();
      requests.push({ method: request.method(), url });
      if (request.method() === 'POST') posts.push(url);
      if (new URL(url).origin === origin && ['GET', 'HEAD'].includes(request.method()))
        return requestRoute.continue();
      blocked.push(url);
      return requestRoute.abort('blockedbyclient');
    });
    if (javaScriptEnabled) await context.addInitScript(() => {
      window.__printCalls = 0;
      window.print = () => { window.__printCalls++; };
    });
    const page = await context.newPage();
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => {
      if (m.type() === 'error' && !/ERR_BLOCKED_BY_CLIENT/.test(m.text())) errors.push(m.text());
    });
    page.on('response', r => {
      if (new URL(r.url()).origin === origin && r.status() >= 400) httpErrors.push([r.url(), r.status()]);
    });
    const response = await page.goto(origin + route, { waitUntil: 'networkidle' });
    check(scope, 'built HTTP 200', response?.status() === 200, response?.status());
    check(scope, 'built document has route-specific title', Boolean((await page.title()).trim()));
    check(scope, 'canonical', await page.locator('link[rel=canonical]').getAttribute('href') ===
      `https://shanmon74.ru${route}`);
    check(scope, 'one H1', await page.getByRole('heading', { level: 1 }).count() === 1);
    check(scope, 'static article without JS', (await page.locator('main').innerText()).trim().length > 300);
    check(scope, 'same-page anchors resolve', await page.locator('a[href^="#"]').evaluateAll(anchors =>
      anchors.every(a => !!a.hash.slice(1) && !!document.getElementById(decodeURIComponent(a.hash.slice(1))))));
    check(scope, 'zero outbound requests, including analytics', blocked.length === 0, blocked);
    check(scope, 'no URL query/hash carrying financial values', !new URL(page.url()).search);
    check(scope, 'no document overflow', await page.evaluate(() =>
      document.documentElement.scrollWidth <= window.innerWidth + 1));
    const crumb = page.getByRole('navigation', { name: 'Хлебные крошки' });
    check(scope, 'breadcrumb home', await crumb.getByRole('link', { name: 'Главная' }).getAttribute('href') === '/');
    check(scope, 'breadcrumb current', await crumb.locator('[aria-current=page]').count() === 1);
    if (width === 390) {
      const menu = page.locator('.nav-menu > summary');
      await menu.click();
      check(scope, 'mobile menu closes', await page.locator('.nav-menu').evaluate(el => !el.open));
      await menu.press('Enter');
      check(scope, 'mobile keyboard menu opens', await page.locator('.nav-menu').evaluate(el => el.open));
      await menu.press('Enter');
      check(scope, 'mobile keyboard menu closes again', await page.locator('.nav-menu').evaluate(el => !el.open));
    }
    if (route.startsWith('/pokupka/')) {
      const photos = page.locator('main figure img');
      check(scope, 'two labelled owned gallery images', await photos.count() === 2 &&
        await photos.evaluateAll(nodes => nodes.every(node =>
          node.alt.trim().length > 15 && /^\/images\/gallery\/(joystick|zadnya-chast)-shanmon-388h-400\.webp$/.test(node.getAttribute('src')))));
      const imageURLs = await photos.evaluateAll(nodes => nodes.flatMap(node =>
        [node.getAttribute('src'), ...node.getAttribute('srcset').split(',').map(part => part.trim().split(/\s+/)[0])]));
      for (const url of new Set(imageURLs)) {
        const imageResponse = await context.request.get(origin + url);
        check(scope, `local image HTTP 200 ${url}`, imageResponse.status() === 200,
          imageResponse.status());
      }
      check(scope, 'visible gallery images decode', await photos.evaluateAll(async nodes => {
        await Promise.all(nodes.map(node => node.decode()));
        return nodes.every(node => node.naturalWidth > 0 && node.naturalHeight > 0);
      }));
      const ticks = page.locator('input[data-check][type=checkbox]');
      check(scope, 'ten labelled checklist controls', await ticks.count() === 10 &&
        await ticks.evaluateAll(nodes => nodes.every(node => node.labels?.length > 0)));
      const print = page.locator('#print-checklist');
      if (javaScriptEnabled) {
        await ticks.first().focus();
        await page.keyboard.press('Space');
        check(scope, 'checklist keyboard toggles first item', await ticks.first().isChecked());
        check(scope, 'progress reflects checked item', /1\s*из\s*10/.test(await page.locator('#check-progress').innerText()));
        await print.click();
        check(scope, 'print button invokes browser print', await page.evaluate(() => window.__printCalls === 1));
      } else {
        check(scope, 'noJS checklist remains interactive', await ticks.first().isVisible() &&
          await page.locator('.editorial-print-fallback').isVisible());
      }
    }
    if (route.startsWith('/instrumenty/')) {
      const journal = page.getByRole('link', { name: /Скачать пустой шаблон журнала/ });
      check(scope, 'journal download link', await journal.getAttribute('download') === 'journal-prostoya-template.csv');
      const downloadPromise = page.waitForEvent('download');
      await journal.click();
      const download = await downloadPromise;
      const csv = await readFile(await download.path());
      check(scope, 'CSV UTF-8 BOM and empty journal', csv.subarray(0, 3).equals(Buffer.from([0xef, 0xbb, 0xbf])) &&
        csv.toString('utf8').trim().split(/\r?\n/).length === 1 &&
        csv.toString('utf8').includes('Наблюдение оператора') &&
        !/[0-9]{4}-[0-9]{2}-[0-9]{2}/.test(csv.toString('utf8')), {
        bytes: csv.length, prefixHex: csv.subarray(0, 3).toString('hex'),
      });
      if (javaScriptEnabled) {
        const form = page.locator('#downtime-form');
        check(scope, 'JS activates calculator only after listener installation',
          await form.isVisible() && await form.getByRole('button', { name: 'Рассчитать' }).isEnabled());
        const result = async id => (await page.locator(`#out-${id}`).innerText()).replace(/[\s\u00a0\u202f]/g, '');
        const fill = async values => {
          for (const [id, value] of Object.entries(values))
            await page.locator(`#${id}`).fill(String(value));
          await form.getByRole('button', { name: 'Рассчитать' }).click();
        };
        const example = { planned: 10, own: 0, replacement: 8, revenue: 1000,
          variable: 300, hire: 5000, extras: 1200 };
        await fill(example);
        const expected = { hours: '2', revenue: '2000', margin: '1400', net: '2600', extras: '1200', total: '5200' };
        const actual = Object.fromEntries(await Promise.all(Object.keys(expected).map(async id => [id, await result(id)])));
        check(scope, 'example: lost2 revenue2000 margin1400 net2600 total5200', Object.entries(expected)
          .every(([id, value]) => actual[id].includes(value)), actual);
        check(scope, 'no double counting of revenue and margin', actual.total.includes('5200') &&
          !actual.total.includes('7200'), actual);
        await fill({ ...example, planned: 8, replacement: 8 });
        check(scope, 'replacement fully covers hours: zero lost', (await result('hours')).includes('0') &&
          (await result('margin')).includes('0'));
        await fill({ ...example, planned: 1.5, own: 0.25, replacement: 0.75, hire: 0, extras: 0 });
        check(scope, 'fractional hours: 0.5 lost, margin350, replacement net−225, total125',
          (await result('hours')).includes('0,5') || (await result('hours')).includes('0.5'),
          await result('hours'));
        check(scope, 'fractional case total=125', (await result('total')).includes('125'), await result('total'));
        await fill({ ...example, planned: 0, own: 0, replacement: 0, hire: 0, extras: 0 });
        check(scope, 'zero inputs valid and total zero', (await result('total')).includes('0'), await result('total'));
        await fill({ ...example, planned: 10, own: 3, replacement: 8 });
        check(scope, 'overlap: hours cannot exceed plan', await page.locator('#calc-error').isVisible() &&
          !(await result('total')).includes('5200'));
        await fill({ ...example, planned: -1 });
        check(scope, 'negative hours rejected', await page.locator('#calc-error').isVisible());
        await fill({ ...example, revenue: '' });
        check(scope, 'missing revenue: dependent values not calculated',
          (await result('revenue')).includes('нерассчитано') &&
          (await result('margin')).includes('нерассчитано') &&
          (await result('total')).includes('нерассчитано'),
          { revenue: await result('revenue'), margin: await result('margin'), total: await result('total') });
        await fill({ ...example, variable: 1200 });
        check(scope, 'negative margin and warning', (await result('margin')).includes('−400') ||
          (await result('margin')).includes('-400'),
          { margin: await result('margin'), warning: await page.locator('#calc-warning').innerText() });
        check(scope, 'variable greater than revenue warning visible', await page.locator('#calc-warning').isVisible());
        check(scope, 'finance inputs never leak via URL or outbound requests',
          !new URL(page.url()).search && !new URL(page.url()).hash && blocked.length === 0 && posts.length === 0,
          { url: page.url(), blocked, posts });
      } else {
        const form = page.locator('#downtime-form');
        check(scope, 'noJS form hidden and submit disabled', await form.isHidden() &&
          await form.locator('button[type=submit]').isDisabled() &&
          await page.locator('#planned').isHidden());
        const beforeURL = page.url();
        const beforeRequests = requests.length;
        // Seed synthetic values through the test driver (not site JS) to emulate
        // prefilled fields. A no-JS user still cannot focus the hidden controls.
        await page.locator('#revenue').evaluate(input => { input.value = '73129'; });
        await page.locator('#planned').evaluate(input => { input.value = '13.75'; });
        // Keyboard input/Enter must not turn this into a GET carrying those values.
        await page.locator('main h1').click();
        await page.keyboard.press('Enter');
        check(scope, 'noJS attempted financial input/Enter sends no GET and changes no URL',
          page.url() === beforeURL && requests.length === beforeRequests &&
          !requests.some(request => /73129|13\.75|[?&](?:planned|own|replacement|revenue|variable|hire|extras)=/.test(request.url)),
          { beforeURL, afterURL: page.url(), requests: requests.slice(beforeRequests) });
        check(scope, 'noJS fallback and blank values', await page.locator('noscript').isVisible() &&
          (await page.locator('#out-total').innerText()).includes('не рассчитано'));
      }
    }
    if (javaScriptEnabled) {
      const axe = await new AxeBuilder({ page }).analyze();
      check(scope, 'axe no serious/critical', !axe.violations.some(v =>
        ['serious', 'critical'].includes(v.impact)),
      axe.violations.map(v => ({ id: v.id, impact: v.impact, count: v.nodes.length })));
    }
    check(scope, 'no outbound POST or finance transmission', posts.length === 0, posts);
    const cta = page.getByRole('link', { name: route.startsWith('/pokupka/') ? 'форму запроса' : 'запросе' });
    await cta.click();
    check(scope, 'editorial CTA reaches existing homepage request form',
      new URL(page.url()).pathname === '/' && new URL(page.url()).hash === '#contacts' &&
      await page.locator('#request-form').isVisible(), page.url());
    check(scope, 'no local/console errors', errors.length === 0 && httpErrors.length === 0,
      { errors, httpErrors });
    cases.push({ scope, blocked, posts, requests, errors, httpErrors });
    await context.close(); context = null;
  }
  const after = Object.fromEntries(await Promise.all(files.map(async file =>
    [file, createHash('sha256').update(await readFile(file)).digest('hex')])));
  check('build', 'source unchanged during QA', JSON.stringify(hashes) === JSON.stringify(after), { hashes, after });
} finally {
  await context?.close();
  await browser?.close();
  await server?.httpServer.close();
  await writeFile(`${out}/results.json`, JSON.stringify({
    label, browser: browser?.version(), sourceHashes: hashes, checks, cases,
    limitations: 'Built localhost Chromium only; external requests blocked; no real form delivery, field performance, indexing or screen-reader certification.',
  }, null, 2));
}
console.log(JSON.stringify({ out, passed: checks.filter(c => c.pass).length,
  failed: checks.filter(c => !c.pass) }, null, 2));
if (checks.some(c => !c.pass)) process.exitCode = 1;
