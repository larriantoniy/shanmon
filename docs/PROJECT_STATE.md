# Текущее состояние SHANMON

Обновлено: 2026-12-16. Это оперативная память, не журнал всех прошлых итераций.

## Релиз восьми маршрутов — опубликован 2026-12-16
- По разрешению владельца выпущены `/pokupka/proverka-ekskavatora-pogruzchika/`, `/instrumenty/raschet-prostoya-ekskavatora-pogruzchika/` и `/sravnenie/shanmon-388h-jcb-4cx/`. Сохранены пять прежних URL; сравнение включено во входы Vite, sitemap и внутреннюю ссылку из `/harakteristiki/`. Исторические отметки «не опубликовано» ниже относятся к локальному этапу до этого решения.
- Предрелизный build: ровно 8 HTML; SEO source/dist+self-tests **891/891**; браузер двух новых редакционных страниц **232/232**, JCB **69/69**, полная регрессия пяти прежних URL **334/334** (0 skipped), unit **8/8**, contracts **14/14**, diff-check PASS. Reality Checker независимо сверил 17 staged файлов и факты, запустил build (14 modules, 8 HTML), browser 232/232 + 69/69, unit 8/8 и contracts 14/14; итоговый предрелизный gate **PASS WITH NOTES**, без P0/P1. В коммит не включены изменения `.opencode/`, `AGENTS.md` и другие посторонние правки.
- Релизный коммит `bdba270` отправлен в `origin/main`, сервер `/home/deploy/shanmon` на `myvps` обновлён чистым `git pull --ff-only`. Rollback image `shanmon-site:rollback-20261216-bdba270` = `sha256:f3a0ec93febee286d2098294f7a7f6b95d0ec83a6c39851263ca577a9a9073b9`; новый image `sha256:06dd71e0560a394704ebe0291f9be2c95b0bbb349d33dbcb62f640b1068bfd48`. Сборка Docker и `nginx -t` PASS; обновлён только контейнер сайта. Caddy и 3x-ui сохранили ID/start/restart counts. Production HTTPS: **49/49 PASS**, 48 файлов побайтно совпадают с локальным `dist`, неизвестный URL — 404. Артефакты: `reports/orchestrator/release-eight-20261216.md` и `release-eight-20261216-http.json` (gitignored).
- Проверки не доказывают индексацию, SEO-рост и доставку заявок. Калькулятор не отправляет финансовые поля; на новых страницах нет Метрики до отдельного privacy-safe решения. Измерять индексацию, показы, клики и подтверждённые квалифицированные обращения с сопоставимыми окнами 14/30/60/90 дней; эффект пока UNKNOWN. Актуальная политика Git push — только Orchestrator, точная команда `git push origin main` с подтверждением; это не разрешает production/deploy.

## Два локальных SEO-эксперимента — EXPERIMENT READY, не опубликованы
- Созданы локальные `/pokupka/proverka-ekskavatora-pogruzchika/` (10 критериев, оглавление, чекбоксы/печать, две разрешённые фотографии узлов 388H) и `/instrumenty/raschet-prostoya-ekskavatora-pogruzchika/` (расчёт невыполненных часов, выручки, маржи, нетто замещения и допрасходов, условный пример 5 200 ₽, пустой CSV-журнал с BOM). Добавлены Vite-входы, sitemap, две ссылки с главной, локальные JS/CSS и отдельный eight-route SEO fixture; исходные пять URL и предыдущий черновик сравнения сохраняются.
- На новых страницах нет Метрики: Webvisor существующего счётчика мог бы захватить финансовые поля; pageview/goal-измерения для них также отсутствуют до отдельного privacy-safe решения. Calculator не сохраняет/не отправляет введённые данные. После выявленного Reality Checker P1 noJS GET-утечки форма скрыта и кнопка отключена без JS, активируются только после регистрации обработчика; формулы и CSV доступны без JS. Тот же Checker независимо проверил отсутствие GET/изменения URL/history на своём фактическом loopback-порту и подтвердил устранение P1.
- Финальная сборка 8 маршрутов PASS, SEO source/dist+self-tests **895/895**, браузер двух новых страниц **211/211** (390/1440, JS/no-JS, расчёты/ошибки/печать/CSV/фото/приватность), регрессия старых страниц **334/334**, unit **8/8**, contracts **14/14**, layout **330/330**, targeted **186/186**, built-browser **123/123**, `git diff --check` PASS. Сравнение 4CX остаётся отдельным непубличным черновиком. Независимый gate: **EXPERIMENT READY только локально**, без открытых P0/P1. Подробные границы, артефакты, гипотеза, откат и план мониторинга — `reports/orchestrator/expert-content-implementation-20261215.md` (gitignored).
- Частотность Wordstat, региональный SERP, индексация, трафик, квалифицированные обращения и поведение реальных устройств `UNKNOWN`; отсутствие данных не отменяет локальный эксперимент. На том локальном этапе publication/commit/merge/push/deploy не выполнялись; актуальные условия push см. в `DECISIONS.md`.

Предыдущая редакторская оценка двух текстов и ограничения источников — в `reports/orchestrator/expert-content-rewrite-20261215.md`; её HOLD на создание URL пересмотрен явным решением владельца о локальном эксперименте выше.

## Сравнительное SEO — EXPERIMENT READY локально, выпуск изолирован
- Существующий черновик `/sravnenie/shanmon-388h-jcb-4cx/` переработан в техническое сравнение 388H с **каталожным JCB 4CX Sitemaster Eco с телескопической рукоятью** (JCB Sales, 9999/5756 ru-RU, редакция 11/20, изд. 4 T2/T3, PDF с. 16–22). В 11 строках указаны источники и несовпадающие методики; варианты КПП, насосов и ковшей JCB не выданы за оснащение одной машины. Даны прикладные выводы по пяти видам работ. Это не паспорт предлагаемого сегодня JCB в России. Поисковая частотность, индексация, обращения и эффект `UNKNOWN`.
- До приёмки черновик исключён из `vite.config.js`, production sitemap и публичной ссылки в `/harakteristiki/`; исходник сохранён. Семь выпускаемых маршрутов — пять существующих и две другие готовые страницы — остались в build. После приёмки **изоляция сохраняется до отдельно разрешённого релиза**: не включать страницу в сборку автоматически.
- Финальная проверка: build PASS (ровно 7 HTML), SEO source/dist **842/842**, браузер исходного черновика на localhost **77/77** (390/1440, JS/no-JS), регрессия двух других страниц **237/237**, unit **8/8**, `git diff --check` PASS. Reality Checker независимо сверил JCB PDF и SHANMON owner-confirmed факты, повторил SEO 842/842, draft 77/77 и ready-two 237/237; P0/P1 нет, вердикт **EXPERIMENT READY только локально**. Отчёт: `reports/orchestrator/jcb-comparison-readiness-20261215.md` (gitignored). Commit/push/deploy не выполнялись.
- Запрос владельца от 2026-12-14 на ещё два варианта сравнений: исследованы 388H/Lonking 83C (кабина/управление) и 388H/XCMG WZ30-25 (идентификация точной модели); обе идеи **HOLD** без первичных паспортов нужных версий РФ и достаточного отличия от уже созданного чек-листа. Два новых URL не создавались; источники, условия разблокировки и отсутствие Wordstat/Яндекс TOP-10 — `reports/orchestrator/competitor-two-options-20261214.md` (gitignored).
- По запросу владельца в локальный черновик сравнения 388H/JCB 4CX добавлен оригинальный раздел «Можно ли понять надёжность по отзывам?» — о проверке наработки, характера неисправностей и длительности простоя; без вымышленного опыта или статистики 388H. Обновлены якорь раздела, дата редакции и оговорка источников. `npm run build` PASS, SEO source/dist **683/683** (`reports/seo/guide-reliability-20261214/report.json`), browser **65/65** (`reports/browser-qa/guide-reliability-20261214/results.json`), Axe 390/1440 **0 нарушений**, явные маркеры раздела в dist **5/5**, `git diff --check` PASS. Это локальная QA, не разрешение на публикацию.

## Фотогалерея — опубликована 2026-12-13
- Владелец одобрил галерею шести разных фото на главной и два тематических фото в характеристиках; используются существующие разрешённые assets.
- Ветка `feat/photo-gallery-20261213`. Сохраняются первый экран, дизайн, URL/SEO, формы и аналитика. Увеличение фото — без autoplay/тяжёлых библиотек, с keyboard/focus доступностью и адаптивной загрузкой.
- Реализованы6фото/увеличение с Escape/стрелками/возвратом фокуса и2фото кабины/управления в характеристиках; lazy srcset400/760, оригиналы только по запросу. Hero/head/forms/analytics и остальные3страницы сохранены.
- Build прошёл:9 modules,109ms. Первичная SEO-проверка выявила32 несовпадения fallback-размеров (исправлены в8img) и exact-app-SHA контракт из-за нового gallery import. Базовые fixtures не менялись: проверяется прежний SHA исходного тела app.js с единственным явно разрешённым импортом gallery.js; mutation/duplicate/other-import/missing-module тесты добавлены.
- Финальная проверка: source/build SEO+self-tests **631/631**, targeted built-browser **108/108** (главная/характеристики,390/1440, lazy/srcset, все оригиналы, dialog/keyboard/focus, no-JS fallback, synthetic mocked form), unit **8/8**, negative SEO/helper **14/14**, diff-check PASS. Parent просмотрел код, diff, реальные desktop/mobile screenshots и финальные JSON; дополнительный review-agent не запускался.
- Evidence: `reports/seo/gallery-tools-final-20261213-2205/report.json`, `reports/browser-qa/gallery-tools-final-20261213-2205/` (JSON+4screenshots). Первичные artifacts с замечаниями сохранены отдельно. Полная регрессия пяти routes, другие браузеры/реальные устройства, assistive technology и field performance не проверялись.
- По отдельному разрешению «Публикуем» выполнена предрелизная полная регрессия **332/332**, source/build SEO+self-tests **631/631**, unit **8/8+14/14**, build PASS (9modules,126ms), diff-check PASS. Новые6ссылок на фото добавили проверки к прежним326; original91 сохранены.
- Feature commit `46b6d25`, merge/published site revision `aa89ecf`, origin/main→чистый fast-forward pull на `myvps`. Docker build и nginx-t PASS, пересоздан только nginx с `--no-deps --no-build`; Caddy/3x-ui IDs/start/restarts не изменились.
- Production HTTPS **31/31 PASS**:28файлов (5HTML, robots/sitemap, hero, CSS/JS,18gallery assets) побайтно равны принятой dist; подтверждены6ссылок галереи,2фото характеристик и404. Без browser JS, analytics и реальных форм.
- Rollback на VPS: `shanmon-site:rollback-20261213-7eb02677d5fc`; новый image `sha256:f3a0ec93febee286d2098294f7a7f6b95d0ec83a6c39851263ca577a9a9073b9`. Evidence: `reports/orchestrator/gallery-deploy-20261213-http.json`, `reports/browser-qa/gallery-release-20261213/`, `reports/seo/gallery-release-20261213/`.
- Статус: DONE, исходная feature-ветка сохранена. Разрешение этой публикации не распространяется на новые релизы.

## Публикация 2026-12-12 — выполнена по отдельному разрешению
- Проверенный код отправлен в `origin/main` после merge; на `myvps`, `/home/deploy/shanmon`, выполнен чистый fast-forward pull до `5e90ace`.
- Docker build Vite5.4.21 и `nginx -t` прошли. Обновлён только `nginx` через `up -d --no-deps --no-build nginx`; Caddy и3x-ui сохранили прежние container IDs, время запуска и restart counts.
- Production HTTPS **11/11 PASS**: пять HTML, robots/sitemap, CSS/JS и hero image побайтно совпали с принятой локальной dist; неизвестный URL вернул404. Формы и analytics JS не запускались.
- Rollback image сохранён на VPS: `shanmon-site:rollback-20261212-5b55ae0b47d5`. Новый image: `sha256:4a875e18729b1106a4304a3d0c6dbcc33ff2cbf30b513b52ccf283156a698db3`.
- Известные ограничения сборки:6 npm vulnerabilities (1moderate/5high); QA-only `@axe-core/playwright` требует Node>=22.12, builder использует Node20. Сборка прошла; runtime — статический Nginx, Node/devDependencies туда не копируются. Исправление зависимостей отдельно.
- Исторически причиной permission blocker было то, что активен был Build. Актуальная push policy: только точный `git push origin main` от Orchestrator требует подтверждения; production/deploy отдельно не разрешены.
- Evidence: gitignored `reports/orchestrator/deploy-20261212-http.json`. Прежние отметки «без deploy» ниже относятся к локальной cleanup-приёмке, не отменяют эту публикацию.

## Сайт
- Завершены локальный визуальный rebuild и SEO пяти существующих URL.
- Сохранены окончательный UI/UX, маршруты, H1, формы, интеграции и одобренные факты.
- Новых посадочных нет: самостоятельный спрос/ценность для них не доказаны.
- SEO: metadata, перелинковка, breadcrumbs/BreadcrumbList, навигация характеристик, размеры, пояснения по лизингу/запчастям, price FAQ и сравнение моделей.
- Исходный счётчик Метрики `107081419` установлен однократно на каждой странице. Расширение покрытия меняет сопоставимость будущих измерений; цели и privacy/consent требуют проверки владельца.

## Принятая проверка до очистки
Parent: source/build SEO **510/510**, полный browser QA **326/326**, layout **330/330**, targeted **186/186**, built runtime **123/123**, unit **8/8**, build и diff-check PASS.
Reality Checker независимо: SEO **510/510**, full browser **326/326**, targeted **21/21**, unit **8/8**, build и diff-check PASS. Вердикт — **PASS ограниченного локального scope**.

Исторические свидетельства сохранены вне Git, а не удалены: [LOCAL_ARCHIVE.md](LOCAL_ARCHIVE.md).
Результат проверки после cleanup/merge фиксируется в [CLEANUP_ACCEPTANCE.md](CLEANUP_ACCEPTANCE.md).

## Очистка и воспроизводимость
- Финальные девять site-файлов защищены SHA-256 manifest; cleanup не разрешает менять дизайн/SEO.
- Raw analytics, прежние отчёты, snapshots и прототипы архивируются вне рабочей копии.
- В Git остаются код, тесты, минимальные публичные test contracts, синтетические fixtures и активная документация.
- Collector по умолчанию относится только к SHANMON; offline suite после очистки **55/55**.
- Cleanup завершён и локально слит в `main`: site `8cde040`, cleanup `8f4e20c`, merge `680ac9c`. Исходная ветка сохранена; push/deploy не выполнялись.
- Post-merge: build, unit8/8, negativeSEO8/8, collector55/55, full browser326/326, SEO+selftests513/513, built runtime123/123 — PASS;17/17 защищённых hashes unchanged.
- Independent cleanup/runtime/staging review PASS; полная эквивалентность498 substantive SEO assertions подтверждена отдельно. Raw artifacts не tracked; финальные evidence также перенесены в приватный архив.

## Не подтверждено
Фактическая индексация поисковиками, поисковый рост, реальные заявки/доставка форм, цели, field CWV/INP, реальные устройства и полный assistive-technology audit.
Минимальный Product без offers/review/aggregateRating не обеспечивает Google Product rich results; фиктивные цены/рейтинги не добавляются.
Локальные LCP/CLS — не CrUX и не результат мобильной сети.

## Следующий цикл
После выполненной публикации: owner-run privacy-safe SHANMON-only snapshot, проверка целей/consent и сопоставимых периодов с учётом reporting lag и изменения покрытия счётчика. Любой production/deploy требует отдельного решения владельца; push подчиняется узкой политике Orchestrator в `AGENTS.md`.
