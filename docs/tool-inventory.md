# oTask MCP Tool Inventory

> Auto-generated from v0.8.3 source code via `tool_inventory.build_inventory_from_server_path`.

## Summary

- Total tools: 160
- Domain buckets: 20

## Domain counts

- auth: 1
- clients: 4
- comments: 2
- crm: 18
- custom-fields: 5
- escape-hatch: 1
- finance: 9
- knowledge-base: 5
- members: 12
- metadata: 1
- projects: 32
- reporting: 4
- roles: 2
- search: 1
- storage: 6
- system: 2
- tags: 4
- tasks: 44
- users: 3
- workspace: 4

## Profile counts

- core: 30
- crm-only: 18
- full: 160
- ops: 103
- projects-only: 36
- tasks-only: 55

## Tools

- `otask_article_create` — domain: `knowledge-base`; profiles: `full`
- `otask_article_delete` — domain: `knowledge-base`; profiles: `full`
- `otask_article_get` — domain: `knowledge-base`; profiles: `full`
- `otask_article_update` — domain: `knowledge-base`; profiles: `full`
- `otask_articles_list` — domain: `knowledge-base`; profiles: `full`
- `otask_auth_status` — domain: `auth`; profiles: `full`
- `otask_board_create` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_board_delete` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_board_snapshot` — domain: `projects`; profiles: `core, full, ops, projects-only`
- `otask_board_tasks` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_board_update` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_client_create` — domain: `clients`; profiles: `full`
- `otask_client_update` — domain: `clients`; profiles: `full`
- `otask_clients_export` — domain: `clients`; profiles: `full`
- `otask_clients_list` — domain: `clients`; profiles: `full`
- `otask_comment_add` — domain: `comments`; profiles: `core, full, ops, tasks-only`
- `otask_comments_list` — domain: `comments`; profiles: `core, full, ops, tasks-only`
- `otask_crm_companies_list` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_company_create` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_contact_create` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_contact_update` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_contacts_list` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_deal_create` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_deal_get` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_deal_update` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_deals_compact_list` — domain: `crm`; profiles: `crm-only, full`; supports `auto_paginate`
- `otask_crm_deals_list` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_funnel_create` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_funnel_delete` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_funnel_status_create` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_funnel_status_delete` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_funnel_status_update` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_funnel_statuses_list` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_funnel_update` — domain: `crm`; profiles: `crm-only, full`
- `otask_crm_funnels_list` — domain: `crm`; profiles: `crm-only, full`
- `otask_custom_field_delete` — domain: `custom-fields`; profiles: `full, ops, tasks-only`
- `otask_custom_field_option_create` — domain: `custom-fields`; profiles: `full, ops, tasks-only`
- `otask_custom_field_option_delete` — domain: `custom-fields`; profiles: `full, ops, tasks-only`
- `otask_custom_field_update` — domain: `custom-fields`; profiles: `full, ops, tasks-only`
- `otask_custom_fields_create` — domain: `custom-fields`; profiles: `full, ops, tasks-only`
- `otask_endpoint_search` — domain: `metadata`; profiles: `full`
- `otask_global_search` — domain: `search`; profiles: `core, full`
- `otask_health` — domain: `system`; profiles: `full`
- `otask_help` — domain: `system`; profiles: `full`
- `otask_kanban_list` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_kanban_tags` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_kanban_tasks` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_member_accept` — domain: `members`; profiles: `full, ops`
- `otask_member_cancel_invite` — domain: `members`; profiles: `full, ops`
- `otask_member_change_role` — domain: `members`; profiles: `full, ops`
- `otask_member_destroy` — domain: `members`; profiles: `full, ops`
- `otask_member_get` — domain: `members`; profiles: `full, ops`
- `otask_member_info` — domain: `members`; profiles: `full, ops`
- `otask_member_invite` — domain: `members`; profiles: `full, ops`
- `otask_member_remove` — domain: `members`; profiles: `full, ops`
- `otask_member_resolve` — domain: `members`; profiles: `core, full, ops`
- `otask_member_update` — domain: `members`; profiles: `full, ops`
- `otask_members_export` — domain: `members`; profiles: `full, ops`
- `otask_members_list` — domain: `members`; profiles: `core, full, ops`
- `otask_payment_analytics` — domain: `finance`; profiles: `full`
- `otask_payment_categories_list` — domain: `finance`; profiles: `full`
- `otask_payment_category_create` — domain: `finance`; profiles: `full`
- `otask_payment_create` — domain: `finance`; profiles: `full`
- `otask_payment_update` — domain: `finance`; profiles: `full`
- `otask_payments_delete` — domain: `finance`; profiles: `full`
- `otask_payments_export` — domain: `finance`; profiles: `full`
- `otask_payments_list` — domain: `finance`; profiles: `full`; supports `auto_paginate`
- `otask_payments_summary` — domain: `finance`; profiles: `full`
- `otask_project_applications` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_board_tasks_list` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_boards_compact_list` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_boards_list` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_close` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_create` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_delete` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_get` — domain: `projects`; profiles: `core, full, ops, projects-only`
- `otask_project_media` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_media_create_folder` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_media_destroy` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_note_create` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_note_delete` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_note_update` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_notes` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_payment_create` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_payments` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_statistics` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_summary` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_tasks` — domain: `projects`; profiles: `core, full, ops, projects-only`
- `otask_project_update` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_update_description` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_update_pinned` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_project_update_tags` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_projects_export` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_projects_import_example` — domain: `projects`; profiles: `full, ops, projects-only`
- `otask_projects_list` — domain: `projects`; profiles: `core, full, ops, projects-only`
- `otask_raw_request` — domain: `escape-hatch`; profiles: `full`
- `otask_report_members` — domain: `reporting`; profiles: `full, ops, projects-only`
- `otask_report_projects` — domain: `reporting`; profiles: `full, ops, projects-only`
- `otask_report_subtasks` — domain: `reporting`; profiles: `full, ops, projects-only`
- `otask_report_tasks` — domain: `reporting`; profiles: `full, ops, projects-only`
- `otask_role_create` — domain: `roles`; profiles: `full`
- `otask_roles_list` — domain: `roles`; profiles: `full`
- `otask_storage_browse` — domain: `storage`; profiles: `full`
- `otask_storage_create_folder` — domain: `storage`; profiles: `full`
- `otask_storage_delete` — domain: `storage`; profiles: `full`
- `otask_storage_download` — domain: `storage`; profiles: `full`
- `otask_storage_rename` — domain: `storage`; profiles: `full`
- `otask_storage_upload` — domain: `storage`; profiles: `full`
- `otask_tag_change_position` — domain: `tags`; profiles: `full, ops, tasks-only`
- `otask_tag_create` — domain: `tags`; profiles: `core, full, ops, tasks-only`
- `otask_tag_delete` — domain: `tags`; profiles: `full, ops, tasks-only`
- `otask_tag_update` — domain: `tags`; profiles: `core, full, ops, tasks-only`
- `otask_task_archive` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_calendar` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_checklist_change_status` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_column_create` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_column_delete` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_column_update` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_columns` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_create` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_create_subtask` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_delete` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_disable_recurring` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_duplicate` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_file_upload` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_files_list` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_get` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_interval_add` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_intervals` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_list_get` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_list_get_children` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_list_get_more` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_media_download` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_month_calendar` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_move` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_move_calendar` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_patch` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_remove_reminder` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_search_within` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_set_parent` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_set_reminder` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_timer_start` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_timer_stop` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_tree` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_update` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_task_update_picture` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_task_update_recurring` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_tasks_compact_list` — domain: `tasks`; profiles: `core, full, ops, tasks-only`; supports `auto_paginate`
- `otask_tasks_digest` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_tasks_export` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_tasks_for_member` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_tasks_import_example` — domain: `tasks`; profiles: `full, ops, tasks-only`
- `otask_tasks_list` — domain: `tasks`; profiles: `core, full, ops, tasks-only`
- `otask_teams_list` — domain: `workspace`; profiles: `full`
- `otask_user_get` — domain: `users`; profiles: `full`
- `otask_user_update` — domain: `users`; profiles: `full`
- `otask_user_update_settings` — domain: `users`; profiles: `full`
- `otask_workspace_overview` — domain: `workspace`; profiles: `core, full`
- `otask_workspace_resolve` — domain: `workspace`; profiles: `core, full`
- `otask_workspace_statistics` — domain: `workspace`; profiles: `full`

## Domain Tags

Each tool description is prefixed with a domain tag: `[domain/read]` or `[domain/write]`.

- `tasks/read`, `tasks/write` — task operations
- `crm/read`, `crm/write` — CRM operations
- `finance/read`, `finance/write` — payments & analytics
- `projects/read`, `projects/write` — project management
- `members/read`, `members/write` — team management
- `comments/read`, `comments/write` — task comments
- `knowledge-base/read`, `knowledge-base/write` — articles
- `storage/read`, `storage/write` — file storage
- `auth`, `system`, `search`, `metadata`, `escape-hatch` — utility

## Agent Discovery Tools

- `otask_help(topic)` — one-shot workflow guide (12 topics + "all")
- `otask_workspace_resolve(query)` — resolve UUID slug by workspace name
- `otask_workspace_overview()` — workspace summary with reference_data
- `otask_member_resolve(query)` — resolve user by name/email/slug/id
- `otask_endpoint_search(query)` — search local endpoint catalog
