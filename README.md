# SHANMON

Локальный Vite/Vanilla JS проект сайта `shanmon74.ru`, пять существующих страниц.
Один актуальный UI/UX и завершённые локальные SEO-улучшения; публикация не выполнена.

```sh
npm ci
npm run dev -- --host 127.0.0.1
npm run build
npm run qa:unit
npm run qa -- local-review
```

Для browser QA нужен Chromium из Playwright; установка браузера — отдельное локальное действие, не часть `npm ci`.
Уникальные метки прогонов обязательны; screenshots/traces пишутся в gitignored `reports/`.

- [Состояние](docs/PROJECT_STATE.md)
- [Проверки](docs/BROWSER_QA.md)
- [Правила агентов](AGENTS.md)
- [Аналитика](tools/yandex/README.md)
- [Архив и данные вне Git](docs/LOCAL_ARCHIVE.md)
- [Cleanup / merge acceptance](docs/CLEANUP_ACCEPTANCE.md)

Raw analytics, секреты, архивы и сгенерированные отчёты не являются содержимым репозитория.
Push/deploy и реальные отправки заявок не разрешены текущей локальной задачей.
