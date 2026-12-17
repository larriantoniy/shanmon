# План SHANMON

1. Сохранить подтверждённый итог UI/UX и SEO без нового редизайна.
2. DONE: cleanup — внешний архив с hashes, переносимые тесты, компактная активная память.
3. DONE: локальные коммиты и merge в `main`; post-merge проверки и независимый review прошли.
4. Git push: только `agents-orchestrator`, только `git push origin main` и только после подтверждения OpenCode; остальные роли push не выполняют. Push не разрешает production/deploy или публикацию сайта.
5. После публикации по отдельному разрешению: проверить цели/consent и собирать сопоставимые SHANMON-only данные.

Критерии cleanup: неизменность site hashes, отсутствие raw analytics/сгенерированных отчётов в Git, сохранённый архив, воспроизводимый QA без архивной директории, отсутствие регрессий.
Статусы — [BACKLOG.md](BACKLOG.md); результаты — [CLEANUP_ACCEPTANCE.md](CLEANUP_ACCEPTANCE.md).
