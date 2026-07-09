# oTask API → MCP Gap Analysis
## Generated: 2026-06-10
> **Updated 2026-07-09: critical mismatches fixed** — method/path mismatches in
> `endpoint_routes.py` and tool functions resolved per `ENDPOINT_ROUTES_AUDIT.md`.
> See the audit for full details on what was changed.

## Methodology
- Source: otask_endpoints.json (1482 lines, extracted from https://api.otask.ru/docs)
- MCP tool mapping: TOOL_ENDPOINT_MAP in endpoint_routes.py (184 entries)
- MCP tool implementations: 22 Python files in src/otask_mcp/tools/
- Comparison: method + normalized path cross-reference

## Coverage Summary by Section

| Section | Endpoints | Covered | % Covered | Missing |
|---------|-----------|---------|-----------|---------|
| Проекты (Projects) | 49 | 27 | 55% | 22 |
| Задачи (Tasks) | 61 | ~32 | ~52% | ~29 |
| CRM | 31 | 15 | 48% | 16 |
| Финансы (Finance) | 20 | 14 | 70% | 6 |
| Клиенты (Clients) | 10 | 6 | 60% | 4 |
| Хранилище (Storage) | 8 | 6 | 75% | 2 |
| Команда (Team) | 22 | 11 | 50% | 11 |
| Пользователь (User) | 12 | 1 | 8% | 11 |
| База знаний (Articles) | 6 | 5 | 83% | 1 |
| Отчеты (Reports) | 4 | 4 | 100% | 0 |

---

## 1. ENDPOINTS IN API DOCS BUT NOT IN MCP TOOLS

### Projects (22 missing)

| Method | Path | Title |
|--------|------|-------|
| GET | /api/v1/ws/{ws_slug}/projects/all | Get all projects #1 |
| GET | /api/v1/ws/{ws_slug}/projects/list | Get all projects #2 |
| GET | /api/v1/ws/{ws_slug}/projects/grouped-by-manager | Get projects grouped by manager |
| POST | /api/v1/ws/{ws_slug}/projects/grouped-by-manager/load-more | Load more grouped projects |
| POST | /api/v1/ws/{ws_slug}/projects/import | Import projects |
| PUT | /api/v1/ws/{ws_slug}/projects/{project_slug}/change-position | Change project position |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/move-kanban | Move project in kanban |
| GET | /api/v1/ws/{ws_slug}/projects/{project_slug}/files | Get project summary files |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/boards/change-position | Change board positions |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/upload | Upload file to folder |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/editname | Rename file/folder |
| GET | /api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media} | Get project file folder |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/media/mediaDownloadGenerate | Download project files |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/notes/update-list | Reorder notes |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update-pinned | Pin/unpin note |
| GET | /api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/pdf/download | Export note to PDF |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/applications | Create application |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/applications/change-position | Reorder applications |
| PUT | /api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug} | Update application |
| DELETE | /api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug} | Delete application |
| POST | /api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}/update-pinned | Pin/unpin application |
| DELETE | /api/v1/ws/{ws_slug}/projects/{project_slug}/payments/destroy | Delete project payment |

### Tasks (29 missing)

| Method | Path | Title |
|--------|------|-------|
| GET | /api/v1/ws/{ws_slug}/kanbans | Get kanban list |
| GET | /api/v1/ws/{ws_slug}/kanbans/tags | Get kanban tags (catalog) |
| POST | /api/v1/ws/{ws_slug}/kanbans/tasks | Load more kanban tasks |
| GET | /api/v1/ws/{ws_slug}/tasks/calendar | Get weekly calendar |
| POST | /api/v1/ws/{ws_slug}/tasks/calendar/days | Load more calendar days |
| POST | /api/v1/ws/{ws_slug}/tasks/month-calendar/days | Load more month days |
| POST | /api/v1/ws/{ws_slug}/tasks/upload | Upload temp file |
| POST | /api/v1/ws/{ws_slug}/tasks/import | Import tasks |
| POST | /api/v1/ws/{ws_slug}/tasks/list/get | Get task list (paginated) |
| POST | /api/v1/ws/{ws_slug}/tasks/list/get-more | Load more list tasks |
| POST | /api/v1/ws/{ws_slug}/tasks/list/get-children | Get subtasks in list |
| POST | /api/v1/ws/{ws_slug}/tasks/columns | Create task status column |
| DELETE | /api/v1/ws/{ws_slug}/tasks/columns/{taskColumn_id} | Delete task column |
| PUT | /api/v1/ws/{ws_slug}/tasks/columns/{taskColumn_id} | Update task column |
| POST | /api/v1/ws/{ws_slug}/tasks/custom-fields | Create custom field |
| POST | /api/v1/ws/{ws_slug}/tasks/custom-fields/change-position | Reorder custom fields |
| PUT | /api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id} | Update custom field |
| DELETE | /api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id} | Delete custom field |
| POST | /api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}/options | Create custom field option |
| PATCH | /api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}/options/{option_id} | Update field option |
| DELETE | /api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}/options/{option_id} | Delete field option |
| PUT | /api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{customFieldId} | Update custom field value |
| POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{customFieldId} | Attach custom field |
| DELETE | /api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{customFieldId} | Detach custom field |
| GET | /api/v1/ws/{ws_slug}/tasks/{task_slug}/search | Search parent task |
| POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/update-recurring | Update recurrence |
| POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/disable-recurring | Disable recurrence |
| POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/check/change-status | Check can change status |
| POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/duplicate | Duplicate task |
| GET | /api/v1/ws/{ws_slug}/tasks/{task_slug}/media/{mediaSlug}/download | Download task file |
| POST | /api/v1/ws/{ws_slug}/tags/create | Create tag |
| PUT | /api/v1/ws/{ws_slug}/tags/{tag_id}/update | Update tag |
| DELETE | /api/v1/ws/{ws_slug}/tags/{tag_id}/destroy | Delete tag |
| POST | /api/v1/ws/{ws_slug}/tags/{tag_id}/change-position | Change tag position |
| PATCH | /api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/update | Update comment |
| DELETE | /api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/destroy | Delete comment |
| PUT | /api/v1/ws/{ws_slug}/tasks/{task_slug}/files/get | Get task files |
| PUT | /api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload | Upload task file |
| DELETE | /api/v1/ws/{ws_slug}/tasks/{task_slug}/files/{file_slug} | Delete task file |
| POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/get | Get time intervals |
| POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals | Add time interval |
| PATCH | /api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId}/update-comment | Update interval comment |
| PUT | /api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId} | Update interval |
| DELETE | /api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId} | Delete interval |

NOTE: Some of the "missing" entries above may have MCP tools with slightly different paths.
The otask_task_intervals, otask_task_interval_add, otask_task_timer_start/stop tools exist in
tasks_timers_files.py but may not be in the main TOOL_ENDPOINT_MAP.

### CRM (16 missing)

| Method | Path | Title |
|--------|------|-------|
| GET | /api/v1/ws/{ws_slug}/crm/contacts/all | Get all contacts |
| POST | /api/v1/ws/{ws_slug}/crm/contacts/duplicate | Duplicate contacts |
| DELETE | /api/v1/ws/{ws_slug}/crm/contacts | Delete contacts (bulk) |
| GET | /api/v1/ws/{ws_slug}/crm/companies/all | Get all companies |
| POST | /api/v1/ws/{ws_slug}/crm/companies/duplicate | Duplicate companies |
| DELETE | /api/v1/ws/{ws_slug}/crm/companies | Delete companies (bulk) |
| POST | /api/v1/ws/{ws_slug}/crm/funnels | Create funnel |
| GET | /api/v1/ws/{ws_slug}/crm/funnels/{funnel} | Get funnel |
| POST | /api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals | Get funnel deals (columns view) |
| POST | /api/v1/ws/{ws_slug}/crm/funnels/{funnel}/duplicate | Duplicate funnel |
| PATCH | /api/v1/ws/{ws_slug}/crm/funnels/{funnel} | Update funnel |
| DELETE | /api/v1/ws/{ws_slug}/crm/funnels/{funnel} | Delete funnel |
| POST | /api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses | Create funnel status |
| PATCH | /api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status} | Update funnel status |
| DELETE | /api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status} | Delete funnel status |
| POST | /api/v1/ws/{ws_slug}/crm/deals | Create deal |
| DELETE | /api/v1/ws/{ws_slug}/crm/deals | Delete deals (bulk) |
| POST | /api/v1/ws/{ws_slug}/crm/deals/{deal}/duplicate | Duplicate deal |
| PATCH | /api/v1/ws/{ws_slug}/crm/deals/{deal}/complete | Complete/uncomplete deal |
| POST | /api/v1/ws/{ws_slug}/crm/tasks | Get CRM tasks (columns) |
| POST | /api/v1/ws/{ws_slug}/crm/tasks/list | Get CRM tasks (list) |
| DELETE | /api/v1/ws/{ws_slug}/crm/tasks | Delete CRM tasks (bulk) |
| GET | /api/v1/ws/{ws_slug}/crm/tasks/{task} | Get CRM task |
| PATCH | /api/v1/ws/{ws_slug}/crm/tasks/{task} | Update CRM task |
| POST | /api/v1/ws/{ws_slug}/crm/tasks/{task}/duplicate | Duplicate CRM task |
| DELETE | /api/v1/ws/{ws_slug}/crm/tasks/{task} | Delete CRM task |

### Finance (6 missing)

| Method | Path | Title |
|--------|------|-------|
| GET | /api/v1/ws/{ws_slug}/payments/members | Get payment team members |
| POST | /api/v1/ws/{ws_slug}/payments/{payment_slug}/update | Update payment (in catalog as separate from MCP) |
| POST | /api/v1/ws/{ws_slug}/payments/example-import | Download import example |
| GET | /api/v1/ws/{ws_slug}/payments-envelopes | List payment envelopes |
| POST | /api/v1/ws/{ws_slug}/payments-envelopes/create | Create envelope |
| PATCH | /api/v1/ws/{ws_slug}/payments-envelopes/{envelope_slug} | Update envelope |
| DELETE | /api/v1/ws/{ws_slug}/payments-envelopes/{envelope_slug}/destroy | Delete envelope |

NOTE: Payments-envelopes endpoints exist in MCP's TOOL_ENDPOINT_MAP as otask_payments_envelopes_*

### Clients (4 missing)

| Method | Path | Title |
|--------|------|-------|
| GET | /api/v1/ws/{ws_slug}/clients/all | Get all clients |
| POST | /api/v1/ws/{ws_slug}/clients/export | Export clients |
| POST | /api/v1/ws/{ws_slug}/clients/example-import | Download import example (catalog has section="Задачи"!) |
| POST | /api/v1/ws/{ws_slug}/clients/{client_slug}/update | Update client (POST variant) |

### Storage (2 missing)

| Method | Path | Title |
|--------|------|-------|
| POST | /api/v1/ws/{ws_slug}/storages/media/download-generate | Download multiple files |
| POST | /api/v1/ws/{ws_slug}/storages/{media_slug}/upload | Upload file to folder |

ALSO: MCP path `/api/v1/ws/{ws_slug}/storages/upload-file` may differ from catalog's `/api/v1/ws/{ws_slug}/storages/media/upload`

### Team/Members (11 missing)

| Method | Path | Title |
|--------|------|-------|
| GET | /api/v1/teams/requests | Get team invitations |
| POST | /api/v1/teams/requests/{requestId}/accept | Accept invitation |
| POST | /api/v1/teams/requests/{requestId}/cancel | Decline invitation |
| POST | /api/v1/ws/create | Create workspace |
| POST | /api/v1/ws/change-position | Reorder workspaces |
| DELETE | /api/v1/ws/{ws_slug}/destroy | Delete workspace |
| POST | /api/v1/ws/{ws_slug}/update | Update workspace |
| GET | /api/v1/ws/{ws_slug}/panel/summary | Get panel summary |
| GET | /api/v1/ws/{ws_slug}/leave | Leave workspace |
| GET | /api/v1/ws/{ws_slug}/members/list | Get all active members |
| POST | /api/v1/ws/{ws_slug}/members/change-role | Change member role |
| POST | /api/v1/ws/{ws_slug}/members/export | Export members |
| PUT | /api/v1/ws/{ws_slug}/members/{id}/update | Update member info |
| DELETE | /api/v1/ws/{ws_slug}/members/{id}/destroy | Delete member |
| DELETE | /api/v1/ws/{ws_slug}/members/{id}/cancel | Cancel pending member |
| POST | /api/v1/ws/{ws_slug}/members/{id}/accept | Accept pending member |
| DELETE | /api/v1/ws/{ws_slug}/members/{id}/invite | Cancel invitation |
| GET | /api/v1/ws/{ws_slug}/members/{id}/info | Get member info |

### User/Account (11 missing)

| Method | Path | Title |
|--------|------|-------|
| GET | /api/v1/me | Get current user |
| DELETE | /api/v1/remove-account | Delete account |
| POST | /api/v1/analytics/1 | Onboarding step 1 |
| POST | /api/v1/analytics/2 | Onboarding step 2 |
| POST | /api/v1/auth/login | Login |
| POST | /api/v1/auth/register | Register |
| POST | /api/v1/auth/reset | Reset password |
| POST | /api/v1/auth/logout | Logout |
| GET | /api/v1/users | Get all users |
| POST | /api/v1/users/updatePassword | Change password |
| POST | /api/v1/users/pictureUpdate | Change avatar |
| POST | /api/v1/users/start-partner | Become partner |
| POST | /api/v1/users/subscribes/update | Update notifications |

NOTE: otask_account_get/otask_account_update exist in MCP but hit /api/v1/account not /api/v1/me

### Knowledge Base (1 missing)

| Method | Path | Title |
|--------|------|-------|
| GET | /api/v1/ws/{ws_slug}/articles/{article_slug}/children | Get child articles |

---

## 2. HTTP METHOD MISMATCHES

| Path | Catalog Method | MCP Method | MCP Tool |
|------|---------------|------------|----------|
| /api/v1/ws/{ws_slug}/projects/{project_slug} | PATCH AND POST both documented | MCP has PATCH (otask_project_patch) and POST (otask_project_update → /update-description) | OK - both valid |
| /api/v1/ws/{ws_slug}/tasks/{task_slug}/update | POST | otask_task_update=POST, otask_task_tags_update=POST | ✓ Correct |
| /api/v1/ws/{ws_slug}/tasks/{task_slug}/move | POST | otask_task_move=POST | ✓ Correct |
| /api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder | POST for set, DELETE for remove | Both correct | ✓ Correct |
| /api/v1/ws/{ws_slug}/tasks/{task_slug}/parent | POST ("Установить родителя") | otask_task_set_parent=POST | ✓ Correct |
| /api/v1/ws/{ws_slug}/kanbans/tasks | POST (load more) | GET (otask_kanban_tasks_list) | ⚠️ METHOD MISMATCH - catalog says POST, MCP uses GET |
| /api/v1/ws/{ws_slug}/kanbans/tags | GET | GET (otask_kanban_tags_list) | ✓ Correct |
| /api/v1/ws/{ws_slug}/storages/upload-file | POST (catalog path: /storages/media/upload) | MCP: POST /storages/upload-file | ⚠️ PATH MISMATCH |
| /api/v1/ws/{ws_slug}/storages/create-folder | POST (catalog path: /storages/media/create-folder) | MCP: POST /storages/create-folder | ⚠️ PATH MISMATCH |
| /api/v1/ws/{ws_slug}/storages/delete | DELETE (catalog path: /storages/media/destroy) | MCP: DELETE /storages/delete | ⚠️ PATH MISMATCH |
| /api/v1/ws/{ws_slug}/storages/move | POST (not in catalog) | MCP: POST /storages/move | ⚠️ Not in catalog |
| /api/v1/ws/{ws_slug}/crm/funnels | GET (catalog) | MCP: GET /crm/funnels (otask_crm_funnels_list) | ✓ Correct |
| /api/v1/ws/{ws_slug}/crm/funnels/statuses | POST (catalog) | MCP: POST /crm/funnels/statuses (otask_crm_funnel_statuses_list) | ✓ Correct |
| /api/v1/ws/{ws_slug}/crm/deals/{deal_slug}/destroy | DELETE (catalog: /crm/deals/{deal}) | MCP: DELETE /crm/deals/{deal_slug}/destroy | ⚠️ PATH MISMATCH - catalog uses /crm/deals/{deal} for delete, MCP uses /crm/deals/{deal_slug}/destroy |
| /api/v1/ws/{ws_slug}/crm/companies/{company_slug}/destroy | DELETE (catalog: /crm/companies) | MCP: DELETE /crm/companies/{company_slug}/destroy | ⚠️ PATH MISMATCH - catalog uses bulk DELETE /crm/companies |
| /api/v1/ws/{ws_slug}/crm/contacts/{contact_slug}/destroy | DELETE (catalog: /crm/contacts) | MCP: DELETE /crm/contacts/{contact_slug}/destroy | ⚠️ PATH MISMATCH - catalog uses bulk DELETE /crm/contacts |
| /api/v1/ws/{ws_slug}/members/{member_slug}/delete | DELETE (catalog: /ws/{ws_slug}/members/{id}/destroy) | MCP: DELETE /members/{member_slug}/delete | ⚠️ PATH MISMATCH |
| /api/v1/ws/{ws_slug}/members/{member_slug}/remove | DELETE (catalog: /ws/{ws_slug}/members/{id}/destroy) | MCP: DELETE /members/{member_slug}/remove | ⚠️ PATH MISMATCH |
| /api/v1/ws/{ws_slug}/articles/{article_slug}/delete | DELETE | MCP: DELETE /articles/{article_slug}/destroy | ⚠️ PATH MISMATCH - catalog uses /delete, MCP uses /destroy |
| /api/v1/ws/{ws_slug}/projects/{project_slug}/destroy | POST | MCP: POST /projects/{project_slug}/destroy | ✓ Correct |
| /api/v1/ws/{ws_slug}/projects/{project_slug}/payments/create | POST | MCP: POST (otask_project_payment_create) | ⚠️ PATH: catalog uses /projects/{slug}/payments/create but MCP's project_payments route may differ |

---

## 3. MCP TOOLS WITH NON-STANDARD PATHS (not matching any catalog endpoint)

| MCP Tool | Method | Endpoint | Issue |
|----------|--------|----------|-------|
| otask_task_columns | GET | /api/v1/ws/{ws_slug}/tasks/task-columns | Catalog has POST /tasks/columns (create), DELETE/PUT /tasks/columns/{id}. No GET endpoint. Still valid as virtual? |
| otask_custom_fields_list | GET | /api/v1/ws/{ws_slug}/custom-fields | No such catalog endpoint |
| otask_custom_field_create | POST | /api/v1/ws/{ws_slug}/custom-fields/create | No such catalog endpoint |
| otask_custom_field_values_list | GET | /api/v1/ws/{ws_slug}/custom-field-values | No such catalog endpoint |
| otask_task_custom_field_values_list | GET | /api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-field-values | No such catalog endpoint |
| otask_task_custom_fields_update | POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-field-values/update | No such catalog endpoint |
| otask_task_create_subtask | POST | /api/v1/ws/{ws_slug}/tasks/create-subtask | No such catalog endpoint |
| otask_task_archive | POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/archive | Catalog uses /tasks/{slug}/in-archive |
| otask_cache_invalidate | GET | /api/v1/ws/{ws_slug} | Collides with workspace_overview |
| otask_workspace_cleanup | GET | /api/v1/ws/{ws_slug} | Collides with workspace_overview |
| otask_project_folders_list | GET | /api/v1/ws/{ws_slug}/folders | No such catalog endpoint |
| otask_storage_move | POST | /api/v1/ws/{ws_slug}/storages/move | No such catalog endpoint |
| otask_storage_rename | POST | /api/v1/ws/{ws_slug}/storages/{media_slug}/rename | No such catalog endpoint (catalog uses /editname) |
| otask_task_set_parent | POST | /api/v1/ws/{ws_slug}/tasks/{task_slug}/set-parent | Catalog uses /tasks/{slug}/parent |
| otask_project_board_columns_list | GET | /api/v1/ws/{ws_slug}/projects/{project_slug}/boards | Alias for boards_list |
| otask_board_snapshot | GET | /api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug} | Alias for board_tasks |
| otask_payments_summary | GET | /api/v1/ws/{ws_slug}/payments | Same as payments_list |
| otask_auth_status | GET | /api/v1/auth/status | Catalog has /auth/login, /auth/register, /auth/logout, /auth/reset - no /auth/status |

---

## 4. POTENTIAL API QUIRKS (known from context + new findings)

| Issue | Details |
|-------|---------|
| POST /tasks/update → 405 | Known: should use PATCH. MCP has otask_task_update (POST) AND otask_task_patch (PATCH) |
| DELETE /tasks/{slug} → 405 | Known: should use POST. But catalog shows DELETE /tasks/{slug}/destroy for delete |
| Auth missing → 500 (should be 401) | Known bug |
| /tasks/{slug}/update vs /tasks/{slug} | Catalog has both POST /tasks/{slug}/update (update task) and PATCH /tasks/{slug} (also update). MCP mirrors this with otask_task_update (POST) vs otask_task_patch (PATCH) |
| CRM tasks endpoints | Catalog has 7 CRM-task endpoints (tasks grouped under CRM) that have NO MCP coverage |
| Funnel CRUD | Catalog has full funnel CRUD (create/get/update/delete) but MCP only has funnels_list and funnel_statuses_list |
| Funnel status CRUD | Catalog has create/update/delete for funnel statuses - MCP has none |
| Deal create/bulk-delete | Catalog: POST /crm/deals (create), DELETE /crm/deals (bulk delete). MCP: POST /crm/deals/create, DELETE /crm/deals/{deal_slug}/destroy |
| Workspace CRUD | Catalog: POST /ws/create (create), POST /ws/{ws_slug}/update (update), DELETE /ws/{ws_slug}/destroy (delete). MCP: only workspace_overview (GET) |
| Member management | Catalog has 8 member management endpoints (info, accept, cancel, change-role, export, update info, destroy, cancel invite) that MCP partially covers |
| Tags under "Задачи" section | Catalog has tag CRUD under Tasks section. MCP has otask_tag_create/update/delete in tasks_kanban.py but path mismatch (/tags/create vs /api/v1/ws/{ws_slug}/tags/create) |
| Comments | Catalog: POST /comments/get (get), POST /comments/store (add), PATCH /comments/{slug}/update, DELETE /comments/{slug}/destroy. MCP: otask_comments_list, otask_comment_add - but catalog paths use /comments/get and /comments/store not /comment and /comments |

---

## 5. KEY RECOMMENDATIONS

### HIGH PRIORITY (missing critical functionality)

1. **Funnel CRUD** - Create, Get, Update, Delete funnels + funnel status management (8 endpoints)
2. **CRM Deal CRUD** - Complete deal, duplicate deal, bulk delete (3 endpoints)
3. **CRM Tasks** - 7 CRM-task endpoints completely uncovered
4. **Tag CRUD paths** - verify correct paths (/tags/create, /tags/{id}/update, /tags/{id}/destroy, /tags/{id}/change-position)
5. **Comment management** - Update & delete comments

### MEDIUM PRIORITY

6. **Workspace CRUD** - Create, update, delete workspace
7. **Member management gap** - Accept/cancel pending, change role, cancel invite, member info
8. **Funnel deals column view** - POST /funnels/{funnel}/deals (different from /funnels/{funnel}/deals/list)
9. **Calendar endpoints** - Weekly calendar, calendar load-more, month-calendar load-more
10. **Task list endpoints** - Paginated list get, load-more, get-children
11. **Task columns CRUD** - Create, update, delete task status columns
12. **Custom fields CRUD** - Create, update, delete custom fields + options

### LOW PRIORITY

13. **Storage path alignment** - MCP uses /storages/{action} but catalog uses /storages/media/{action}
14. **Article delete path** - MCP uses /destroy, catalog uses /delete
15. **Payment envelopes** - Already have MCP tools listed in endpoint_routes.py
16. **Auth endpoints** - login, register, reset, logout, user info
17. **Project applications** - Create, reorder, update, delete, pin/unpin

---

## 6. EXISTING COVERAGE QUALITY NOTES

- Projects section: Good coverage of core CRUD + notes + media + boards, but missing applications
- Tasks section: Good coverage of core CRUD, comments, timers, reminders, files. Missing: task columns CRUD, custom field CRUD, tag CRUD paths, calendar load-more, list view endpoints
- CRM: Good contact/company/deal CRUD with consolidated tools, but missing funnel management and CRM tasks
- Finance: Solid coverage of payments CRUD, categories, analytics, import/export. Missing envelopes
- Clients: Basic coverage but missing export, import-example, and client update (POST variant)
- Storage: Good basic coverage but needs path alignment
- Team: Missing workspace management, invitation management, many member operations
- User: Minimal coverage (only account_get/update)
- Knowledge Base: Good - only missing children endpoint
- Reports: Full coverage
