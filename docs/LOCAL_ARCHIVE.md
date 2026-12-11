# Локальный архив и данные

Архив владельца: `/private/var/www/shanmon-local-archive-20261211`, **вне Git и рабочей копии**. Это локальный путь, не переносимая зависимость тестов.
Корень создан с mode700; исходные raw-файлы — mode600. Это file permissions, не OS sandbox.

## Структура
- `pre-cleanup/` — копия исходников, конфигурации и документации перед очисткой.
- `history/reports/` — исторические отчёты, screenshots, traces, snapshots, SEO evidence.
- `history/cleanup-final-reports/` — свежая независимая cleanup-проверка и post-merge QA;278 файлов, hashes в `manifests/cleanup-final-reports.json`.
- `history/prototypes/` — прежние A/B/C, не активный дизайн.
- `history/docs/seo/`, `history/docs/research/` — прежние baseline/research материалы.
- `history/.opencode/` — старые backup-конфигурации.
- `history/.opencode/inactive-agents/` —276 неиспользуемых библиотечных prompts; все семь настроенных ролей и проектный config сохранены без изменения.
- `raw/multi-site/20261210T120451.612378Z-combined.json` — оригинальный owner export, сохранён **без изменения байтов**.
- `raw/yandex-output/` — остальные старые outputs.
- `data/shanmon74.ru/20261210-minimized.json` — отдельный SHANMON-only baseline; исключены посторонние site sections и account/host/counter/visitor/credential-shaped поля.
- `manifests/` — SHA-256, происхождение, перемещения и проверка целостности.

SHA-256 оригинального combined export:
`87e9be835989c27bac2049c511b5348f989e4c60fa6c14c88eaac8a791637f87`.
Оригинал никогда не заменяется очищенной производной.

## Использование
В активном workflow анализировать только проверенную SHANMON-only производную, не raw multi-site export.
Даже агрегированные queries/paths требуют privacy review владельца перед передачей/публикацией.
Не коммитить данные, screenshots, traces, raw exports, credentials или backup-конфигурации.
Новый локальный QA создаёт свежие gitignored `reports/`; архив для него не требуется.
Для исторического сравнения инструменту явно передаётся нужный baseline из архива; не восстанавливать его поверх текущих исходников.

Архив не является публичным deliverable или резервной копией вне данного компьютера. Независимое внешнее резервирование — ответственность владельца.
