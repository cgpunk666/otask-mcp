# oTask MCP Tool Inventory

> Auto-generated. Run `python scripts/generate_tool_inventory.py` to refresh.

## Summary

- Total tools (full profile): 224
- Total tools (consolidated profile, exposed): 164
- Domain buckets: 22
- Consolidated action-tools: 9 (replacing 52 individual CRUD tools)

## Profile counts

- consolidated: 224 *(CI budget: ≤170 tools)*
- core: 31 *(CI budget: ≤33 tools)*
- crm-only: 45
- full: 224
- meta: 5
- ops: 114
- projects-only: 38
- tasks-only: 64

## Domain counts

- auth: 1
- clients: 7
- comments: 2
- crm: 45
- custom-fields: 7
- discovery: 4
- escape-hatch: 1
- finance: 14
- knowledge-base: 6
- members: 12
- metadata: 1
- projects: 34
- reporting: 4
- roles: 4
- search: 1
- storage: 6
- system: 2
- tags: 4
- tasks: 51
- uncategorized: 10
- users: 3
- workspace: 5

## Consolidated Tools (9)

These tools use an `action` parameter for dispatch. Available in both `full` and `consolidated` profiles.

- `otask_article` — actions: list, get, create, update, delete (5)
  - Replaces: otask_articles_list, otask_article_get, otask_article_create, otask_article_update, otask_article_delete
- `otask_storage` — actions: browse, create_folder, upload, download, rename, delete (6)
  - Replaces: 6 individual storage tools
- `otask_tag` — actions: create, update, delete, change_position (4)
  - Replaces: 4 individual tag tools
- `otask_payment` — actions: list, create, update, delete, analytics, export, summary, categories_list, category_create (9)
  - Replaces: 9 individual finance tools
- `otask_member` — actions: list, get, info, resolve, invite, cancel_invite, accept, change_role, update, remove, destroy, export (12)
  - Replaces: 12 individual member tools
- `otask_crm_company` — actions: list, create (2)
  - Replaces: otask_crm_companies_list, otask_crm_company_create
- `otask_crm_contact` — actions: list, create, update (3)
  - Replaces: otask_crm_contacts_list, otask_crm_contact_create, otask_crm_contact_update
- `otask_crm_deal` — actions: list, list_compact, get, create, update (5)
  - Replaces: 5 individual deal tools
- `otask_crm_funnel` — actions: list, create, update, delete, status_list, status_create, status_update, status_delete (8)
  - Replaces: 8 individual funnel tools

## Individual Tools

- `otask_article` — domain: `uncategorized`; profiles: `consolidated, full`
- `otask_article_create` — domain: `knowledge-base`; profiles: `consolidated, full`
- `otask_article_delete` — domain: `knowledge-base`; profiles: `consolidated, full`
- `otask_article_duplicate` — domain: `knowledge-base`; profiles: `consolidated, full`
- `otask_article_get` — domain: `knowledge-base`; profiles: `consolidated, full`
- `otask_article_update` — domain: `knowledge-base`; profiles: `consolidated, full`
- `otask_articles_list` — domain: `knowledge-base`; profiles: `consolidated, full`
- `otask_auth_status` — domain: `auth`; profiles: `consolidated, full`
- `otask_board_create` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_board_delete` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_board_snapshot` — domain: `projects`; profiles: `consolidated, core, full, ops, projects-only`
- `otask_board_tasks` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_board_update` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_call` — domain: `discovery`; profiles: `consolidated, full, meta`
- `otask_call_batch` — domain: `uncategorized`; profiles: `consolidated, full, meta`
- `otask_changes_since` — domain: `uncategorized`; profiles: `consolidated, full`
- `otask_client_create` — domain: `clients`; profiles: `consolidated, full`
- `otask_client_update` — domain: `clients`; profiles: `consolidated, full`
- `otask_clients_delete` — domain: `clients`; profiles: `consolidated, full`
- `otask_clients_export` — domain: `clients`; profiles: `consolidated, full`
- `otask_clients_import` — domain: `clients`; profiles: `consolidated, full`
- `otask_clients_import_example` — domain: `clients`; profiles: `consolidated, full`
- `otask_clients_list` — domain: `clients`; profiles: `consolidated, full`
- `otask_comment_add` — domain: `comments`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_comments_list` — domain: `comments`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_crm_companies_list` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company_create` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company_custom_field_create` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company_custom_field_delete` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company_custom_field_update` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company_custom_fields_list` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company_delete` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company_duplicate` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company_get` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_company_update` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_contact` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_contact_create` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_contact_delete` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_contact_duplicate` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_contact_get` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_contact_update` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_contacts_list` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deal` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deal_complete` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deal_create` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deal_delete` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deal_duplicate` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deal_get` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deal_update` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deals_bulk_delete` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deals_compact_list` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_deals_list` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel_create` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel_delete` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel_duplicate` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel_get` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel_status_create` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel_status_delete` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel_status_update` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel_statuses_list` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnel_update` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_funnels_list` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_task_delete` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_task_duplicate` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_task_get` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_task_update` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_tasks_columns` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_crm_tasks_list` — domain: `crm`; profiles: `consolidated, crm-only, full`
- `otask_custom_field_change_position` — domain: `custom-fields`; profiles: `consolidated, full, ops, tasks-only`
- `otask_custom_field_delete` — domain: `custom-fields`; profiles: `consolidated, full, ops, tasks-only`
- `otask_custom_field_option_create` — domain: `custom-fields`; profiles: `consolidated, full, ops, tasks-only`
- `otask_custom_field_option_delete` — domain: `custom-fields`; profiles: `consolidated, full, ops, tasks-only`
- `otask_custom_field_update` — domain: `custom-fields`; profiles: `consolidated, full, ops, tasks-only`
- `otask_custom_fields_create` — domain: `custom-fields`; profiles: `consolidated, full, ops, tasks-only`
- `otask_custom_fields_list` — domain: `custom-fields`; profiles: `consolidated, full, ops, tasks-only`
- `otask_endpoint_search` — domain: `metadata`; profiles: `consolidated, full`
- `otask_global_search` — domain: `search`; profiles: `consolidated, core, full`
- `otask_health` — domain: `system`; profiles: `consolidated, full`
- `otask_help` — domain: `system`; profiles: `consolidated, full, meta`
- `otask_kanban_list` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_kanban_tags` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_kanban_tasks` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_member` — domain: `uncategorized`; profiles: `consolidated, full`
- `otask_member_accept` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_member_cancel_invite` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_member_change_role` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_member_destroy` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_member_get` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_member_info` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_member_invite` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_member_remove` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_member_resolve` — domain: `members`; profiles: `consolidated, core, full, ops`
- `otask_member_update` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_members_export` — domain: `members`; profiles: `consolidated, full, ops`
- `otask_members_list` — domain: `members`; profiles: `consolidated, core, full, ops`
- `otask_payment` — domain: `uncategorized`; profiles: `consolidated, full`
- `otask_payment_analytics` — domain: `finance`; profiles: `consolidated, full`
- `otask_payment_categories_list` — domain: `finance`; profiles: `consolidated, full`
- `otask_payment_category_create` — domain: `finance`; profiles: `consolidated, full`
- `otask_payment_category_delete` — domain: `finance`; profiles: `consolidated, full`
- `otask_payment_category_get` — domain: `finance`; profiles: `consolidated, full`
- `otask_payment_category_update` — domain: `finance`; profiles: `consolidated, full`
- `otask_payment_create` — domain: `finance`; profiles: `consolidated, full`
- `otask_payment_update` — domain: `finance`; profiles: `consolidated, full`
- `otask_payments_delete` — domain: `finance`; profiles: `consolidated, full`
- `otask_payments_export` — domain: `finance`; profiles: `consolidated, full`
- `otask_payments_import` — domain: `finance`; profiles: `consolidated, full`
- `otask_payments_import_example` — domain: `finance`; profiles: `consolidated, full`
- `otask_payments_list` — domain: `finance`; profiles: `consolidated, full`
- `otask_payments_summary` — domain: `finance`; profiles: `consolidated, full`
- `otask_project_applications` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_board_columns_list` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_board_tasks_list` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_boards_compact_list` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_boards_list` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_close` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_create` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_delete` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_get` — domain: `projects`; profiles: `consolidated, core, full, ops, projects-only`
- `otask_project_health` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_media` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_media_create_folder` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_media_destroy` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_note_create` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_note_delete` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_note_update` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_notes` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_payment_create` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_payments` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_statistics` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_summary` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_tasks` — domain: `projects`; profiles: `consolidated, core, full, ops, projects-only`
- `otask_project_update` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_update_description` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_update_pinned` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_project_update_tags` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_projects_export` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_projects_import_example` — domain: `projects`; profiles: `consolidated, full, ops, projects-only`
- `otask_projects_list` — domain: `projects`; profiles: `consolidated, core, full, ops, projects-only`
- `otask_raw_request` — domain: `escape-hatch`; profiles: `consolidated, full`
- `otask_report_members` — domain: `reporting`; profiles: `consolidated, full, ops, projects-only`
- `otask_report_projects` — domain: `reporting`; profiles: `consolidated, full, ops, projects-only`
- `otask_report_subtasks` — domain: `reporting`; profiles: `consolidated, full, ops, projects-only`
- `otask_report_tasks` — domain: `reporting`; profiles: `consolidated, full, ops, projects-only`
- `otask_review_queue` — domain: `uncategorized`; profiles: `consolidated, full`
- `otask_role_create` — domain: `roles`; profiles: `consolidated, full`
- `otask_role_delete` — domain: `roles`; profiles: `consolidated, full`
- `otask_role_update` — domain: `roles`; profiles: `consolidated, full`
- `otask_roles_list` — domain: `roles`; profiles: `consolidated, full`
- `otask_schema_summary` — domain: `discovery`; profiles: `consolidated, full`
- `otask_storage` — domain: `uncategorized`; profiles: `consolidated, full`
- `otask_storage_browse` — domain: `storage`; profiles: `consolidated, full`
- `otask_storage_create_folder` — domain: `storage`; profiles: `consolidated, full`
- `otask_storage_delete` — domain: `storage`; profiles: `consolidated, full`
- `otask_storage_download` — domain: `storage`; profiles: `consolidated, full`
- `otask_storage_rename` — domain: `storage`; profiles: `consolidated, full`
- `otask_storage_upload` — domain: `storage`; profiles: `consolidated, full`
- `otask_tag` — domain: `uncategorized`; profiles: `consolidated, full`
- `otask_tag_change_position` — domain: `tags`; profiles: `consolidated, full, ops, tasks-only`
- `otask_tag_create` — domain: `tags`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_tag_delete` — domain: `tags`; profiles: `consolidated, full, ops, tasks-only`
- `otask_tag_update` — domain: `tags`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_tags_list` — domain: `uncategorized`; profiles: `consolidated, full`
- `otask_task_archive` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_calendar` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_checklist_change_status` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_column_create` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_column_delete` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_column_update` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_columns` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_comment_delete` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_comment_update` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_complete` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_create` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_create_subtask` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_delete` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_disable_recurring` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_duplicate` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_file_upload` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_files_list` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_get` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_interval_add` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_intervals` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_list_get` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_list_get_children` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_list_get_more` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_media_download` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_month_calendar` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_move` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_move_calendar` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_patch` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_remove_reminder` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_resolve` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_search_within` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_set_parent` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_set_reminder` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_tag_add` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_tag_remove` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_tags_list` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_timer_start` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_timer_stop` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_tree` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_update` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_task_update_picture` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_task_update_recurring` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_tasks_compact_list` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_tasks_digest` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_tasks_export` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_tasks_for_member` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_tasks_import_example` — domain: `tasks`; profiles: `consolidated, full, ops, tasks-only`
- `otask_tasks_list` — domain: `tasks`; profiles: `consolidated, core, full, ops, tasks-only`
- `otask_teams_list` — domain: `workspace`; profiles: `consolidated, full`
- `otask_tool_schema` — domain: `discovery`; profiles: `consolidated, full, meta`
- `otask_tool_search` — domain: `discovery`; profiles: `consolidated, full, meta`
- `otask_user_get` — domain: `users`; profiles: `consolidated, full`
- `otask_user_update` — domain: `users`; profiles: `consolidated, full`
- `otask_user_update_settings` — domain: `users`; profiles: `consolidated, full`
- `otask_workload` — domain: `uncategorized`; profiles: `consolidated, full`
- `otask_workspace_cleanup` — domain: `workspace`; profiles: `consolidated, full`
- `otask_workspace_overview` — domain: `workspace`; profiles: `consolidated, core, full`
- `otask_workspace_resolve` — domain: `workspace`; profiles: `consolidated, core, full`
- `otask_workspace_statistics` — domain: `workspace`; profiles: `consolidated, full`

## CI Token Budget

Token budgets are enforced by `tests/test_budget.py`. The test fails if any profile exceeds its thresholds.

- **core+short**: 31 tools
  - Core profile with OTASK_SHORT_DESCRIPTIONS=1. CI max 33 tools (v1.6.0).
- **consolidated+short**: 164 tools
  - Consolidated profile (minus replaced CRUD). CI max 170 tools (v1.6.0).

## Context Optimization Options

| Option | Effect | Savings |
|--------|--------|---------|
| `OTASK_TOOL_PROFILE=consolidated` | 9 action-tools replace 52 CRUD tools | ~32% |
| `OTASK_SHORT_DESCRIPTIONS=1` | Truncate descriptions to first sentence | ~20% |
| `OTASK_TOOL_DOMAINS=tasks,crm` | Load only specific domains | ~40% |
| All combined | Maximum optimization | up to ~60% |
