# Воспроизводимая локальная QA

Активные тесты должны работать из checkout с установленными npm dependencies и Chromium, **без внешнего архива**.
Все результаты — свежие gitignored `reports/`. Метки должны быть уникальными.

```sh
npm ci
npm run build
npm run qa:unit
python3 scripts/seo-contract.test.py
npm run qa -- cleanup-review
node scripts/seo-growth-check.mjs --dist dist --out reports/seo/cleanup-review
node scripts/visual-rebuild-layout.mjs cleanup-layout
node scripts/visual-rebuild-targeted.mjs cleanup-targeted
node scripts/seo-growth-browser.mjs cleanup-built
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools/yandex -p 'test_*.py' -v
git diff --check
```

## Что проверяется
- `browser-qa.mjs`: пять routes, навигация, axe, keyboard/no-JS, формы и synthetic mocks; 91 исторический check сопоставляется с минимальным versioned contract.
- `seo-growth-check`: source + actual dist, metadata, canonical, sitemap/robots, anchors/schema/breadcrumbs, точные integration contracts.
- `visual-rebuild-layout`: пять routes × четыре ширины, overflow/layout.
- `visual-rebuild-targeted`: controls/comparison и сохранённые публичные content contracts.
- `seo-growth-browser`: actual dist preview, breadcrumbs/anchors/contact/FAQ/comparison и buffered init исходной Метрики.
- Offline Python suite: нормализация/пагинация/isolation collector без live API.

После перехода на минимальные contracts SEO gate содержит **499** checks (**513** с `--self-test`), а не прежние510: 12 integrity checks архивных файлов заменены одним completeness check. Все498 содержательных assertions сохранены. Детали provenance и исторических флагов — [scripts/README.md](../scripts/README.md).

Сохраняются исходные критерии; число проверок нельзя искусственно поддерживать padding или ослаблением assertions.
`--only` у основного browser runner — частичная диагностика, не полный PASS.

## Безопасность и ограничения
Loopback servers, fresh contexts, external-deny routes до navigation, только synthetic form data.
Не обращаться к production/admin, personal profiles или live accounts. Закрывать только собственные процессы.
MCP/permissions не являются OS/network sandbox.
Local HTTP200 не доказывает индексацию; schema parsing — rich-result eligibility; lab LCP/CLS — field CWV/INP.
QA не подтверждает реальную доставку форм, цели аналитики, квалифицированные лиды или поисковый рост.

## Исторические сравнения
`visual-rebuild-preservation.mjs` и `qa-built-smoke.py` — сохранённые historical utilities.
Для них нужен явно выбранный архивный baseline; strict head/copy comparison прежнего редизайна не является приёмкой последующих разрешённых SEO-правок.
Архив: [LOCAL_ARCHIVE.md](LOCAL_ARCHIVE.md).
Фактические результаты после cleanup: [CLEANUP_ACCEPTANCE.md](CLEANUP_ACCEPTANCE.md).
