# Local regression tests

Active gates use tracked, minimal public contracts in `scripts/fixtures/`, **not**
archived reports, analytics exports or previous `node_modules`. From a clean
checkout:

```sh
npm ci
npx playwright install chromium
npm run qa:unit
python3 scripts/seo-contract.test.py
npm run build
python3 scripts/seo-growth-check.py --dist dist --self-test --out reports/seo/clean-check
node scripts/visual-rebuild-layout.mjs --self-test
node scripts/visual-rebuild-targeted.mjs --self-test
npm run qa -- clean-browser
node scripts/visual-rebuild-layout.mjs complete-visual-rebuild-clean-layout
node scripts/visual-rebuild-targeted.mjs complete-visual-rebuild-clean-targeted
node scripts/seo-growth-browser.mjs clean-built-browser
```

Run browser commands **sequentially**: each owns a strict loopback listener on
`127.0.0.1:4178`. Fresh isolated Chromium contexts block external requests before
navigation. Form tests use synthetic data and mocked responses, never real leads.
Chromium installation requires the usual free Playwright browser download once;
no private/local environment files are needed. Python uses only its standard
library. Reports/screenshots/traces are recreated under ignored `reports/`.
Choose new output labels on repeat runs; existing evidence is not overwritten.

Current expected results: original QA units **8/8**, synthetic SEO units **14/14**,
full browser **326/326**, layout **330/330**, targeted **186/186**, built browser
**123/123**. Pre-gallery SEO source/build checks were **499/499**, or **513/513** with the 14
self-tests. The old **510** included 12 hashes of complete archived source files:
these are replaced by one versioned-contract completeness check, not fake
padding. All remaining **498** source/build assertions (including per-link,
asset, schema, form, H1, canonical, original tracking, module and app checks) and
metadata/copy/schema change flags match the historical final report exactly.
Counts can legitimately change when public link/asset inventory changes; do not
lower criteria to restore a count.

Gallery-only checks (after `npm run build`):
`node scripts/gallery-qa.mjs new-gallery-label` (**108** assertions, loopback port
4189, four screenshots). The optional label defaults to a unique timestamp/PID;
existing output directories are rejected. WebP metadata is read using Node
buffers (VP8/VP8L/VP8X), without OS image tools. This is not a full-route regression.
The SEO app contract accepts the original SHA or exactly
`import "./gallery.js";\n\n` followed by the byte-identical original body and a
local `gallery.js`. The immutable original SHA and historical baseline mode are
retained; arbitrary imports, duplicate imports and body edits remain failures.

## Fixture provenance

- `browser-before.json`: exactly 91 original `{name, pass}` pairs in original
  order, plus the originating results-file SHA256. No performance/network data.
- `visual-before.json`: FAQ applicability for five routes and exact normalized
  model comparison row/cell sequence and text, plus the five source hashes.
- `seo-before.json`: five public H1/form/metadata/integration/module contracts,
  numeric-price/schema-claim allowlists, copy/schema hashes (not full copy),
  original app hash, route/intent IDs and original source manifest hashes.
  Public counter snippet/noscript are allowlisted verbatim; these are not private
  analytics records. Intent IDs are explicit fixture labels, not demand evidence.

`extract-regression-contracts.py` is an optional historical migration utility:
it takes explicit `--browser`, `--visual`, `--seo` site/QA snapshot paths and
regenerates these contracts. It is **not** part of normal test execution. Never
point it at raw analytics exports. Regenerating a baseline requires independent
review, not an attempt to make a failing candidate pass.

## Historical tools (not active gates)

- `visual-rebuild-preservation.mjs --help`: requires explicit `--baseline`
  directory with seven original source files and `manifest.json`. Its strict
  old copy/head-preservation rules intentionally predate authorized SEO edits.
- `qa-built-smoke.py --help`: requires explicit `--baseline` archived homepage
  HTML; compares original edges/sitemap order. Also predates authorized SEO work.
- `seo-growth-check.py --baseline /path/to/snapshot ...` retains full historical
  snapshot validation and its 12 integrity checks; `--baseline-only` requires
  that explicit snapshot. The default does not access the archive.

No hardcoded owner archive paths. These tools do not prove production readiness,
live lead delivery, real-device/screen-reader behavior, factual approval,
indexing, rankings, field CWV or conversion impact.
