# Текущее состояние SHANMON

Обновлено: 2026-12-12. Это оперативная память, не журнал всех прошлых итераций.

## Публикация 2026-12-12 — выполнена по отдельному разрешению
- Проверенный код отправлен в `origin/main` после merge; на `myvps`, `/home/deploy/shanmon`, выполнен чистый fast-forward pull до `5e90ace`.
- Docker build Vite5.4.21 и `nginx -t` прошли. Обновлён только `nginx` через `up -d --no-deps --no-build nginx`; Caddy и3x-ui сохранили прежние container IDs, время запуска и restart counts.
- Production HTTPS **11/11 PASS**: пять HTML, robots/sitemap, CSS/JS и hero image побайтно совпали с принятой локальной dist; неизвестный URL вернул404. Формы и analytics JS не запускались.
- Rollback image сохранён на VPS: `shanmon-site:rollback-20261212-5b55ae0b47d5`. Новый image: `sha256:4a875e18729b1106a4304a3d0c6dbcc33ff2cbf30b513b52ccf283156a698db3`.
- Известные ограничения сборки:6 npm vulnerabilities (1moderate/5high); QA-only `@axe-core/playwright` требует Node>=22.12, builder использует Node20. Сборка прошла; runtime — статический Nginx, Node/devDependencies туда не копируются. Исправление зависимостей отдельно.
- Причина прежнего permission blocker: активен был Build. По прямому указанию владельца текущая сессия нативно переключена на agents-orchestrator; только точный `git push origin main` получает `ask`, остальные запреты сохранены.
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
После выполненной публикации: owner-run privacy-safe SHANMON-only snapshot, проверка целей/consent и сопоставимых периодов с учётом reporting lag и изменения покрытия счётчика. Новые push/deploy требуют нового решения владельца.
