# Инструменты SHANMON

- Правила: `AGENTS.md`; технические permissions: `.opencode/opencode.json`. Глобальную конфигурацию не менять.
- Семь активных ролей: Orchestrator, Frontend, DevOps, Test Automation, Reality Checker, SEO, UX.
- Только `agents-orchestrator` имеет permission `git push origin main → ask`; никакие другие remotes/refs или роли не разрешены. Запрос требует подтверждения OpenCode. Push не разрешает production/deploy; публикация сайта согласуется отдельно. Фактический permission зависит от выбранного агента, а не только от `/reload`.
- DevOps реализует local tooling; Test Automation — тесты; Reality Checker независимо проверяет и не исправляет исходники.
- Shell/permissions/MCP не являются OS/network sandbox. Не обещать техническую изоляцию от любых файлов/сетей.
- Playwright: только свежие localhost contexts, внешние запросы блокировать **до navigation**, формы — synthetic mocks. Никаких production/admin/личных профилей.
- `npm run qa -- <unique-label>` — полный browser QA; `--only` — частичная диагностика, не acceptance.
- Source/build SEO, layout и targeted QA: [BROWSER_QA.md](BROWSER_QA.md).
- Collector: [tools/yandex/README.md](../tools/yandex/README.md); только offline fixtures для агентов. Live API/OAuth/Keychain запускает владелец, без передачи секретов.
- Raw outputs и browser artifacts пишутся в gitignored каталоги. Исторический архив не нужен для активных тестов.
- Перед изменениями конфигурации сохранять backup вне Git. Stage/commit только собственный проверенный scope. Push — только Orchestrator по точной подтверждаемой команде, см. `AGENTS.md`.

История прежних диагностик и backup manifests: [LOCAL_ARCHIVE.md](LOCAL_ARCHIVE.md).
