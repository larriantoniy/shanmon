import { chromium, expect } from '@playwright/test';
import { preview } from 'vite';
import { readFile, writeFile, mkdir, readdir } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { FORM_ENDPOINT, responseFor } from './qa-fixtures.mjs';

const label = process.argv[2] ?? `gallery-${new Date().toISOString().replace(/[:.]/g, '-')}-${process.pid}`;
if (process.argv.length > 3 || !/^[a-zA-Z0-9][a-zA-Z0-9_-]*$/.test(label)) {
  throw new Error('Usage: node scripts/gallery-qa.mjs [new-output-label]; use letters, digits, "_" or "-".');
}
const out = `reports/browser-qa/${label}`;
// Fixed pre-gallery project revision, so the retention checks survive committing this task.
const baselineRef = '4ca610037d1065ad63eed473b402c22d11de2d4b';
await mkdir('reports/browser-qa', { recursive: true });
await mkdir(out); // Refuse existing evidence directories instead of overwriting.
const results = { checks: [], cases: [], assets: [], limitations: [
  'Local built Chromium only; no real leads, external analytics, screen reader or real-device testing.',
  'Targeted gallery scope, not full five-route regression. Original app body retained with one authorized gallery import; baseline not modified.',
] };
const check = (scope, name, pass, evidence) => results.checks.push({ scope, name, pass: !!pass, evidence });
const old = file => execFileSync('git', ['show', `${baselineRef}:${file}`], { encoding: 'utf8' });
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
// WebP container dimensions, independent of OS image utilities or browser setup.
function webpDimensions(bytes) {
  if (bytes.length < 20 || bytes.toString('ascii', 0, 4) !== 'RIFF' ||
      bytes.toString('ascii', 8, 12) !== 'WEBP') throw new Error('Invalid WebP container');
  const end = bytes.readUInt32LE(4) + 8;
  if (end > bytes.length) throw new Error('Truncated WebP container');
  for (let offset = 12; offset + 8 <= end;) {
    const type = bytes.toString('ascii', offset, offset + 4);
    const size = bytes.readUInt32LE(offset + 4), start = offset + 8;
    if (start + size > end) throw new Error('Truncated WebP chunk');
    if (type === 'VP8X' && size >= 10) {
      return { width: bytes.readUIntLE(start + 4, 3) + 1, height: bytes.readUIntLE(start + 7, 3) + 1 };
    }
    if (type === 'VP8 ' && size >= 10 && bytes.subarray(start + 3, start + 6).equals(Buffer.from([0x9d, 0x01, 0x2a]))) {
      return { width: bytes.readUInt16LE(start + 6) & 0x3fff, height: bytes.readUInt16LE(start + 8) & 0x3fff };
    }
    if (type === 'VP8L' && size >= 5 && bytes[start] === 0x2f) {
      const bits = bytes.readUInt32LE(start + 1);
      return { width: (bits & 0x3fff) + 1, height: ((bits >>> 14) & 0x3fff) + 1 };
    }
    offset = start + size + (size & 1);
  }
  throw new Error('No supported WebP dimension chunk');
}
const seoContract = JSON.parse(await readFile('scripts/fixtures/seo-before.json', 'utf8'));
results.integration = {
  baselineRef, baselineAppSHA256: seoContract.appSHA256,
  currentAppSHA256: sha(await readFile('app.js')),
  note: 'SEO integration contract permits only the original app or one authorized gallery import followed by the exact original body. Module script attributes stay identical; original app body is checked byte-for-byte below. No baselines changed.',
};
for (const file of ['index.html', 'harakteristiki/index.html']) {
  const source = await readFile(file, 'utf8'), baseline = old(file);
  check(file, 'head / meta / schema / module entries exact', source.split('</head>')[0] === baseline.split('</head>')[0]);
  const hero = html => html.match(/<section\b[^>]*class="[^"]*\bhero\b[\s\S]*?<\/section>/)?.[0];
  check(file, 'hero exact', !!hero(source) && hero(source) === hero(baseline));
  const integrations = html => [...html.matchAll(/<script\b[\s\S]*?<\/script>|<noscript>[\s\S]*?<\/noscript>|<form\b[\s\S]*?<\/form>/g)].map(m => m[0]);
  check(file, 'forms / analytics / scripts exact', JSON.stringify(integrations(source)) === JSON.stringify(integrations(baseline)));
  if (file === 'index.html') {
    const section = /<section id="gallery"[\s\S]*?<\/section>/;
    check(file, 'all content outside gallery exact', source.replace(section, '') === baseline.replace(section, ''));
  } else {
    check(file, 'all content outside added cab photos exact',
      source.replace(/        <div class="photo-grid cab-photos">[\s\S]*?        <\/div>\n/, '') === baseline);
  }
}
for (const file of ['lizing/index.html', 'shanmon-388/index.html', 'zapchasti-shanmon/index.html']) {
  check(file, 'source byte-identical', await readFile(file, 'utf8') === old(file));
}
check('app.js', 'original navigation and form implementation byte-identical after new import',
  (await readFile('app.js', 'utf8')) === 'import "./gallery.js";\n\n' + old('app.js'));
for (const name of await readdir('public/images/gallery')) {
  if (!name.endsWith('.webp')) continue;
  const file = `public/images/gallery/${name}`;
  const bytes = await readFile(file);
  results.assets.push({ file, ...webpDimensions(bytes), bytes: bytes.length, sha256: sha(bytes) });
}
for (const name of await readdir('public/images/gallery/originals')) {
  const source = await readFile(`assets/${name}`), copy = await readFile(`public/images/gallery/originals/${name}`);
  results.assets.push({ file: `public/images/gallery/originals/${name}`, source: `assets/${name}`, ...webpDimensions(source), bytes: source.length, sha256: sha(source) });
  check(name, 'public original byte-identical', sha(source) === sha(copy));
}

let server, browser;
try {
  server = await preview({ preview: { host: '127.0.0.1', port: 4189, strictPort: true, open: false } });
  const origin = 'http://127.0.0.1:4189';
  browser = await chromium.launch();
  results.browser = browser.version();
  for (const route of ['/', '/harakteristiki/']) for (const width of [390, 1440]) {
    const scope = `${route} ${width}`;
    const context = await browser.newContext({ viewport: { width, height: 900 }, serviceWorkers: 'block' });
    const requests = [], blocked = [], errors = [], posts = [];
    await context.route('**/*', r => {
      const request = r.request(), url = request.url();
      if (url === FORM_ENDPOINT && request.method() === 'POST') {
        posts.push('synthetic mocked POST');
        return r.fulfill(responseFor('success'));
      }
      if (new URL(url).origin === origin && ['GET', 'HEAD'].includes(request.method())) {
        requests.push(new URL(url).pathname);
        return r.continue();
      }
      blocked.push(url);
      return r.abort('blockedbyclient');
    });
    const page = await context.newPage();
    page.on('pageerror', e => errors.push(e.message));
    try {
      await page.goto(origin + route, { waitUntil: 'networkidle' });
      check(scope, 'no original images on initial load', !requests.some(p => p.includes('/gallery/originals/')));
      const photos = page.locator(route === '/' ? '[data-photo-gallery] img' : '.cab-photos img');
      check(scope, 'expected photo count', await photos.count() === (route === '/' ? 6 : 2));
      check(scope, 'gallery below fold', await photos.first().evaluate(e => e.getBoundingClientRect().top > innerHeight));
      check(scope, 'all thumbnails lazy and responsive', await photos.evaluateAll(imgs => imgs.every(i => i.loading === 'lazy' && i.srcset.includes('400w') && i.srcset.includes('760w') && i.width > 0 && i.height > 0)));
      for (const photo of await photos.all()) {
        await photo.scrollIntoViewIfNeeded();
        await expect(photo).toHaveJSProperty('complete', true);
        await expect.poll(() => photo.evaluate(i => i.naturalWidth)).toBeGreaterThan(0);
      }
      const data = await photos.evaluateAll(imgs => imgs.map(i => ({
        src: i.currentSrc, naturalWidth: i.naturalWidth, width: i.getBoundingClientRect().width,
        alt: i.alt, caption: i.closest('figure').querySelector('figcaption').textContent,
      })));
      check(scope, 'unique photos', new Set(data.map(i => i.src)).size === data.length);
      check(scope, 'captions and descriptive alt', data.every(i => i.alt.includes('388H') && i.caption.trim()));
      check(scope, 'srcset selection at DPR1', data.every(i => i.src.endsWith(width === 390 ? '-400.webp' : '-760.webp')), data.map(i => i.src.split('/').pop()));
      check(scope, 'no originals from scrolling thumbnails', !requests.some(p => p.includes('/gallery/originals/')));
      check(scope, 'no horizontal overflow', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      check(scope, 'responsive columns', await photos.first().evaluate(i => getComputedStyle(i.closest('.photo-grid')).gridTemplateColumns.split(' ').length) === (route === '/' && width === 1440 ? 3 : 2));
      if (route === '/') {
        const links = page.locator('[data-photo-gallery] a'), dialog = page.locator('.photo-dialog');
        await links.first().scrollIntoViewIfNeeded();
        if (width === 1440) {
          await page.locator('#gallery').screenshot({ path: `${out}/desktop-gallery.png` });
          await page.evaluate(() => scrollTo(0, 0));
          await page.screenshot({ path: `${out}/desktop-hero.png` });
        }
        await links.first().focus();
        await page.keyboard.press('Tab');
        await page.keyboard.press('Shift+Tab');
        check(scope, 'keyboard opener has visible focus ring', await links.first().evaluate(a => {
          const style = getComputedStyle(a);
          return a === document.activeElement && style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) >= 2;
        }));
        await page.keyboard.press('Enter');
        await expect(dialog).toBeVisible();
        await expect.poll(() => dialog.locator('img').evaluate(i => i.complete && i.naturalWidth > 0)).toBeTruthy();
        check(scope, 'opening focuses close button', await dialog.locator('[data-close]').evaluate(b => b === document.activeElement));
        check(scope, 'one requested original only on open', new Set(requests.filter(p => p.includes('/gallery/originals/'))).size === 1);
        check(scope, 'background inert and scroll locked', await page.evaluate(() => getComputedStyle(document.documentElement).overflow === 'hidden' && document.querySelector('dialog').matches(':modal')));
        await page.keyboard.press('Tab');
        check(scope, 'focus trapped', await dialog.evaluate(d => d.contains(document.activeElement)));
        check(scope, 'modal keyboard control has visible focus ring', await dialog.evaluate(d => {
          const style = getComputedStyle(document.activeElement);
          return d.contains(document.activeElement) && style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) >= 2;
        }));
        await page.keyboard.press('Shift+Tab');
        await page.keyboard.press('ArrowRight');
        await expect(dialog.locator('figcaption')).toContainText('2 / 6');
        await page.keyboard.press('ArrowLeft');
        await expect(dialog.locator('figcaption')).toContainText('1 / 6');
        await page.keyboard.press('ArrowLeft');
        await expect(dialog.locator('figcaption')).toContainText('6 / 6');
        check(scope, 'keyboard next/previous and wrap', true);
        await dialog.locator('[data-next]').click();
        await expect(dialog.locator('figcaption')).toContainText('1 / 6');
        check(scope, 'named next control works', true);
        check(scope, '44px controls', await dialog.locator('button').evaluateAll(bs => bs.every(b => b.getBoundingClientRect().width >= 44 && b.getBoundingClientRect().height >= 44)));
        check(scope, 'image not upscaled', await dialog.locator('img').evaluate(i => i.getBoundingClientRect().width <= i.naturalWidth));
        if (width === 390) await page.screenshot({ path: `${out}/mobile-dialog.png` });
        for (let n = 0; n < 6; n++) {
          await expect.poll(() => dialog.locator('img').evaluate(i => i.complete && i.naturalWidth > 0)).toBeTruthy();
          check(scope, `original ${n + 1} loaded with preserved aspect and no upscale`, await dialog.locator('img').evaluate(i => {
            const box = i.getBoundingClientRect();
            return box.width <= i.naturalWidth && box.height <= i.naturalHeight &&
              Math.abs(box.width / box.height - i.naturalWidth / i.naturalHeight) < 0.01;
          }));
          await page.keyboard.press('ArrowRight');
        }
        await page.keyboard.press('Escape');
        await expect(dialog).not.toBeVisible();
        await expect.poll(() => links.first().evaluate(a => document.activeElement === a && getComputedStyle(document.documentElement).overflow !== 'hidden')).toBeTruthy();
        check(scope, 'Escape restores focus and scroll', await links.first().evaluate(a => document.activeElement === a && getComputedStyle(document.documentElement).overflow !== 'hidden'));
        await links.nth(4).click();
        await expect.poll(() => dialog.locator('img').evaluate(i => i.complete && i.naturalWidth > 0)).toBeTruthy();
        check(scope, 'smallest original not upscaled', await dialog.locator('img').evaluate(i => i.getBoundingClientRect().width <= i.naturalWidth));
        await dialog.locator('[data-close]').click();
        await expect(dialog).not.toBeVisible();
        await expect.poll(() => links.nth(4).evaluate(a => document.activeElement === a)).toBeTruthy();
        check(scope, 'close button restores specific opener', await links.nth(4).evaluate(a => document.activeElement === a));
        // Modifier clicks must keep their native anchor behavior (no modal interception).
        check(scope, 'modified click is not prevented', await links.first().evaluate(a => {
          const event = new MouseEvent('click', { bubbles: true, cancelable: true, ctrlKey: true });
          let prevented;
          a.addEventListener('click', e => {
            prevented = e.defaultPrevented;
            e.preventDefault(); // Test-only stopper, after the application's listener.
          }, { once: true });
          a.dispatchEvent(event);
          return prevented === false && !document.querySelector('dialog').open;
        }));
        const form = page.locator('#request-form');
        await page.locator('#request-submit').click();
        check(scope, 'form validation unchanged', posts.length === 0 && await page.locator('#form-errors').isVisible());
        await form.locator('[name=name]').fill('QA SYNTHETIC');
        await form.locator('[name=phone]').fill('+0 (000) 000-00-00');
        await form.locator('[name=consent]').check();
        await page.locator('#request-submit').click();
        await expect(form).toHaveAttribute('data-state', 'success');
        check(scope, 'synthetic-only mocked form acknowledgement', posts.length === 1);
      } else if (width === 390) {
        await page.locator('.cab-photos').screenshot({ path: `${out}/mobile-cab.png` });
      }
      check(scope, 'no uncaught page errors', errors.length === 0, errors);
      results.cases.push({ scope, photos: data, originalRequests: [...new Set(requests.filter(p => p.includes('/originals/')))], blocked, posts });
    } finally { await context.close(); }
  }
  for (const width of [390, 1440]) {
    const context = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 900 }, serviceWorkers: 'block' });
    await context.route('**/*', r => new URL(r.request().url()).origin === origin && r.request().method() === 'GET' ? r.continue() : r.abort());
    const page = await context.newPage();
    await page.goto(origin);
    const link = page.locator('[data-photo-gallery] a').first();
    const href = await link.getAttribute('href');
    await link.click();
    await expect.poll(() => page.locator('img').evaluate(i => i.naturalWidth)).toBeGreaterThan(0);
    check(`no-JS ${width}`, 'ordinary anchor opens full original image', new URL(page.url()).pathname === href);
    await context.close();
  }
} catch (error) {
  check('runner', 'completed without exception', false, error.stack);
} finally {
  await browser?.close();
  await server?.close();
  results.passed = results.checks.filter(c => c.pass).length;
  results.failed = results.checks.filter(c => !c.pass).length;
  await writeFile(`${out}/results.json`, JSON.stringify(results, null, 2));
  console.log(JSON.stringify({ passed: results.passed, failed: results.failed, failures: results.checks.filter(c => !c.pass), out }, null, 2));
  if (results.failed) process.exitCode = 1;
}
