import { chromium } from '@playwright/test';
import { createServer } from 'vite';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import path from 'node:path';
import assert from 'node:assert/strict';

const routes = ['/', '/harakteristiki/', '/lizing/', '/shanmon-388/', '/zapchasti-shanmon/'];
const widths = [320, 390, 768, 1440];
const sourceFiles = routes.map(r => `${r === '/' ? '' : r.slice(1)}index.html`).concat(['styles.css', 'app.js']);
const groups = {
  phone: '.header-phone',
  attachments: '.attachment-card a',
  faq: '.faq summary',
  quietHero: '.hero .text-link',
};
const readableHeading = lines => lines.length > 0 && lines.length <= 3 && lines.every(n => n >= 2);
const targetFits = ({ width, height }) => width >= 44 && height >= 44;
const allowed = (url, method, origin) => new URL(url).origin === origin && ['GET', 'HEAD'].includes(method);
const args = process.argv.slice(2);
if (args.includes('--self-test')) {
  assert.deepEqual(args, ['--self-test']);
  assert(targetFits({ width: 44, height: 44 }));
  assert(!targetFits({ width: 120, height: 24 }));
  assert(!targetFits({ width: 43.99, height: 44 }));
  assert(readableHeading([7, 4]));
  assert(!readableHeading([1, 1, 1, 1, 1, 1, 1]));
  assert(!readableHeading([7, 4, 1]));
  assert(!readableHeading([]));
  assert(!allowed('https://formspree.io/f/xppzpzqj', 'POST', 'http://127.0.0.1:1234'));
  assert(!allowed('http://127.0.0.1:1234/', 'POST', 'http://127.0.0.1:1234'));
  console.log('PASS offline targeted selftest: strict 44px geometry, heading line counts, request policy. No browser/server started.');
  process.exit(0);
}
if (args.length > 1 || (args[0] && !/^complete-visual-rebuild-[\w.-]+$/.test(args[0]))) throw new Error('Use one complete-visual-rebuild-* label or --self-test');
const label = args[0] || `complete-visual-rebuild-targeted-${new Date().toISOString().replaceAll(':', '-')}`;
const out = path.resolve('reports/browser-qa', label);
await mkdir(path.dirname(out), { recursive: true });
await mkdir(out, { recursive: false });
const fingerprints = async () => Object.fromEntries(await Promise.all(sourceFiles.map(async file =>
  [file, createHash('sha256').update(await readFile(file)).digest('hex')])) );
const baseline = JSON.parse(await readFile(new URL('./fixtures/visual-before.json', import.meta.url), 'utf8'));
assert.equal(baseline.version, 1);
const baselineModel = baseline.comparisonRows;
const baselineFAQ = baseline.faq;
const results = {
  label, command: ['node', 'scripts/visual-rebuild-targeted.mjs', ...args], started: new Date().toISOString(),
  sourceBefore: await fingerprints(), checks: [], cases: [],
  criteria: {
    targets: 'Every rendered specified target must be at least 44x44 CSS px; hidden controls are recorded separately.',
    comparison: 'At 320/390, each of three columns >=112 CSS px; headings <=3 lines, no single-character lines; table internally scrollable, wrapper focusable/labelled, ArrowRight changes scrollLeft.',
    relationships: 'Exact normalized row/cell sequence and cell text equality to saved baseline.',
  },
  limitations: [
    'Local Chromium geometry/keyboard checks, not a substitute for human visual inspection or screen-reader testing.',
    'Only specified target groups; this is not a universal target-size audit.',
    'Empty invalid homepage submit exercises error summary without synthetic personal data or network send. All POSTs are blocked, not fulfilled.',
    'Internal-route native forms are not submitted. Existing full mocked form QA remains required.',
    'Readable-column threshold is a bounded regression criterion, not proof that every reader finds the table usable.',
  ],
};
const check = (scope, name, pass, evidence = {}) => results.checks.push({ scope, name, pass: Boolean(pass), evidence });
let server, browser, context;
async function targets(page, selector) {
  return page.locator(selector).evaluateAll(elements => elements.map(e => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return { tag: e.tagName, text: e.textContent.trim(), width: r.width, height: r.height,
      rendered: r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none',
      href: e.getAttribute('href') };
  }));
}
try {
  server = await createServer({ server: { host: '127.0.0.1', port: 4178, strictPort: true, open: false, hmr: false } });
  await server.listen();
  const address = server.httpServer.address();
  if (!address || typeof address === 'string') throw new Error('No own TCP listener');
  const origin = `http://127.0.0.1:${address.port}`;
  results.origin = origin;
  browser = await chromium.launch();
  results.browser = browser.version();
  for (const route of routes) for (const width of widths) {
    const scope = `${route} ${width}`, stem = `${route === '/' ? 'home' : route.split('/')[1]}-${width}`;
    const data = { route, width, blocked: [], posts: [], pageErrors: [], localErrors: [], targets: {} };
    results.cases.push(data);
    try {
      context = await browser.newContext({ viewport: { width, height: 900 }, serviceWorkers: 'block', reducedMotion: 'reduce' });
      context.setDefaultTimeout(10000);
      await context.route('**/*', requestRoute => {
        const request = requestRoute.request();
        if (request.method() === 'POST') data.posts.push({ url: request.url(), method: request.method() });
        if (!allowed(request.url(), request.method(), origin)) {
          data.blocked.push({ url: request.url(), method: request.method() });
          return requestRoute.abort('blockedbyclient');
        }
        return requestRoute.continue();
      });
      await context.tracing.start({ screenshots: true, snapshots: true });
      const page = await context.newPage();
      page.on('pageerror', e => data.pageErrors.push(e.message));
      page.on('response', r => { if (new URL(r.url()).origin === origin && r.status() >= 400) data.localErrors.push({ url: r.url(), status: r.status() }); });
      const response = await page.goto(origin + route, { waitUntil: 'load' });
      await page.evaluate(() => document.fonts.ready);
      check(scope, 'HTTP 200', response?.status() === 200, { status: response?.status() });
      for (const [name, selector] of Object.entries(groups)) {
        const measured = data.targets[name] = await targets(page, selector);
        const rendered = measured.filter(t => t.rendered);
        if (name === 'phone' || (name === 'faq' && baselineFAQ[route]) || (route === '/' && ['attachments', 'quietHero'].includes(name))) {
          check(scope, `${name}: expected targets exist and render`, rendered.length > 0, measured);
        }
        if (!measured.length) data.targets[`${name}Applicability`] = {
          applicable: false, reason: name === 'faq' && !baselineFAQ[route] ? 'No FAQ targets in this route baseline.' : 'Target group not present on this route.',
        };
        if (rendered.length) check(scope, `${name}: all targets >=44x44 CSS px`, rendered.every(targetFits), rendered);
      }
      if (route === '/') {
        const form = page.getByRole('form', { name: 'Форма заявки', exact: true });
        await form.getByRole('button', { name: 'Отправить заявку', exact: true }).click();
        const errors = page.locator('#form-errors');
        await errors.waitFor({ state: 'visible' });
        data.targets.formErrors = await targets(page, '.form__errors a');
        const rendered = data.targets.formErrors.filter(t => t.rendered);
        check(scope, 'invalid synthetic submit exposes error links', rendered.length >= 3, data.targets.formErrors);
        check(scope, 'all visible form error links >=44x44 CSS px', rendered.length >= 3 && rendered.every(targetFits), rendered);
        await errors.screenshot({ path: `${out}/${stem}.invalid-errors.png` });
      }
      if (route === '/shanmon-388/' && [320, 390].includes(width)) {
        const wrapper = page.locator('#comparison .table-wrap');
        check(scope, 'comparison has exactly one table wrapper', await wrapper.count() === 1);
        await wrapper.scrollIntoViewIfNeeded();
        data.comparison = await wrapper.evaluate((element, baselineRows) => {
          const norm = s => s.replace(/\s+/g, ' ').trim();
          const rows = table => [...table.querySelectorAll('tr')].map(tr => [...tr.querySelectorAll('th,td')].map(cell => norm(cell.textContent)));
          const table = element.querySelector('table'), bounds = element.getBoundingClientRect();
          const headerCells = [...table.rows[0].cells];
          const headings = headerCells.map(cell => {
            const lines = new Map(), walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
              const text = walker.currentNode;
              for (let i = 0; i < text.length; i++) {
                if (/\s/.test(text.textContent[i])) continue;
                const range = document.createRange();
                range.setStart(text, i); range.setEnd(text, i + 1);
                const r = range.getBoundingClientRect();
                if (r.width && r.height) {
                  const key = Math.round(r.top * 2) / 2;
                  lines.set(key, (lines.get(key) || 0) + 1);
                }
              }
            }
            return { text: norm(cell.textContent), width: cell.getBoundingClientRect().width, lineCharacterCounts: [...lines.values()] };
          });
          const labelRef = element.getAttribute('aria-labelledby');
          const label = element.getAttribute('aria-label') || (labelRef ? labelRef.split(/\s+/).map(id => document.getElementById(id)?.textContent || '').join(' ').trim() : '');
          return { headings, columns: headerCells.length, rows: rows(table), baselineRows,
            wrapper: { width: bounds.width, left: bounds.left, right: bounds.right, clientWidth: element.clientWidth, scrollWidth: element.scrollWidth,
              overflowX: getComputedStyle(element).overflowX, tabIndex: element.tabIndex, role: element.getAttribute('role'), label },
            documentWidth: document.documentElement.scrollWidth, viewport: innerWidth };
        }, baselineModel);
        const c = data.comparison;
        check(scope, 'comparison preserves exact baseline row/cell relationships', JSON.stringify(c.rows) === JSON.stringify(c.baselineRows), { before: c.baselineRows, after: c.rows });
        check(scope, 'comparison three readable columns >=112 CSS px', c.columns === 3 && c.headings.every(h => h.width >= 112), c.headings);
        check(scope, 'comparison headings not one-character streams', c.headings.every(h => readableHeading(h.lineCharacterCounts)), c.headings);
        check(scope, 'comparison overflow confined inside wrapper', c.documentWidth <= width + 1 && c.wrapper.left >= -1 &&
          c.wrapper.right <= width + 1 && ['auto', 'scroll'].includes(c.wrapper.overflowX) && c.wrapper.scrollWidth > c.wrapper.clientWidth, c);
        check(scope, 'comparison focusable labelled region', c.wrapper.tabIndex >= 0 && c.wrapper.role === 'region' && Boolean(c.wrapper.label.trim()), c.wrapper);
        await wrapper.evaluate(e => { e.scrollLeft = 0; });
        await wrapper.focus();
        check(scope, 'comparison wrapper receives keyboard focus', await wrapper.evaluate(e => document.activeElement === e));
        await wrapper.screenshot({ path: `${out}/${stem}.comparison-left.png` });
        await page.keyboard.press('ArrowRight');
        // A missing scroll is a failed condition, not a skipped precondition.
        try {
          await page.waitForFunction(() => document.querySelector('#comparison .table-wrap').scrollLeft > 0);
          data.comparison.scrollAfterArrow = await wrapper.evaluate(e => e.scrollLeft);
          check(scope, 'ArrowRight scrolls comparison internally', true, { scrollLeft: data.comparison.scrollAfterArrow });
        } catch (e) { check(scope, 'ArrowRight scrolls comparison internally', false, { message: e.message }); }
        await wrapper.screenshot({ path: `${out}/${stem}.comparison-after-arrow.png` });
        await wrapper.evaluate(e => { e.scrollLeft = e.scrollWidth - e.clientWidth; });
        await wrapper.screenshot({ path: `${out}/${stem}.comparison-right.png` });
        await wrapper.evaluate(e => { e.scrollLeft = 0; });
        await page.locator('#comparison').screenshot({ path: `${out}/${stem}.comparison-section.png` });
      }
      await page.evaluate(() => scrollTo(0, 0));
      await page.screenshot({ path: `${out}/${stem}.hero.png` });
      check(scope, 'no POST attempts from invalid form or other interactions', !data.posts.length, data.posts);
      check(scope, 'no page exceptions or local HTTP errors', !data.pageErrors.length && !data.localErrors.length, { pageErrors: data.pageErrors, localErrors: data.localErrors });
    } catch (e) {
      data.fatal = { message: e.message, stack: e.stack };
      check(scope, 'targeted case completes', false, data.fatal);
    } finally {
      if (context) {
        try { await context.tracing.stop({ path: `${out}/${stem}.trace.zip` }); }
        catch (e) { check(scope, 'trace saved', false, { message: e.message }); }
        await context.close().catch(e => check(scope, 'context closed', false, { message: e.message }));
        context = undefined;
      }
    }
  }
} catch (e) {
  results.fatal = { message: e.message, stack: e.stack };
  check('runner', 'targeted matrix completes', false, results.fatal);
} finally {
  if (context) await context.close().catch(e => check('runner', 'context cleanup', false, { message: e.message }));
  if (browser) await browser.close().catch(e => check('runner', 'browser cleanup', false, { message: e.message }));
  if (server) await server.close().catch(e => check('runner', 'server cleanup', false, { message: e.message }));
  try {
    results.sourceAfter = await fingerprints();
    results.sourceStable = sourceFiles.every(f => results.sourceBefore[f] === results.sourceAfter[f]);
    check('runner', 'all five HTML plus CSS/app stable', results.sourceStable, { before: results.sourceBefore, after: results.sourceAfter });
  } catch (e) { results.sourceStable = false; check('runner', 'source fingerprint completion', false, { message: e.message }); }
  check('runner', 'all 20 targeted cases executed', results.cases.length === 20, { actual: results.cases.length });
  results.finished = new Date().toISOString();
  results.summary = { total: results.checks.length, passed: results.checks.filter(c => c.pass).length, failed: results.checks.filter(c => !c.pass).length };
  await writeFile(`${out}/report.json`, JSON.stringify(results, null, 2) + '\n');
  await writeFile(`${out}/README.md`, `# Targeted controls and comparison\n\nCommand: \`${results.command.join(' ')}\`\n\n${results.summary.passed}/${results.summary.total} passed; ${results.summary.failed} failed; sourceStable=${results.sourceStable}.\n\n## Failures\n${results.checks.filter(c => !c.pass).map(c => `- ${c.scope}: ${c.name}`).join('\n') || 'None.'}\n\n## Criteria\n${Object.entries(results.criteria).map(([k, v]) => `- ${k}: ${v}`).join('\n')}\n\n## Limitations\n${results.limitations.map(v => `- ${v}`).join('\n')}\n`);
}
console.log(JSON.stringify({ out, summary: results.summary, sourceStable: results.sourceStable }, null, 2));
if (results.summary.failed || results.fatal) process.exitCode = 1;
