# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- `otask_tasks_compact_list`: новые optional параметры оптимизации `strict_performer` и `max_pages`.
- `otask_project_board_tasks_list`: optional compact/filter режим (`performer`, `strict_performer`, `include_raw`) без ломки default raw-контракта.

### Changed
- Улучшена нормализация compact-задач: fallback для `status`/`column` из альтернативных полей (`board_status`, `task_status`, `column_name`, и др.).
- Для `otask_task_create` добавлен in-memory cache auto-discovery `board_column_id` (меньше повторных запросов к `/boards`).
- Cookbook пополнен best-practice пайплайном для project/board-scoped выборки задач вместо workspace-wide dump.

### Quality
- Добавлены тесты для strict performer фильтрации, auto-pagination (`max_pages`), enriched status/column, и board-scoped compact filtering.
- Проверено: `pytest`, `ruff`, `mypy` — green.

## [0.6.2] - 2026-05-21

### Changed
- Завершена модульная декомпозиция server-монолита: `src/otask_mcp/server.py` теперь orchestration-layer, доменные инструменты разнесены по `src/otask_mcp/tools/*.py` (`tasks`, `crm`, `projects`, `clients`, `members`, `finance`, `storage`, `articles`, `accounts`, `misc`).
- Сохранена обратная совместимость и стабильный публичный tool-контракт: `Total tools = 149`.
- Актуализирована документация по архитектуре и статусу модульной декомпозиции (`README.md`, `docs/server-modularization-plan.md`).

### Quality
- Проверено quality gates после декомпозиции: `pytest`, `ruff`, `mypy` — green.
- Выполнен release dry-run (`python -m build`, `python -m twine check dist/*`) без публикации.

## [0.6.1] - 2026-05-21

### Added
- v0.6.1 hardening track started.
- Live contract smoke script: `scripts/live_contract_smoke.py` with expected feature-gated 404 classification.

### Changed
- Unified error taxonomy via `error_code` in normalized tool errors.

### Fixed
- Kanban 404 responses are now mapped to `feature_unavailable` for clearer operator feedback.

## [0.6.0] - 2026-05-21

### Added
- **44 new tools** — total now 149.
- Kanban/board/task extensions, member updates, project media/notes/payment ops, import/export helpers.
- New tools include: `otask_kanban_tags`, `otask_kanban_tasks`, `otask_task_column_create|update|delete`, `otask_member_update|accept|cancel_invite|info`, `otask_project_media*`, `otask_project_note_*`, `otask_tasks_export`, `otask_projects_export`, and others.

### Changed
- `otask_tag_create` now supports and validates `model_type` (required by oTask API).
- Added 429 retry/backoff in `OtaskClient` (`Retry-After` or default delay).

### Fixed
- Removed duplicate tool definitions introduced during bulk patch.
- Restored stable kanban list tool path (`otask_kanban_list`) and tests.
- Test suite updated for tag model_type requirement.
- Quality gates passing: pytest (417), ruff, mypy.

## [0.5.0] - 2026-05-20

### Added
- **34 new tools** — total now 105.
- Projects CRUD: `project_create`, `project_update`, `project_close`, `project_delete`, `project_statistics`, `project_tasks`, `project_summary`, `project_update_tags` (8).
- Boards CRUD: `board_create`, `board_update`, `board_delete`, `board_tasks` (4).
- CRM Funnels CRUD: `crm_funnel_create`, `crm_funnel_update`, `crm_funnel_delete` (3).
- CRM Funnel Statuses CRUD: `crm_funnel_status_create`, `crm_funnel_status_update`, `crm_funnel_status_delete` (3).
- Custom Fields: `custom_fields_create`, `custom_field_update`, `custom_field_delete` (3).
- Custom Field Options: `custom_field_option_create`, `custom_field_option_delete` (2).
- Tags CRUD: `tag_create`, `tag_update`, `tag_delete` (3).
- Task Meta: `task_duplicate`, `task_move`, `task_archive`, `task_set_parent`, `task_set_reminder`, `task_remove_reminder`, `task_month_calendar`, `task_columns_list` (8).
- 416 tests (was 296). ruff clean, mypy clean.
- Live smoke verified: project_create, crm_funnel_create, task_month_calendar.

## [0.4.0] - 2026-05-20

### Added
- **24 new tools** — Reports (4), Knowledge Base (4), Team/Members/Roles (8), Task Timers/Intervals/Files/Calendar/Tags (8).
- `report_tasks`, `report_projects`, `report_members`, `report_subtasks`.
- `articles_list`, `article_get`, `article_create`, `article_update`, `article_delete`.
- `members_list`, `member_get`, `member_invite`, `member_remove`, `member_change_role`, `roles_list`, `role_create`.
- `task_timer_start`, `task_timer_stop`, `task_intervals`, `task_interval_add`, `task_files_list`, `task_file_upload`, `task_calendar`, `task_tags_list`.
- 296 tests. ruff clean, mypy clean.

## [0.3.0] - 2026-05-19

### Added
- **23 new tools** — Finance (7), Storage (6), CRM write (6), Clients (3), Workspace statistics (1).
- `payment_create`, `payment_update`, `payments_delete`, `payments_list`, `payment_categories_list`, `payment_category_create`, `payment_analytics`.
- `storage_browse`, `storage_upload`, `storage_download`, `storage_create_folder`, `storage_rename`, `storage_delete`.
- `crm_contact_create`, `crm_contact_update`, `crm_company_create`, `crm_deal_create`, `crm_deal_get`, `crm_deal_update`.
- `client_create`, `client_update`, `clients_list`.
- `workspace_statistics`.

## [0.2.0] - 2026-05-19

### Added
- CRM tools: `crm_funnels_list`, `crm_funnel_statuses_list`, `crm_deals_list`, `crm_deals_compact_list`, `crm_contacts_list`, `crm_companies_list`.
- Compact task listing: `tasks_compact_list`.
- Project boards: `project_boards_list`, `project_boards_compact_list`, `project_board_tasks_list`.

## [0.1.0] - 2026-05-19

### Added
- Initial `otask-mcp` release with core MCP server and typed oTask wrappers.
- Guarded `otask_raw_request` endpoint disabled by default.
- Local endpoint-catalog search.
- Basic test suite and smoke script.
