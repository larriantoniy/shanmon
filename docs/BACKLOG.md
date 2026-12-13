# Активный backlog SHANMON

Исторические закрытые задачи сохранены во внешнем архиве. Эта таблица не расширяет разрешения.

| ID | Задача | Статус / критерии |
|---|---|---|
| WEB-006 | Итоговый визуальный rebuild пяти URL | DONE локально; прежняя независимая приёмка PASS |
| WEB-007 | Фотогалерея и тематические фото | DONE локально;6фото на главной+2в характеристиках, responsive/lazy/lightbox/keyboard; hero/forms/analytics сохранены. Build PASS, targeted108/108, SEO631/631, unit8/8+14/14; evidence в PROJECT_STATE.md. Без commit/push/deploy, полная регрессия перед публикацией |
| SEO-005 | Комплексные SEO/коммерческие улучшения | DONE локально; independent SEO510/browser326 PASS; рост не измерен |
| CLEAN-001 | Очистка, переносимые тесты, коммиты и merge | DONE; main merge680ac9c,17 hashes unchanged, independent review/parity PASS, post-merge QA PASS; см. CLEANUP_ACCEPTANCE.md |
| DATA-001 | Сопоставимые данные и квалифицированные лиды | IN_PROGRESS; baseline получен, цели/Wordstat/новая история требуют данных владельца |
| RELEASE-001 | Публикация | DONE2026-12-12 по отдельному разрешению: origin/main, VPS5e90ace, nginx-only rebuild/recreate, HTTPS11/11 exact-dist PASS; новый deploy отдельно |
| SEO-003 | Новые посадочные | PROPOSED; только самостоятельный intent и ценность, без дорвеев/каннибализации |
| AUTO-001 | Unattended запуск | BLOCKED прежней provider error; текущий model access не переаудитирован |
| AUTO-002 | Расписание | PROPOSED, не разрешено и не установлено; без нового scheduler |

Новые задачи получают ID, проверяемый scope и один статус. Выбирать только разрешённую работу.
