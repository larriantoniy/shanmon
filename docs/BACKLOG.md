# Активный backlog SHANMON

Исторические закрытые задачи сохранены во внешнем архиве. Эта таблица не расширяет разрешения.

| ID | Задача | Статус / критерии |
|---|---|---|
| WEB-006 | Итоговый визуальный rebuild пяти URL | DONE локально; прежняя независимая приёмка PASS |
| WEB-007 | Фотогалерея и тематические фото | DONE, опубликовано2026-12-13 по отдельному разрешению: main aa89ecf,6фото на главной+2в характеристиках, lazy/srcset/lightbox/keyboard. Предрелизный full332/332, SEO631/631, targeted108/108, unit8/8+14/14, build PASS; production31/31 (28exact-dist файлов). Только nginx, rollback сохранён; evidence в PROJECT_STATE.md |
| SEO-005 | Комплексные SEO/коммерческие улучшения | DONE локально; independent SEO510/browser326 PASS; рост не измерен |
| CLEAN-001 | Очистка, переносимые тесты, коммиты и merge | DONE; main merge680ac9c,17 hashes unchanged, independent review/parity PASS, post-merge QA PASS; см. CLEANUP_ACCEPTANCE.md |
| DATA-001 | Сопоставимые данные и квалифицированные лиды | IN_PROGRESS; baseline получен, цели/Wordstat/новая история требуют данных владельца |
| RELEASE-001 | Публикация | DONE2026-12-12 по отдельному разрешению: origin/main, VPS5e90ace, nginx-only rebuild/recreate, HTTPS11/11 exact-dist PASS; новый deploy отдельно |
| SEO-003 | Новые посадочные | PROPOSED; только самостоятельный intent и ценность, без дорвеев/каннибализации |
| SEO-004 | Сравнение SHANMON 388H / JCB 4CX | RELEASE IN PROGRESS по разрешению владельца 2026-12-16: включено в восьмимаршрутную сборку; предрелизный gate и production ещё ожидаются. После публикации — измерение 14/30/60/90 дней |
| AUTO-001 | Unattended запуск | BLOCKED прежней provider error; текущий model access не переаудитирован |
| AUTO-002 | Расписание | PROPOSED, не разрешено и не установлено; без нового scheduler |

Новые задачи получают ID, проверяемый scope и один статус. Выбирать только разрешённую работу.
