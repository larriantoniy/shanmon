import { chromium } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { createServer } from 'vite';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import path from 'node:path';
import assert from 'node:assert/strict';

const routes = ['/', '/harakteristiki/', '/lizing/', '/shanmon-388/', '/zapchasti-shanmon/'];
const widths = [320, 390, 768, 1440];
const sourceFiles = routes.map(r => `${r === '/' ? '' : r.slice(1)}index.html`).concat(['styles.css', 'app.js']);
const plan = routes.flatMap(route => widths.map(width => ({ route, width, height: width === 1440 ? 900 : 844 })));
const localReadOnly = (url, method, origin) => new URL(url).origin === origin && ['GET', 'HEAD'].includes(method);
function imageFit({ fit, boxWidth, boxHeight, naturalWidth, naturalHeight }) {
  if (![boxWidth, boxHeight, naturalWidth, naturalHeight].every(n => Number.isFinite(n) && n > 0)) return false;
  if (['contain', 'scale-down'].includes(fit)) return true;
  if (fit === 'cover') {
    const scale = Math.max(boxWidth / naturalWidth, boxHeight / naturalHeight);
    return naturalWidth * scale <= boxWidth + 1 && naturalHeight * scale <= boxHeight + 1;
  }
  if (fit === 'none') return naturalWidth <= boxWidth + 1 && naturalHeight <= boxHeight + 1;
  // fill doesn't crop, but image distortion is not an acceptable substitute.
  return Math.abs(boxWidth / boxHeight - naturalWidth / naturalHeight) <= 0.01;
}
const args = process.argv.slice(2);
if (args.includes('--self-test')) {
  assert.deepEqual(args, ['--self-test'], 'Selftest cannot launch a matrix run');
  assert.equal(plan.length, 20);
  assert.equal(new Set(plan.map(p => `${p.route}:${p.width}`)).size, 20);
  const origin = 'http://127.0.0.1:4178';
  assert(localReadOnly(`${origin}/images/test.webp`, 'GET', origin));
  for (const [url, method] of [
    ['https://mc.yandex.ru/metrika/tag.js', 'GET'],
    ['https://formspree.io/f/xppzpzqj', 'POST'],
    [`${origin}/submit`, 'POST'],
    ['http://localhost:4178/', 'GET'],
    ['http://127.0.0.1:9999/', 'GET'],
  ]) assert(!localReadOnly(url, method, origin), `Must block ${method} ${url}`);
  const square = { boxWidth: 100, boxHeight: 100, naturalWidth: 200, naturalHeight: 100 };
  assert(imageFit({ ...square, fit: 'contain' }));
  assert(!imageFit({ ...square, fit: 'cover' }));
  assert(!imageFit({ ...square, fit: 'fill' }));
  assert(!imageFit({ ...square, fit: 'none' }));
  assert(imageFit({ ...square, boxWidth: 200, fit: 'cover' }));
  console.log('PASS offline selftest: 20-case matrix, request deny policy, hero fit geometry. No browser/server started.');
  process.exit(0);
}
if (args.length > 1 || (args[0] && !/^[\w.-]+$/.test(args[0]))) throw new Error('Usage: node scripts/visual-rebuild-layout.mjs [label] | --self-test');
const label = args[0] || `complete-visual-rebuild-layout-${new Date().toISOString().replaceAll(':', '-')}`;
if (!label.startsWith('complete-visual-rebuild-')) throw new Error('Label must start with complete-visual-rebuild-');
const out = path.resolve('reports/browser-qa', label);
await mkdir(path.dirname(out), { recursive: true });
await mkdir(out, { recursive: false });
const fingerprints = async () => Object.fromEntries(await Promise.all(sourceFiles.map(async file =>
  [file, createHash('sha256').update(await readFile(file)).digest('hex')])) );
const results = {
  label, started: new Date().toISOString(), command: ['node', 'scripts/visual-rebuild-layout.mjs', ...args],
  plan, checks: [], cases: [], sourceBefore: await fingerprints(),
  limitations: [
    'Local Chromium only; no physical devices, screen readers, production or real submissions.',
    'No form interaction/submission. Existing full QA remains mandatory and unchanged.',
    'H1 geometry and image fit are bounded computed-style/rectangle checks, not a proof of every visual property.',
    'Axe color-contrast incomplete results require manual review; no universal accessibility conformance claimed.',
    'Hero image need not be above fold; it is scrolled into view for its visibility check.',
  ],
};
const check = (scope, name, pass, evidence = {}) => results.checks.push({ scope, name, pass: Boolean(pass), evidence });
let server, browser, activeContext;

// Executed inside the page; no dependence on Node closures.
function geometry(element) {
  const rect = element.getBoundingClientRect();
  const style = getComputedStyle(element);
  const box = r => ({ left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height });
  let clip = { left: 0, right: innerWidth, top: 0, bottom: innerHeight };
  const ancestors = [];
  for (let a = element.parentElement; a; a = a.parentElement) {
    const s = getComputedStyle(a), r = a.getBoundingClientRect();
    if (/(hidden|clip|auto|scroll)/.test(s.overflowX)) { clip.left = Math.max(clip.left, r.left); clip.right = Math.min(clip.right, r.right); }
    if (/(hidden|clip|auto|scroll)/.test(s.overflowY)) { clip.top = Math.max(clip.top, r.top); clip.bottom = Math.min(clip.bottom, r.bottom); }
    if (s.display === 'none' || s.visibility === 'hidden' || Number(s.opacity) === 0 || a.hidden) ancestors.push(a.tagName);
  }
  const range = document.createRange();
  range.selectNodeContents(element);
  const textRects = [...range.getClientRects()].filter(r => r.width > 0 && r.height > 0).map(box);
  const clippingTextRects = textRects.filter(r => r.left < clip.left - 1 || r.right > clip.right + 1 || r.top < clip.top - 1 || r.bottom > clip.bottom + 1);
  return {
    text: element.textContent.trim(), rect: box(rect), clip, textRects, clippingTextRects,
    visible: rect.width > 0 && rect.height > 0 && style.display !== 'none' && style.visibility !== 'hidden' &&
      Number(style.opacity) > 0 && !element.hidden && !ancestors.length,
    hiddenAncestors: ancestors,
  };
}
async function settle(page) {
  await page.evaluate(() => new Promise(resolve => {
    let last = '', stable = 0;
    function tick() {
      const signature = `${scrollY}:${document.documentElement.scrollHeight}:${document.documentElement.scrollWidth}`;
      stable = last === signature ? stable + 1 : 0;
      last = signature;
      if (stable >= 3) resolve(); else requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }));
}
async function headerOverlap(page, target) {
  return target.evaluate(element => {
    const r = element.getBoundingClientRect();
    const headers = [...document.querySelectorAll('header,[role="banner"]')].map(h => {
      const b = h.getBoundingClientRect(), s = getComputedStyle(h);
      return { position: s.position, top: b.top, bottom: b.bottom, left: b.left, right: b.right,
        visible: b.width > 0 && b.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' };
    }).filter(h => h.visible && ['fixed', 'sticky'].includes(h.position));
    const overlaps = headers.filter(h => r.top < h.bottom - 1 && r.bottom > h.top + 1 && r.left < h.right && r.right > h.left);
    return { top: r.top, bottom: r.bottom, headers, overlaps };
  });
}
try {
  server = await createServer({ server: { host: '127.0.0.1', port: 4178, strictPort: true, open: false, hmr: false } });
  await server.listen();
  const address = server.httpServer.address();
  if (!address || typeof address === 'string') throw new Error('Expected own temporary TCP listener');
  const origin = `http://127.0.0.1:${address.port}`;
  results.origin = origin;
  browser = await chromium.launch();
  results.browser = browser.version();
  for (const entry of plan) {
    const scope = `${entry.route} ${entry.width}`, stem = `${entry.route === '/' ? 'home' : entry.route.split('/')[1]}-${entry.width}`;
    const data = { ...entry, blocked: [], posts: [], localErrors: [], pageErrors: [], consoleErrors: [] };
    results.cases.push(data);
    try {
      const context = activeContext = await browser.newContext({ viewport: { width: entry.width, height: entry.height }, serviceWorkers: 'block', reducedMotion: 'reduce' });
      context.setDefaultTimeout(10000);
      await context.route('**/*', route => {
        const request = route.request();
        if (request.method() === 'POST') data.posts.push({ url: request.url(), method: request.method() });
        if (!localReadOnly(request.url(), request.method(), origin)) {
          data.blocked.push({ url: request.url(), method: request.method() });
          return route.abort('blockedbyclient');
        }
        return route.continue();
      });
      await context.tracing.start({ screenshots: true, snapshots: true });
      const page = await context.newPage();
      page.on('pageerror', e => data.pageErrors.push(e.message));
      page.on('console', m => { if (m.type() === 'error') data.consoleErrors.push(m.text()); });
      page.on('response', r => { if (new URL(r.url()).origin === origin && r.status() >= 400) data.localErrors.push({ url: r.url(), status: r.status() }); });
      page.on('requestfailed', r => {
        if (new URL(r.url()).origin === origin) data.localErrors.push({ url: r.url(), failure: r.failure()?.errorText });
      });
      const response = await page.goto(origin + entry.route, { waitUntil: 'load' });
      await page.evaluate(() => document.fonts.ready);
      await settle(page);
      check(scope, 'HTTP 200', response?.status() === 200, { status: response?.status() });
      const headings = page.getByRole('heading', { level: 1, includeHidden: true });
      data.h1Count = await headings.count();
      check(scope, 'exactly one H1 in document', data.h1Count === 1, { count: data.h1Count });
      if (data.h1Count === 1) {
        data.h1 = await headings.evaluate(geometry);
        check(scope, 'H1 visible and unclipped in initial viewport', data.h1.visible && data.h1.textRects.length > 0 && !data.h1.clippingTextRects.length, data.h1);
        data.initialHeaderOverlap = await headerOverlap(page, headings);
        check(scope, 'header does not occlude initial H1', !data.initialHeaderOverlap.overlaps.length, data.initialHeaderOverlap);
      }

      // Move through the page, then explicitly load/decode rendered lazy images.
      // No fixed-duration sleeps or retries: decoding and geometry are awaited.
      await page.evaluate(async () => {
        for (let y = 0; y < document.documentElement.scrollHeight; y += Math.max(1, innerHeight * 0.8)) {
          scrollTo(0, y);
          await new Promise(resolve => requestAnimationFrame(resolve));
        }
      });
      data.images = await page.locator('img').evaluateAll(async images => Promise.all(images.map(async img => {
        const s = getComputedStyle(img), r = img.getBoundingClientRect();
        const rendered = r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
        let error = null;
        if (rendered) {
          img.loading = 'eager';
          try { await img.decode(); } catch (e) { error = e.message; }
        }
        return { src: img.getAttribute('src'), currentSrc: img.currentSrc, rendered, complete: img.complete, naturalWidth: img.naturalWidth, naturalHeight: img.naturalHeight, error };
      })));
      const broken = data.images.filter(i => i.rendered && (!i.complete || !i.naturalWidth || !i.naturalHeight || i.error));
      check(scope, 'all rendered images decode', !broken.length, { broken, images: data.images });
      await page.evaluate(() => scrollTo(0, 0));
      await settle(page);
      await page.screenshot({ path: `${out}/${stem}.hero.png` });
      await page.screenshot({ path: `${out}/${stem}.full.png`, fullPage: true });
      data.overflow = await page.evaluate(() => ({
        viewport: innerWidth, documentWidth: document.documentElement.scrollWidth,
        elements: [...document.querySelectorAll('body *')].map(e => {
          const r = e.getBoundingClientRect();
          return { tag: e.tagName, id: e.id, class: typeof e.className === 'string' ? e.className : '', text: e.textContent.trim().slice(0, 100), left: r.left, right: r.right, width: r.width };
        }).filter(r => r.width > 0 && (r.right > innerWidth + 1 || r.left < -1)),
      }));
      check(scope, 'true no document horizontal overflow', data.overflow.documentWidth <= entry.width + 1, data.overflow);

      const heroImage = page.locator('main section').first().locator('.hero__media img').first();
      const expectsHeroImage = entry.route !== '/shanmon-388/';
      if (expectsHeroImage) check(scope, 'hero media image exists', await heroImage.count() === 1);
      if (!expectsHeroImage && !await heroImage.count()) data.heroImage = {
        applicable: false, reason: 'Baseline /shanmon-388/ has no hero product image; rebuilt hero uses a model summary, not a 388H photo.',
      };
      if (await heroImage.count()) {
        await heroImage.scrollIntoViewIfNeeded();
        await settle(page);
        data.heroImage = await heroImage.evaluate(img => {
          const r = img.getBoundingClientRect(), s = getComputedStyle(img);
          let left = Math.max(0, r.left), right = Math.min(innerWidth, r.right), top = Math.max(0, r.top), bottom = Math.min(innerHeight, r.bottom);
          const hidden = [];
          for (let a = img; a; a = a.parentElement) {
            const c = getComputedStyle(a), b = a.getBoundingClientRect();
            if (c.display === 'none' || c.visibility === 'hidden' || Number(c.opacity) === 0 || a.hidden) hidden.push(a.tagName);
            if (/(hidden|clip|auto|scroll)/.test(c.overflowX)) { left = Math.max(left, b.left); right = Math.min(right, b.right); }
            if (/(hidden|clip|auto|scroll)/.test(c.overflowY)) { top = Math.max(top, b.top); bottom = Math.min(bottom, b.bottom); }
          }
          return { src: img.currentSrc, fit: s.objectFit, boxWidth: img.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight),
            boxHeight: img.clientHeight - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom), naturalWidth: img.naturalWidth, naturalHeight: img.naturalHeight,
            visibleWidth: Math.max(0, right - left), visibleHeight: Math.max(0, bottom - top), hidden };
        });
        check(scope, 'hero image visible when scrolled into view', data.heroImage.visibleWidth > 0 && data.heroImage.visibleHeight > 0 && !data.heroImage.hidden.length, data.heroImage);
        check(scope, 'hero image object-fit does not crop or distort', imageFit(data.heroImage), data.heroImage);
      }
      await page.evaluate(() => scrollTo(0, 0));
      await settle(page);
      const menu = page.locator('details').filter({ has: page.getByRole('navigation', { includeHidden: true }) }).first();
      const summary = menu.locator('summary');
      const menuButton = page.getByRole('button', { name: /меню|menu/i }).first();
      const responsiveDisclosure = await menu.count() && await summary.isVisible();
      const responsiveButton = !responsiveDisclosure && await menuButton.count() && await menuButton.isVisible();
      if (responsiveDisclosure || responsiveButton) {
        const toggle = responsiveDisclosure ? summary : menuButton;
        const isOpen = async () => responsiveDisclosure ? await menu.getAttribute('open') !== null : await menuButton.getAttribute('aria-expanded') === 'true';
        if (await isOpen()) { await toggle.click(); await settle(page); }
        await toggle.click();
        check(scope, 'responsive menu opens', await isOpen());
        await page.keyboard.press('Escape');
        check(scope, 'Escape closes responsive menu', !await isOpen());
        if (await isOpen()) await toggle.click();
        await toggle.click();
        // Dispatch to a real page element outside the menu, without link/form action.
        // Mouse coordinates are chosen from the main content, outside menu/toggle.
        const outside = await page.locator('main').evaluate((main, selector) => {
          const r = main.getBoundingClientRect();
          for (const x of [2, innerWidth - 2, innerWidth / 2]) for (const y of [innerHeight - 2, Math.max(r.top + 4, innerHeight / 2)]) {
            const e = document.elementFromPoint(x, y);
            if (e && main.contains(e) && !e.closest('a,button,input,textarea,select,summary,details') && !e.closest(selector)) return { x, y };
          }
          return null;
        }, responsiveDisclosure ? 'details' : '[role="navigation"],nav');
        check(scope, 'outside-menu test point available', Boolean(outside));
        if (outside) {
          await page.mouse.click(outside.x, outside.y);
          check(scope, 'outside click closes responsive menu', !await isOpen(), outside);
        }
        if (await isOpen()) await toggle.click();
      } else {
        data.menu = { responsiveControlVisible: false, reason: 'No visible disclosure summary/menu button at this viewport; desktop/inline navigation, not a menu interaction pass.' };
      }
      const nextSection = page.locator('main section').nth(1);
      if (await nextSection.count()) {
        await nextSection.evaluate(e => e.scrollIntoView({ block: 'start', behavior: 'instant' }));
        await settle(page);
        const firstContent = nextSection.locator('h2,h3,p').first();
        if (await firstContent.count()) {
          data.scrolledContent = await headerOverlap(page, firstContent);
          check(scope, 'sticky header does not occlude first content after section scroll', !data.scrolledContent.overlaps.length, data.scrolledContent);
        } else check(scope, 'first content available for section scroll check', false);
      } else check(scope, 'second content section exists for scroll check', false);
      await page.evaluate(() => scrollTo(0, 0));
      await settle(page);
      const axe = await new AxeBuilder({ page }).withRules(['color-contrast']).analyze();
      data.contrast = { violations: axe.violations, incomplete: axe.incomplete, passes: axe.passes.map(p => p.id) };
      await writeFile(`${out}/${stem}.contrast.json`, JSON.stringify(data.contrast, null, 2));
      check(scope, 'axe effective text contrast has no violations', !axe.violations.length, { violations: axe.violations.map(v => ({ id: v.id, nodes: v.nodes.length })), incomplete: axe.incomplete.map(v => ({ id: v.id, nodes: v.nodes.length })) });
      check(scope, 'no local HTTP/request failures or page exceptions', !data.localErrors.length && !data.pageErrors.length, { localErrors: data.localErrors, pageErrors: data.pageErrors });
      // Blocked analytics can legitimately generate browser console errors:
      // retain every message and distinguish other console errors explicitly.
      const unexpectedConsoleErrors = data.consoleErrors.filter(m => !/net::ERR_BLOCKED_BY_CLIENT/.test(m));
      check(scope, 'no unexpected console errors', !unexpectedConsoleErrors.length, { unexpectedConsoleErrors, all: data.consoleErrors });
      check(scope, 'no POST attempts (all non-read requests blocked)', !data.posts.length, data.posts);
    } catch (error) {
      data.fatal = { message: error.message, stack: error.stack };
      check(scope, 'case completes', false, data.fatal);
    } finally {
      if (activeContext) {
        try { await activeContext.tracing.stop({ path: `${out}/${stem}.trace.zip` }); }
        catch (e) { check(scope, 'trace saved', false, { message: e.message }); }
        try { await activeContext.close(); }
        catch (e) { check(scope, 'context closed', false, { message: e.message }); }
        activeContext = undefined;
      }
    }
  }
} catch (error) {
  results.fatal = { message: error.message, stack: error.stack };
  check('runner', 'matrix completes', false, results.fatal);
} finally {
  if (activeContext) await activeContext.close().catch(e => check('runner', 'context cleanup', false, { message: e.message }));
  if (browser) await browser.close().catch(e => check('runner', 'browser cleanup', false, { message: e.message }));
  if (server) await server.close().catch(e => check('runner', 'server cleanup', false, { message: e.message }));
  try {
    results.sourceAfter = await fingerprints();
    results.sourceStable = sourceFiles.every(f => results.sourceBefore[f] === results.sourceAfter[f]);
    check('runner', 'all five route HTML plus CSS/app stable', results.sourceStable, { before: results.sourceBefore, after: results.sourceAfter });
  } catch (e) { results.sourceStable = false; check('runner', 'source fingerprint completion', false, { message: e.message }); }
  check('runner', 'all 20 matrix cases executed', results.cases.length === plan.length, { executed: results.cases.length, expected: plan.length });
  results.finished = new Date().toISOString();
  results.summary = { total: results.checks.length, passed: results.checks.filter(c => c.pass).length, failed: results.checks.filter(c => !c.pass).length };
  await writeFile(`${out}/report.json`, JSON.stringify(results, null, 2) + '\n');
  await writeFile(`${out}/README.md`, `# Supplemental all-route layout matrix\n\nCommand: \`${results.command.join(' ')}\`\n\n${results.summary.passed}/${results.summary.total} passed; ${results.summary.failed} failed; sourceStable=${results.sourceStable}.\n\n## Failures\n${results.checks.filter(c => !c.pass).map(c => `- ${c.scope}: ${c.name}`).join('\n') || 'None.'}\n\n## Limitations\n${results.limitations.map(l => `- ${l}`).join('\n')}\n\nScreenshots still require human visual inspection. This runner does not replace the original full QA suite.\n`);
}
console.log(JSON.stringify({ out, summary: results.summary, sourceStable: results.sourceStable }, null, 2));
if (results.summary.failed || results.fatal) process.exitCode = 1;
