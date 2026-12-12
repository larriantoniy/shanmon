# Инструменты SHANMON

- Правила: `AGENTS.md`; технические permissions: `.opencode/opencode.json`. Глобальную конфигурацию не менять.
- Семь активных ролей: Orchestrator, Frontend, DevOps, Test Automation, Reality Checker, SEO, UX.
- `agents.agents-orchestrator.permissions` содержит только точный `git push origin main → ask` как исключение к общему запрету публикации. Это не разрешение новых релизов. Правило относится к фактически выбранному агенту: `/reload` не переключает Build в Orchestrator; нативное переключение текущей сессии проверено2026-12-12.
- DevOps реализует local tooling; Test Automation — тесты; Reality Checker независимо проверяет и не исправляет исходники.
- Shell/permissions/MCP не являются OS/network sandbox. Не обещать техническую изоляцию от любых файлов/сетей.
- Playwright: только свежие localhost contexts, внешние запросы блокировать **до navigation**, формы — synthetic mocks. Никаких production/admin/личных профилей.
- `npm run qa -- <unique-label>` — полный browser QA; `--only` — частичная диагностика, не acceptance.
- Source/build SEO, layout и targeted QA: [BROWSER_QA.md](BROWSER_QA.md).
- Collector: [tools/yandex/README.md](../tools/yandex/README.md); только offline fixtures для агентов. Live API/OAuth/Keychain запускает владелец, без передачи секретов.
- Raw outputs и browser artifacts пишутся в gitignored каталоги. Исторический архив не нужен для активных тестов.
- Перед изменениями конфигурации сохранять backup вне Git. Stage/commit только собственный проверенный scope; без push.

История прежних диагностик и backup manifests: [LOCAL_ARCHIVE.md](LOCAL_ARCHIVE.md).
