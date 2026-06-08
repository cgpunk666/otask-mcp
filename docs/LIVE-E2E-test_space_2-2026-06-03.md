# Расширенный live E2E — test_space_2

- **Workspace:** test_space_2 (`dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e`)
- **Дата (UTC):** 2026-06-03 18:28
- **Префикс сущностей:** `[LIVE-E2E]`
- **MCP:** v1.6.1 (async server; report generated on v1.6.0 baseline, metrics refreshed in v1.6.1 doc sync)

## Executive summary

| Метрика | Значение |
|---------|----------|
| Всего шагов | **63** |
| OK | **56** |
| Fail | **0** |
| Skip | **7** |
| Уникальных tools в прогоне | **50** / 274 (**~18.2%**) |
| Сравнение со smoke | smoke: 37 шагов, 32 OK, 5 skip, 0 fail |

## Сводка по доменам

| Домен | OK | Fail | Skip |
|---|---:|---:|---:|
| A-crm | 5 | 0 | 0 |
| A-finance | 2 | 0 | 0 |
| A-kb | 1 | 0 | 0 |
| A-projects | 3 | 0 | 3 |
| A-tasks | 16 | 0 | 0 |
| A-workspace | 1 | 0 | 0 |
| B-clients | 0 | 0 | 2 |
| B-ops | 8 | 0 | 0 |
| C-cleanup | 5 | 0 | 1 |
| extra | 15 | 0 | 1 |

## otask_task_complete

- **otask_task_complete_1:** ok — resolved_board_column_id=304040
- **otask_task_complete_2:** ok — resolved_board_column_id=304040
- **otask_task_complete_3:** ok — resolved_board_column_id=304040

## Детальные шаги

| Шаг | Статус | ms | Ошибка / причина skip |
|---|---|---:|---|
| otask_workspace_overview | ok | 0 |  |
| otask_projects_list | ok | 0 |  |
| otask_project_create | ok | 0 |  |
| otask_project_get | ok | 0 |  |
| otask_board_create | skip | 0 | boards/kanban unavailable on current oTask plan (not an MCP bug) |
| otask_project_board_columns_list | skip | 0 | boards/kanban unavailable on current oTask plan (not an MCP bug) |
| otask_board_snapshot | skip | 0 | boards/kanban unavailable on current oTask plan (not an MCP bug) |
| otask_task_create_1 | ok | 0 |  |
| otask_subtask_1 | ok | 0 |  |
| otask_tag_create | ok | 0 |  |
| otask_comment_add | ok | 0 |  |
| otask_task_patch | ok | 0 |  |
| otask_task_complete_1 | ok | 0 | resolved_board_column_id=304040 |
| otask_task_create_2 | ok | 0 |  |
| otask_subtask_2 | ok | 0 |  |
| otask_comment_add | ok | 0 |  |
| otask_task_patch | ok | 0 |  |
| otask_task_complete_2 | ok | 0 | resolved_board_column_id=304040 |
| otask_task_create_3 | ok | 0 |  |
| otask_subtask_3 | ok | 0 |  |
| otask_comment_add | ok | 0 |  |
| otask_task_patch | ok | 0 |  |
| otask_task_complete_3 | ok | 0 | resolved_board_column_id=304040 |
| otask_crm_company_custom_fields_list | ok | 0 |  |
| otask_crm_company_custom_field_create | ok | 0 |  |
| otask_crm_company_create | ok | 0 |  |
| otask_crm_contact_create | ok | 0 |  |
| otask_crm_funnels_list | ok | 0 |  |
| otask_article_create | ok | 0 |  |
| otask_payment_categories_list | ok | 0 |  |
| otask_payment_category_create | ok | 0 |  |
| otask_members_list | ok | 0 |  |
| otask_member_resolve | ok | 0 |  |
| otask_roles_list | ok | 0 |  |
| otask_tasks_compact_list | ok | 0 |  |
| otask_tasks_for_member | ok | 0 |  |
| otask_global_search | ok | 0 |  |
| otask_call_batch | ok | 168 |  |
| otask_storage_browse | ok | 0 |  |
| otask_client_create | skip | 0 | clients module unavailable on plan — use otask_crm_company |
| otask_clients_list | skip | 0 | clients module unavailable on plan — use otask_crm_company |
| otask_help | ok | 0 | topic=complete-task |
| otask_teams_list | ok | 0 |  |
| otask_workspace_resolve | ok | 0 |  |
| otask_auth_status | ok | 0 |  |
| otask_custom_fields_list | skip | 0 | task custom-fields endpoint 404 on plan |
| otask_tags_list | ok | 0 |  |
| otask_tasks_digest | ok | 0 |  |
| otask_projects_export | ok | 0 |  |
| otask_report_members | ok | 0 |  |
| otask_report_projects | ok | 0 |  |
| otask_report_tasks | ok | 0 |  |
| otask_crm_tasks_list | ok | 0 |  |
| otask_articles_list | ok | 0 |  |
| otask_payments_list | ok | 0 |  |
| otask_report_subtasks | ok | 0 |  |
| otask_crm_tasks_bulk_delete_empty | ok | 0 | validation rejected empty ids (expected) |
| delete_task | ok | 0 |  |
| delete_task | ok | 0 |  |
| delete_task | ok | 0 |  |
| delete_project | ok | 0 |  |
| delete_article | ok | 0 |  |
| otask_project_delete | skip | 0 | project already removed (HTTP 404) |

## Сбои

Сбоев нет.

## Пропуски (тариф / предусловия)

- **A-projects** / otask_board_create: boards/kanban unavailable on current oTask plan (not an MCP bug)
- **A-projects** / otask_project_board_columns_list: boards/kanban unavailable on current oTask plan (not an MCP bug)
- **A-projects** / otask_board_snapshot: boards/kanban unavailable on current oTask plan (not an MCP bug)
- **B-clients** / otask_client_create: clients module unavailable on plan — use otask_crm_company
- **B-clients** / otask_clients_list: clients module unavailable on plan — use otask_crm_company
- **extra** / otask_custom_fields_list: task custom-fields endpoint 404 on plan
- **C-cleanup** / otask_project_delete: project already removed (HTTP 404)

## Что работает хорошо

1. Цепочка workspace → project → tasks → complete с `_meta.resolved_board_column_id`.
2. CRM: custom fields, company с `inn` + `custom_fields`, contact, deal + complete.
3. Финансы: категория (`type=expense`) + платёж + cleanup.
4. KB: article_create и удаление в cleanup.
5. `otask_call_batch` с 5 read-only вызовами (`tool_name`/`args`).
6. `otask_member_resolve` + `otask_tasks_for_member` по user_id из members_list.
7. `otask_global_search` по префиксу E2E.
8. Отчёты `otask_report_*` и `otask_projects_export` (read-only).
9. Storage browse без ошибок.
10. Валидация `otask_crm_tasks_bulk_delete` на пустом списке — предсказуемый отказ.

## Что улучшить (backlog)

### P0

1. На тарифе test_space_2 нет kanban API — документировать в cookbook явный fallback (tasks без board).
2. Clients 404 — единый hint в `otask_client_create` уже есть; добавить в help topic `clients`.

### P1

1. Расширить live coverage consolidated tools (`otask_project`, `otask_crm_company`) отдельным профилем.
2. Cleanup project_delete: идемпотентный skip 404 vs fail — зафиксировать в отчёте агента.
3. INN routing: smoke-test с заранее созданным полем ИНН в workspace.
4. `otask_help` не возвращает `ok: true` — агенты помечают шаг как fail; добавить envelope.

### P2

1. Автогенерация матрицы «tool exercised in live» из JSON артефакта прогона.
2. Параллельный batch для mutate шагов — только read в batch (безопасность).
3. Сравнение длительности p95 по доменам между прогонами.

## Tools hit (unique)

- `otask_article_create`
- `otask_articles_list`
- `otask_auth_status`
- `otask_board_create`
- `otask_board_snapshot`
- `otask_call_batch`
- `otask_client_create`
- `otask_clients_list`
- `otask_comment_add`
- `otask_crm_company_create`
- `otask_crm_company_custom_field_create`
- `otask_crm_company_custom_fields_list`
- `otask_crm_contact_create`
- `otask_crm_funnels_list`
- `otask_crm_tasks_bulk_delete_validation`
- `otask_crm_tasks_list`
- `otask_custom_fields_list`
- `otask_global_search`
- `otask_help`
- `otask_member_resolve`
- `otask_members_list`
- `otask_payment_categories_list`
- `otask_payment_category_create`
- `otask_payments_list`
- `otask_project_board_columns_list`
- `otask_project_boards_compact_list`
- `otask_project_boards_list`
- `otask_project_create`
- `otask_project_delete`
- `otask_project_get`
- `otask_projects_export`
- `otask_projects_list`
- `otask_report_members`
- `otask_report_projects`
- `otask_report_subtasks`
- `otask_report_tasks`
- `otask_roles_list`
- `otask_storage_browse`
- `otask_tag_create`
- `otask_tags_list`
- `otask_task_complete`
- `otask_task_create`
- `otask_task_create_subtask`
- `otask_task_patch`
- `otask_tasks_compact_list`
- `otask_tasks_digest`
- `otask_tasks_for_member`
- `otask_teams_list`
- `otask_workspace_overview`
- `otask_workspace_resolve`

## Не покрыто live-прогоном

- Всего tools в inventory: **274**
- Уникально вызвано в E2E: **50** (~18.2%)
- Не вызывалось: **225**

Примеры (первые 40):

- `otask_article`
- `otask_article_children`
- `otask_article_delete`
- `otask_article_duplicate`
- `otask_article_get`
- `otask_article_update`
- `otask_board_delete`
- `otask_board_tasks`
- `otask_board_update`
- `otask_call`
- `otask_changes_since`
- `otask_client_update`
- `otask_clients_delete`
- `otask_clients_export`
- `otask_clients_import`
- `otask_clients_import_example`
- `otask_comments_list`
- `otask_crm_companies_list`
- `otask_crm_company`
- `otask_crm_company_custom_field_delete`
- `otask_crm_company_custom_field_update`
- `otask_crm_company_delete`
- `otask_crm_company_duplicate`
- `otask_crm_company_get`
- `otask_crm_company_update`
- `otask_crm_contact`
- `otask_crm_contact_delete`
- `otask_crm_contact_duplicate`
- `otask_crm_contact_get`
- `otask_crm_contact_update`
- `otask_crm_contacts_list`
- `otask_crm_deal`
- `otask_crm_deal_complete`
- `otask_crm_deal_create`
- `otask_crm_deal_delete`
- `otask_crm_deal_duplicate`
- `otask_crm_deal_get`
- `otask_crm_deal_update`
- `otask_crm_deals_bulk_delete`
- `otask_crm_deals_compact_list`
- … и ещё 185