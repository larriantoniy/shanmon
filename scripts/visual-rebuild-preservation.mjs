import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import path from 'node:path';
import assert from 'node:assert/strict';

// Offline only: Python's standard-library HTMLParser never executes scripts or
// loads URLs. No browser, server, dependency installation or external requests.
const routes = ['index.html', ...['harakteristiki', 'lizing', 'shanmon-388', 'zapchasti-shanmon'].map(r => `${r}/index.html`)];
const files = [...routes, 'app.js', 'styles.css'];
const args = process.argv.slice(2);
if (args.includes('--help')) {
  console.log('HISTORICAL strict copy/head preservation utility, not the active SEO gate.\nUsage: node scripts/visual-rebuild-preservation.mjs --baseline /path/to/archived/site-snapshot [--candidate .] [--out reports/browser-qa/complete-visual-rebuild-LABEL] [--self-test]\nRequires seven historical source files and manifest.json. Authorized later SEO copy/head changes may intentionally fail these historical criteria. Active checks: seo-growth-check.py and visual-rebuild-targeted.mjs.');
  process.exit(0);
}
const option = name => {
  const i = args.indexOf(name);
  if (i < 0) return undefined;
  if (!args[i + 1] || args[i + 1].startsWith('--')) throw new Error(`Missing value: ${name}`);
  return args[i + 1];
};
for (let i = 0; i < args.length; i++) {
  if (['--baseline', '--candidate', '--out'].includes(args[i])) i++;
  else if (args[i] !== '--self-test') throw new Error(`Unknown argument: ${args[i]}`);
}
if (!option('--baseline')) throw new Error('Historical comparison requires explicit --baseline /path/to/archived/site-snapshot. See --help; use seo-growth-check.py for the active SEO gate.');
const baselineDir = path.resolve(option('--baseline'));
const candidateDir = path.resolve(option('--candidate') || '.');
const out = path.resolve(option('--out') || `reports/browser-qa/complete-visual-rebuild-preservation-${new Date().toISOString().replaceAll(':', '-')}`);
const artifactRoot = path.resolve('reports/browser-qa');
if (path.dirname(out) !== artifactRoot || !path.basename(out).startsWith('complete-visual-rebuild-')) {
  throw new Error('--out must be a NEW reports/browser-qa/complete-visual-rebuild-* directory');
}
const sha = s => createHash('sha256').update(s).digest('hex');
const stable = value => JSON.stringify(value, (_, v) => v && typeof v === 'object' && !Array.isArray(v)
  ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a.localeCompare(b))) : v);
const norm = s => s.replace(/\s+/gu, ' ').trim();
// Whitespace is presentation, punctuation/case/numbers are content. Compact
// matching tolerates inline spans and moving a paragraph into several blocks.
const compact = s => s.replace(/\s+/gu, '');

const parser = String.raw`
import json, sys, re
from html.parser import HTMLParser
class Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root={'tag':'root','attrs':{},'children':[]}
        self.stack=[self.root]
    def handle_starttag(self, tag, attrs):
        n={'tag':tag,'attrs':dict(attrs),'children':[]}
        self.stack[-1]['children'].append(n)
        if tag not in {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}:
            self.stack.append(n)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)
        if self.stack[-1]['tag']==tag: self.stack.pop()
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i]['tag']==tag:
                self.stack=self.stack[:i]
                return
    def handle_data(self, data):
        self.stack[-1]['children'].append(data)
def hidden(n):
    a=n['attrs']
    return n['tag'] in {'head','script','style','template','noscript'} or 'hidden' in a or a.get('aria-hidden')=='true' or bool(re.search(r'(display\s*:\s*none|visibility\s*:\s*hidden)',a.get('style',''),re.I))
def text(n, visible=False):
    if isinstance(n,str): return n
    if visible and hidden(n): return ''
    return ''.join(text(c,visible) for c in n['children'])
def walk(n, invisible=False):
    if isinstance(n,str): return
    invisible=invisible or hidden(n)
    yield n,invisible
    for c in n['children']: yield from walk(c,invisible)
def extract(html):
    p=Parser(); p.feed(html); p.close()
    nodes=list(walk(p.root))
    body=next((n for n,_ in nodes if n['tag']=='body'),p.root)
    return {
      'nodes':[{'tag':n['tag'],'attrs':n['attrs'],'text':text(n),'visibleText':text(n,True),'invisible':inv} for n,inv in nodes],
      'visibleText':text(body,True)
    }
print(json.dumps([extract(s) for s in json.load(sys.stdin)],ensure_ascii=False))
`;
function parseMany(htmls) {
  const result = spawnSync('python3', ['-c', parser], { input: JSON.stringify(htmls), encoding: 'utf8', maxBuffer: 32 * 1024 * 1024 });
  if (result.status !== 0 || result.error) throw new Error(`HTML parser failed: ${result.error || result.stderr}`);
  return JSON.parse(result.stdout);
}
const count = (haystack, needle) => needle ? haystack.split(needle).length - 1 : 0;
const sorted = a => a.map(stable).sort();
const checks = [];
function check(route, name, pass, evidence = {}) {
  checks.push({ route, name, pass: Boolean(pass), evidence });
}
function compare(file, beforeHTML, afterHTML, b, a, record = check) {
  const c = (name, pass, evidence) => record(file, name, pass, evidence);
  const nodes = (doc, tag) => doc.nodes.filter(n => n.tag === tag);
  const same = (name, before, after) => c(name, stable(before) === stable(after), { before, after });
  const head = html => html.match(/<head\b[^>]*>([\s\S]*?)<\/head\s*>/i)?.[1] ?? null;
  c('raw head exactly unchanged (including integration code)', head(beforeHTML) !== null && head(beforeHTML) === head(afterHTML),
    { baselineSHA256: sha(head(beforeHTML) || ''), candidateSHA256: sha(head(afterHTML) || '') });
  same('title exact', nodes(b, 'title').map(n => n.text), nodes(a, 'title').map(n => n.text));
  same('all meta attributes exact', sorted(nodes(b, 'meta').map(n => n.attrs)), sorted(nodes(a, 'meta').map(n => n.attrs)));
  const canon = doc => nodes(doc, 'link').filter(n => n.attrs.rel?.split(/\s+/).includes('canonical')).map(n => n.attrs);
  same('canonical exact', canon(b), canon(a));
  const schemas = doc => sorted(nodes(doc, 'script').filter(n => n.attrs.type === 'application/ld+json').map(n => JSON.parse(n.text)));
  same('JSON-LD semantic equality', schemas(b), schemas(a));
  same('H1 normalized text', nodes(b, 'h1').map(n => norm(n.text)), nodes(a, 'h1').map(n => norm(n.text)));
  const staticVisibleH1 = doc => nodes(doc, 'h1').filter(n => !n.invisible).map(n => norm(n.visibleText));
  same('H1 static visibility and visible text retained (not computed CSS)', staticVisibleH1(b), staticVisibleH1(a));
  const copyTags = new Set(['p', 'li', 'td', 'th', 'dt', 'dd', 'summary', 'h2', 'h3', 'h4', 'h5', 'h6', 'label', 'figcaption', 'caption', 'address', 'a', 'button', 'option']);
  const units = [...new Set(b.nodes.filter(n => !n.invisible && copyTags.has(n.tag)).map(n => norm(n.visibleText)).filter(Boolean))];
  const beforeText = compact(b.visibleText), afterText = compact(a.visibleText);
  const lost = units.map(text => ({ text, beforeCount: count(beforeText, compact(text)), afterCount: count(afterText, compact(text)) }))
    .filter(u => u.afterCount < u.beforeCount);
  c('visible copy retained (paragraph/list/table/FAQ/headings/CTA/labels; multiplicity)', !lost.length, { units: units.length, lost });
  const ids = doc => doc.nodes.map(n => n.attrs.id).filter(Boolean);
  const missingIDs = ids(b).filter(id => !ids(a).includes(id));
  c('all existing anchor and control IDs retained', !missingIDs.length, { missingIDs });
  const hrefs = doc => [...new Set(nodes(doc, 'a').map(n => n.attrs.href).filter(v => v !== undefined))].sort();
  const missingLinks = hrefs(b).filter(href => !hrefs(a).includes(href));
  c('all link destinations retained including tel/mailto', !missingLinks.length, { missingLinks, baselineDestinations: hrefs(b) });
  const formContract = doc => doc.nodes.filter(n => ['form', 'input', 'textarea', 'select', 'option', 'button'].includes(n.tag)).map(n => ({
    tag: n.tag, attrs: Object.fromEntries(Object.entries(n.attrs).filter(([k]) =>
      ['id', 'name', 'action', 'method', 'enctype', 'type', 'required', 'value', 'autocomplete', 'pattern', 'minlength', 'maxlength', 'multiple', 'form', 'formaction', 'formmethod'].includes(k)))
  }));
  same('form endpoints fields values and validation contracts exact', sorted(formContract(b)), sorted(formContract(a)));
  const hooks = doc => doc.nodes.filter(n => Object.keys(n.attrs).some(k => k.startsWith('data-'))).map(n => ({
    id: n.attrs.id || null, name: n.attrs.name || null,
    data: Object.fromEntries(Object.entries(n.attrs).filter(([k]) => k.startsWith('data-')))
  }));
  const missingHooks = hooks(b).filter(h => !hooks(a).some(x => stable(x) === stable(h)));
  c('existing data hooks retained independent of classes/layout', !missingHooks.length, { missingHooks });
  const scripts = doc => sorted(nodes(doc, 'script').filter(n => n.attrs.type !== 'application/ld+json').map(n => ({ attrs: n.attrs, code: n.text })));
  same('inline integrations and script references exact', scripts(b), scripts(a));
  const metrika = doc => ({
    scriptIDs: nodes(doc, 'script').flatMap(n => [...n.text.matchAll(/(?:ym\(\s*|[?&]id=)(\d+)/g)].map(m => m[1])).sort(),
    noscript: nodes(doc, 'noscript').map(n => norm(n.text)),
    pixels: nodes(doc, 'img').filter(n => /mc\.yandex\./.test(n.attrs.src || '')).map(n => n.attrs)
  });
  same('Metrika script/noscript IDs and pixel attributes exact', metrika(b), metrika(a));
}
const baseline = Object.fromEntries(await Promise.all(files.map(async f => [f, await readFile(path.join(baselineDir, f), 'utf8')])) );
const candidate = Object.fromEntries(await Promise.all(files.map(async f => [f, await readFile(path.join(candidateDir, f), 'utf8')])) );
const manifest = JSON.parse(await readFile(path.join(baselineDir, 'manifest.json'), 'utf8'));
for (const f of files) check(f, 'baseline manifest integrity', manifest[f] === sha(baseline[f]), { expected: manifest[f], actual: sha(baseline[f]) });
const parsed = parseMany([...routes.map(f => baseline[f]), ...routes.map(f => candidate[f])]);
for (const [i, f] of routes.entries()) compare(f, baseline[f], candidate[f], parsed[i], parsed[i + routes.length]);
// Navigation may be rebuilt. Preserve the entire existing form integration from
// its stable start marker, not obsolete navigation classes or layout structure.
const formMarker = 'const form = document.querySelector("#request-form");';
const formCode = s => s.includes(formMarker) ? s.slice(s.indexOf(formMarker)) : null;
check('app.js', 'form integration code exactly retained', formCode(baseline['app.js']) !== null &&
  formCode(baseline['app.js']) === formCode(candidate['app.js']),
{ baselineSHA256: sha(formCode(baseline['app.js']) || ''), candidateSHA256: sha(formCode(candidate['app.js']) || '') });

if (args.includes('--self-test')) {
  const html = baseline['index.html'];
  const mutations = [
    ['title loss', html.replace(/<title>[^<]+/, '<title>LOST'), 'title exact'],
    ['copy loss', html.replace('Оплата: 100% согласно КП.', 'LOST CONTENT'), 'visible copy retained'],
    ['anchor loss', html.replace('id="price"', 'id="lost-price"'), 'all existing anchor'],
    ['phone destination loss', html.replaceAll('tel:+79320199993', 'tel:+70000000000'), 'all link destinations'],
    ['field loss', html.replace('name="phone"', 'name="lost-phone"'), 'form endpoints'],
    ['Metrika ID loss', html.replaceAll('107081419', '100000000'), 'Metrika script'],
    ['schema loss', html.replace('"model": "388H"', '"model": "LOST"'), 'JSON-LD'],
    ['hidden retained copy', html.replace('<p>Оплата: 100% согласно КП.</p>', '<p hidden>Оплата: 100% согласно КП.</p>'), 'visible copy retained'],
    ['hidden H1', html.replace('<h1>', '<h1 hidden>'), 'H1 static visibility'],
    ['aria-hidden H1', html.replace('<h1>', '<h1 aria-hidden="true">'), 'H1 static visibility'],
    ['hidden H1 ancestor', html.replace('<h1>', '<div hidden><h1>').replace('</h1>', '</h1></div>'), 'H1 static visibility'],
    ['aria-hidden H1 ancestor', html.replace('<h1>', '<div aria-hidden="true"><h1>').replace('</h1>', '</h1></div>'), 'H1 static visibility'],
    ['inline display:none H1 ancestor', html.replace('<h1>', '<div style="display: none"><h1>').replace('</h1>', '</h1></div>'), 'H1 static visibility'],
    ['inline visibility:hidden H1 ancestor', html.replace('<h1>', '<div style="visibility: hidden"><h1>').replace('</h1>', '</h1></div>'), 'H1 static visibility'],
  ];
  for (const [name, changed, expected] of mutations) {
    assert.notEqual(changed, html, `Mutation must actually apply: ${name}`);
    const [before, after] = parseMany([html, changed]);
    const local = [];
    compare('index.html', html, changed, before, after, (route, name, pass) => local.push({ name, pass }));
    assert(local.some(c => c.name.startsWith(expected) && !c.pass), `Guard did not detect ${name}`);
    check('validator', `negative self-test detects ${name}`, true);
  }
  const changed = html.replace('<p>Оплата: 100% согласно КП.</p>', '<div>Оплата: <strong>100%</strong> согласно КП.</div>');
  assert.notEqual(changed, html);
  const [before, after] = parseMany([html, changed]);
  const local = [];
  compare('index.html', html, changed, before, after, (route, name, pass) => local.push({ name, pass }));
  assert(local.find(c => c.name.startsWith('visible copy retained'))?.pass, 'Hierarchy-only change must retain copy');
  check('validator', 'positive self-test allows changed hierarchy and inline emphasis', true);
  assert.notEqual(formCode(baseline['app.js']), formCode(baseline['app.js'].replace('payload?.ok !== true', 'false')));
  check('validator', 'negative self-test detects changed form acknowledgement code', true);
}
for (const f of files) check(f, 'candidate stable during offline run', sha(candidate[f]) === sha(await readFile(path.join(candidateDir, f))), {});
const summary = { total: checks.length, passed: checks.filter(c => c.pass).length, failed: checks.filter(c => !c.pass).length };
const report = {
  scope: 'Offline deterministic preservation only; not visual/browser/accessibility acceptance.',
  command: ['node', 'scripts/visual-rebuild-preservation.mjs', ...args],
  baselineDir, candidateDir, selfComparison: baselineDir === candidateDir,
  fingerprints: Object.fromEntries(files.map(f => [f, { baseline: sha(baseline[f]), candidate: sha(candidate[f]) }])),
  summary, checks,
  limitations: [
    'Static HTML visibility excludes hidden/aria-hidden and inline display:none/visibility:hidden, not CSS classes, clipping, viewport geometry or runtime changes.',
    'Copy comparison ignores whitespace, retains case/punctuation/numbers, and requires baseline text occurrences in the same route; it does not prove table label/value pairing or meaningful reading order.',
    'Link destinations are retained as a set; duplicate link count, labels-to-destination pairing and runtime navigation require browser QA.',
    'Raw head and integration code equality are deliberately stricter than semantic equivalence; report changes for review rather than silently accepting them.',
    'Form contract equality is static; delivery, validation behavior, retry, keyboard and focus require mocked browser checks.',
    'Styles are fingerprinted for stability only; images, all-width layouts, accessibility, SEO effect and production readiness are untested.',
  ]
};
await mkdir(path.dirname(out), { recursive: true });
await mkdir(out, { recursive: false });
await writeFile(path.join(out, 'preservation.json'), JSON.stringify(report, null, 2) + '\n');
await writeFile(path.join(out, 'README.md'), `# Offline preservation\n\n${report.scope}\n\nCommand: \`${report.command.join(' ')}\`\n\n${baselineDir === candidateDir ? '**BASELINE SELF-COMPARISON ONLY — current source not tested.**' : 'Baseline versus candidate comparison.'}\n\n${summary.passed}/${summary.total} passed; ${summary.failed} failed.\n\n${checks.filter(c => !c.pass).map(c => `- FAIL ${c.route}: ${c.name}`).join('\n')}\n\n## Limitations\n${report.limitations.map(s => `- ${s}`).join('\n')}\n`);
console.log(JSON.stringify({ out, selfComparison: report.selfComparison, summary }, null, 2));
if (summary.failed) process.exitCode = 1;
