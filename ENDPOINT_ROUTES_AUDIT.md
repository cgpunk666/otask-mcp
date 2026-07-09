# Endpoint Routes Audit Report

**Generated:** 2026-07-09  
**Scope:** `src/otask_mcp/utils/endpoint_routes.py` (TOOL_ENDPOINT_MAP) vs `docs/coverage-matrix.md`  
**Cross-reference:** `GAP_ANALYSIS.md`

---

## Summary

| Category | Count |
|---|---|
| Total MCP tools in TOOL_ENDPOINT_MAP | **159** |
| Critical mismatches (will 404/405 at runtime) | **3** |
| Path mismatches | **9** |
| Method mismatches | **6** |
| Tools not found in catalog | **13** |
| Catalog endpoints mapped but still unaddressed per GAP_ANALYSIS | **N/A** (covered by other categories) |

---

## 1. CRITICAL MISMATCHES — will break at runtime

These will produce HTTP 404 or 405 errors if called against the real API.

| # | MCP Tool | MCP (method+path) | Catalog (method+path) | Issue |
|---|----------|-------------------|----------------------|-------|
| 1 | `otask_workspace_overview` | GET `/api/v1/ws/{ws_slug}` | POST `/api/v1/ws/{ws_slug}` | **METHOD MISMATCH** — catalog says POST, MCP sends GET → **405** |
| 2 | `otask_workspace_cleanup` | GET `/api/v1/ws/{ws_slug}` | POST `/api/v1/ws/{ws_slug}` | **METHOD MISMATCH** — same path, different method → **405**. Also collides with workspace_overview on the same path. |
| 3 | `otask_cache_invalidate` | GET `/api/v1/ws/{ws_slug}` | POST `/api/v1/ws/{ws_slug}` | **METHOD MISMATCH** — same path, different method → **405**. Triple collision on `/ws/{ws_slug}`. |

---

## 2. PATH MISMATCHES

MCP tool path differs from the catalog's documented path for the same concept.

| # | MCP Tool | MCP Path | Catalog Path | Detail |
|---|----------|----------|--------------|--------|
| 1 | `otask_global_search` | GET `/api/v1/ws/{ws_slug}/search` | GET `/api/v1/ws/{ws_slug}/global-search` | Missing `global-` prefix |
| 2 | `otask_crm_deal_create` | POST `/api/v1/ws/{ws_slug}/crm/deals/create` | POST `/api/v1/ws/{ws_slug}/crm/deals` | Catalog uses bare POST on `/crm/deals` for create, not `/crm/deals/create` |
| 3 | `otask_crm_company_delete` | DELETE `/api/v1/ws/{ws_slug}/crm/companies/{company_slug}/destroy` | DELETE `/api/v1/ws/{ws_slug}/crm/companies` | MCP does single-entity delete via `/destroy` suffix; catalog uses bulk delete on bare `/crm/companies` |
| 4 | `otask_crm_contact_delete` | DELETE `/api/v1/ws/{ws_slug}/crm/contacts/{contact_slug}/destroy` | DELETE `/api/v1/ws/{ws_slug}/crm/contacts` | Same as above: MCP has `/destroy` suffix for single delete; catalog has bare bulk delete |
| 5 | `otask_member_get` | GET `/api/v1/ws/{ws_slug}/members/{member_slug}` | GET `/api/v1/ws/{ws_slug}/members/{id}/info` | Missing `/info` suffix in path |
| 6 | `otask_member_delete` | DELETE `/api/v1/ws/{ws_slug}/members/{member_slug}/delete` | DELETE `/api/v1/ws/{ws_slug}/members/{id}/destroy` | MCP uses `/delete` suffix; catalog uses `/destroy` suffix |
| 7 | `otask_member_remove` | DELETE `/api/v1/ws/{ws_slug}/members/{member_slug}/remove` | DELETE `/api/v1/ws/{ws_slug}/members/{id}/destroy` | MCP uses `/remove` suffix; catalog uses `/destroy` suffix |
| 8 | `otask_article_create` | POST `/api/v1/ws/{ws_slug}/articles/create` | POST `/api/v1/ws/{ws_slug}/articles` | Catalog uses bare POST on `/articles` for create, not `/articles/create` |
| 9 | `otask_storage_download` | GET `/api/v1/ws/{ws_slug}/storages/{media_slug}/download` | GET `/api/v1/ws/{ws_slug}/storages/media/{mediaSlug}/download` | Missing `/media/` path segment |
| 10 | `otask_storage_rename` | POST `/api/v1/ws/{ws_slug}/storages/{media_slug}/rename` | POST `/api/v1/ws/{ws_slug}/storages/media/{mediaSlug}/editname` | MCP uses `/rename` prefix; catalog uses `/editname`. Also missing `/media/` segment. |

---

## 3. METHOD MISMATCHES

**Note:** Critical mismatches from Section 1 are also method mismatches (GET vs POST on `/ws/{ws_slug}`). This section lists additional ones.

| # | MCP Tool | MCP Method | Catalog Method | Path | Detail |
|---|----------|-----------|----------------|------|--------|
| 1 | `otask_task_comment_update` | **PUT** | **PATCH** | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/update` | MCP sends PUT, catalog documents PATCH |
| 2 | `otask_member_update` | **PATCH** | **PUT** | `/api/v1/ws/{ws_slug}/members/{member_slug}` | MCP sends PATCH on bare member slug; catalog uses PUT on `/members/{id}/update` (path also mismatched) |
| 3 | `otask_role_update` | **PATCH** | **PUT** | `/api/v1/ws/{ws_slug}/roles/{role_slug}` | MCP sends PATCH on bare role slug; catalog uses PUT on `/roles/{roleSlug}/update` (path also mismatched) |
| 4 | `otask_client_update` | **PATCH** | **POST** | `/api/v1/ws/{ws_slug}/clients/{client_slug}` | MCP sends PATCH on bare client slug; catalog uses POST on `/clients/{client_slug}/update` (path also mismatched) |

---

## 4. TOOLS IN TOOL_ENDPOINT_MAP BUT NOT IN CATALOG

These MCP tools have no matching catalog endpoint in `coverage-matrix.md`. They may still work against the real API (undocumented endpoints, virtual tools, or convenience aliases), but they are unverifiable against the official catalog.

| # | MCP Tool | Method | Path |
|---|----------|--------|------|
| 1 | `otask_auth_status` | GET | `/api/v1/auth/status` |
| 2 | `otask_task_create_subtask` | POST | `/api/v1/ws/{ws_slug}/tasks/create-subtask` |
| 3 | `otask_task_columns` | GET | `/api/v1/ws/{ws_slug}/tasks/task-columns` |
| 4 | `otask_custom_field_values_list` | GET | `/api/v1/ws/{ws_slug}/custom-field-values` |
| 5 | `otask_task_custom_field_values_list` | GET | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-field-values` |
| 6 | `otask_task_custom_fields_update` | POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-field-values/update` |
| 7 | `otask_custom_fields_list` | GET | `/api/v1/ws/{ws_slug}/custom-fields` |
| 8 | `otask_custom_field_create` | POST | `/api/v1/ws/{ws_slug}/custom-fields/create` |
| 9 | `otask_project_folders_list` | GET | `/api/v1/ws/{ws_slug}/folders` |
| 10 | `otask_storage_move` | POST | `/api/v1/ws/{ws_slug}/storages/move` |
| 11 | `otask_workspace_settings` | GET | `/api/v1/ws/{ws_slug}/settings` |
| 12 | `otask_health` | GET | `/api/v1/health` |
| 13 | `otask_role_get` | GET | `/api/v1/ws/{ws_slug}/roles/{role_slug}` |

### Sub-group: Tool aliases sharing a path (minor/acceptable)

These tools share the same method+path as another tool — they are aliases, not true missing tools:

| Alias | Shares path with | Path |
|-------|-----------------|------|
| `otask_tasks_compact_list` | `otask_tasks_list` | GET `/api/v1/ws/{ws_slug}/tasks` |
| `otask_tasks_digest` | `otask_tasks_list` | GET `/api/v1/ws/{ws_slug}/tasks` |
| `otask_tasks_for_member` | `otask_tasks_list` | GET `/api/v1/ws/{ws_slug}/tasks` |
| `otask_member_resolve` | `otask_members_list` | GET `/api/v1/ws/{ws_slug}/members` |
| `otask_project_boards_compact_list` | `otask_project_boards_list` | GET `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards` |
| `otask_project_board_columns_list` | `otask_project_boards_list` | GET `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards` |
| `otask_board_snapshot` | `otask_project_board_tasks_list` | GET `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` |
| `otask_board_tasks` | `otask_project_board_tasks_list` | GET `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` |
| `otask_project_summary` | `otask_project_get` | GET `/api/v1/ws/{ws_slug}/projects/{project_slug}/summary` |
| `otask_payments_summary` | `otask_payments_list` | GET `/api/v1/ws/{ws_slug}/payments` |
| `otask_project_update_description` | `otask_project_update` | POST `/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description` |
| `otask_storage_browse_folder` | `otask_storage_folder_body` | GET `/api/v1/ws/{ws_slug}/storages/{folder_slug}` |
| `otask_task_complete` | `otask_task_patch` | PATCH `/api/v1/ws/{ws_slug}/tasks/{task_slug}` |
| `otask_task_tags_update` | `otask_task_update` | POST `/api/v1/ws/{ws_slug}/tasks/{task_slug}/update` |
| `otask_crm_deals_compact_list` | `otask_crm_deals_list` | POST `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list` |

---

## 5. CATALOG ENDPOINTS NOT MAPPED (still gaps)

These endpoints exist in the coverage-matrix.md catalog but have no corresponding MCP tool. This is the "remainder" of what GAP_ANALYSIS already identified. Filtering out the intentionally unmapped ones:

### Projects (17 gaps)
| Method | Path | Title |
|--------|------|-------|
| GET | `/api/v1/ws/{ws_slug}/projects/grouped-by-manager` | Get projects grouped by manager |
| POST | `/api/v1/ws/{ws_slug}/projects/grouped-by-manager/load-more` | Load more grouped projects |
| POST | `/api/v1/ws/{ws_slug}/projects/import` | Import projects |
| PUT | `/api/v1/ws/{ws_slug}/projects/{project_slug}/change-position` | Change project position |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/move-kanban` | Move project in kanban |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/files` | Get project summary files |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/change-position` | Change board positions |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/upload` | Upload file to folder |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/editname` | Rename file/folder |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}` | Get project file folder |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/media/mediaDownloadGenerate` | Download project files |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/update-list` | Reorder notes |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update-pinned` | Pin/unpin note |
| GET | `/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/pdf/download` | Export note to PDF |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications` | Create application |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/change-position` | Reorder applications |
| PUT | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}` | Update application |
| DELETE | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}` | Delete application |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}/update-pinned` | Pin/unpin application |
| DELETE | `/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks/destroy` | Bulk delete project tasks |
| DELETE | `/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/destroy` | Delete project payment |
| POST | `/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/{payment_slug}/update` | Update project payment |

### Tasks (33 gaps)
| Method | Path | Title |
|--------|------|-------|
| POST | `/api/v1/ws/{ws_slug}/tasks/upload` | Upload temp file |
| POST | `/api/v1/ws/{ws_slug}/tasks/list/get` | Get task list (paginated) |
| POST | `/api/v1/ws/{ws_slug}/tasks/list/get-more` | Load more list tasks |
| POST | `/api/v1/ws/{ws_slug}/tasks/list/get-children` | Get subtasks in list |
| POST | `/api/v1/ws/{ws_slug}/tasks/columns` | Create task status column |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/columns/{taskColumn_id}` | Delete task column |
| PUT | `/api/v1/ws/{ws_slug}/tasks/columns/{taskColumn_id}` | Update task column |
| POST | `/api/v1/ws/{ws_slug}/tasks/custom-fields` | Create custom field |
| POST | `/api/v1/ws/{ws_slug}/tasks/custom-fields/change-position` | Reorder custom fields |
| PUT | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}` | Update custom field |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}` | Delete custom field |
| POST | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}/options` | Create custom field option |
| PATCH | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}/options/{option_id}` | Update field option |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/custom-fields/{tasksCustomField_id}/options/{option_id}` | Delete field option |
| PUT | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{customFieldId}` | Update custom field value |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{customFieldId}` | Attach custom field |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{customFieldId}` | Detach custom field |
| GET | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/search` | Search parent task |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-recurring` | Update recurrence |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/disable-recurring` | Disable recurrence |
| PUT | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/get` | Get task files |
| PUT | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload` | Upload task file |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/{file_slug}` | Delete task file |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/get` | Get time intervals |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals` | Add time interval |
| PATCH | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId}/update-comment` | Update interval comment |
| PUT | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId}` | Update interval |
| DELETE | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId}` | Delete interval |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/move-calendar` | Move task in calendar |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/duplicate` | Duplicate task |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/check/change-status` | Check can change status |
| GET | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/media/{mediaSlug}/download` | Download task file |
| POST | `/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-picture` | Update task cover image |
| GET | `/api/v1/ws/{ws_slug}/tasks/calendar` | Get weekly calendar |
| POST | `/api/v1/ws/{ws_slug}/tasks/calendar/days` | Load more calendar days |
| POST | `/api/v1/ws/{ws_slug}/tasks/month-calendar/days` | Load more month days |

### CRM (26 gaps)
| Method | Path | Title |
|--------|------|-------|
| GET | `/api/v1/ws/{ws_slug}/crm/contacts/all` | Get all contacts |
| POST | `/api/v1/ws/{ws_slug}/crm/contacts/duplicate` | Duplicate contacts |
| GET | `/api/v1/ws/{ws_slug}/crm/companies/all` | Get all companies |
| POST | `/api/v1/ws/{ws_slug}/crm/companies/duplicate` | Duplicate companies |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels` | Create funnel |
| GET | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}` | Get funnel |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals` | Get funnel deals (columns view) |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/duplicate` | Duplicate funnel |
| PATCH | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}` | Update funnel |
| DELETE | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}` | Delete funnel |
| POST | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses` | Create funnel status |
| PATCH | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}` | Update funnel status |
| DELETE | `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}` | Delete funnel status |
| DELETE | `/api/v1/ws/{ws_slug}/crm/deals` | Delete deals (bulk) |
| POST | `/api/v1/ws/{ws_slug}/crm/deals/{deal}/duplicate` | Duplicate deal |
| PATCH | `/api/v1/ws/{ws_slug}/crm/deals/{deal}/complete` | Complete/uncomplete deal |
| POST | `/api/v1/ws/{ws_slug}/crm/tasks` | Get CRM tasks (columns) |
| POST | `/api/v1/ws/{ws_slug}/crm/tasks/list` | Get CRM tasks (list) |
| DELETE | `/api/v1/ws/{ws_slug}/crm/tasks` | Delete CRM tasks (bulk) |
| GET | `/api/v1/ws/{ws_slug}/crm/tasks/{task}` | Get CRM task |
| PATCH | `/api/v1/ws/{ws_slug}/crm/tasks/{task}` | Update CRM task |
| POST | `/api/v1/ws/{ws_slug}/crm/tasks/{task}/duplicate` | Duplicate CRM task |
| DELETE | `/api/v1/ws/{ws_slug}/crm/tasks/{task}` | Delete CRM task |
| POST | `/api/v1/ws/{ws_slug}/crm/contacts` (bulk delete - MCP only has single delete) | Delete contacts (bulk) — MCP path mismatch |
| DELETE | `/api/v1/ws/{ws_slug}/crm/companies` (bulk delete - MCP only has single delete) | Delete companies (bulk) — MCP path mismatch |
| POST | `/api/v1/ws/{ws_slug}/crm/deals` (create deal - MCP path is /crm/deals/create) | Create deal — MCP path mismatch |

### Finance (3 gaps)
| Method | Path | Title |
|--------|------|-------|
| GET | `/api/v1/ws/{ws_slug}/payments/members` | Get payment team members |
| POST | `/api/v1/ws/{ws_slug}/payments/example-import` | Download import example |

### Clients (4 gaps)
| Method | Path | Title |
|--------|------|-------|
| GET | `/api/v1/ws/{ws_slug}/clients/all` | Get all clients |
| POST | `/api/v1/ws/{ws_slug}/clients/export` | Export clients |
| POST | `/api/v1/ws/{ws_slug}/clients/example-import` | Download import example |
| DELETE | `/api/v1/ws/{ws_slug}/clients/destroy` | Delete clients (bulk) |

### Storage (2 gaps)
| Method | Path | Title |
|--------|------|-------|
| POST | `/api/v1/ws/{ws_slug}/storages/media/download-generate` | Download multiple files |
| POST | `/api/v1/ws/{ws_slug}/storages/{media_slug}/upload` | Upload file to folder |
| POST | `/api/v1/ws/{ws_slug}/storages/media/{mediaSlug}/editname` | Rename file/folder (MCP uses /rename, different path) |

### Team/Members (16 gaps)
| Method | Path | Title |
|--------|------|-------|
| GET | `/api/v1/teams/requests` | Get team invitations |
| POST | `/api/v1/teams/requests/{requestId}/accept` | Accept invitation |
| POST | `/api/v1/teams/requests/{requestId}/cancel` | Decline invitation |
| POST | `/api/v1/ws/create` | Create workspace |
| POST | `/api/v1/ws/change-position` | Reorder workspaces |
| DELETE | `/api/v1/ws/{ws_slug}/destroy` | Delete workspace |
| POST | `/api/v1/ws/{ws_slug}/update` | Update workspace |
| GET | `/api/v1/ws/{ws_slug}/panel/summary` | Get panel summary |
| GET | `/api/v1/ws/{ws_slug}/leave` | Leave workspace |
| GET | `/api/v1/ws/{ws_slug}/members/list` | Get all active members |
| POST | `/api/v1/ws/{ws_slug}/members/change-role` | Change member role |
| POST | `/api/v1/ws/{ws_slug}/members/export` | Export members |
| DELETE | `/api/v1/ws/{ws_slug}/members/{id}/cancel` | Cancel pending member |
| POST | `/api/v1/ws/{ws_slug}/members/{id}/accept` | Accept pending member |
| DELETE | `/api/v1/ws/{ws_slug}/members/{id}/invite` | Cancel invitation |
| PUT | `/api/v1/ws/{ws_slug}/members/{id}/update` | Update member info (MCP path differs) |

### User/Account (7 gaps)
| Method | Path | Title |
|--------|------|-------|
| GET | `/api/v1/users` | Get user info |
| POST | `/api/v1/users/update-settings` | Update user settings |
| POST | `/api/v1/users/update` | Update user data |

**Note:** 12 intentionally unmapped endpoints (auth, analytics, account deletion, etc.) are excluded from this list.

### Knowledge Base (1 gap)
| Method | Path | Title |
|--------|------|-------|
| GET | `/api/v1/ws/{ws_slug}/articles/{article_slug}/children` | Get child articles |

---

## 6. DISCREPANCIES BETWEEN GAP_ANALYSIS.md AND CURRENT CODE

The GAP_ANALYSIS.md (dated 2026-06-10) makes claims that no longer match the current `endpoint_routes.py`:

| GAP_ANALYSIS Claim | Current Code | Verdict |
|---|---|---|
| `otask_kanban_tasks_list` uses **GET** | MCP uses **POST** `/kanbans/tasks` | **GAP_ANALYSIS WAS WRONG** — current code uses POST, matching the catalog |
| `otask_article_delete` uses `/destroy` | MCP uses `/delete` (line 160) | **GAP_ANALYSIS WAS WRONG** — current code uses `/delete`, matching the catalog |
| `otask_crm_deal_delete` uses `/destroy` | MCP uses bare `/{deal_slug}` (line 128) | **GAP_ANALYSIS WAS WRONG** — current code matches catalog |
| `otask_storage_*` path uses `/storages/{action}` without `/media/` | MCP uses `/storages/media/{action}` for create-folder, upload, destroy (lines 170-172) | **GAP_ANALYSIS PARTIALLY WRONG** — some storage paths now have `/media/` (create_folder, upload, delete), but download and rename are missing `/media/` |

---

## 7. COLLISIONS / DUPLICATE PATHS IN TOOL_ENDPOINT_MAP

These tools share the exact same method+path, meaning they are aliases and only one template is stored:

| Path | Method | Tools sharing it |
|------|--------|-----------------|
| `/api/v1/ws/{ws_slug}` | GET | `otask_workspace_overview`, `otask_workspace_cleanup`, `otask_cache_invalidate` |
| `/api/v1/ws/{ws_slug}/tasks` | GET | `otask_tasks_list`, `otask_tasks_compact_list`, `otask_tasks_digest`, `otask_tasks_for_member` |
| `/api/v1/ws/{ws_slug}/members` | GET | `otask_members_list`, `otask_member_resolve` |
| `/api/v1/ws/{ws_slug}/payments` | GET | `otask_payments_list`, `otask_payments_summary` |
| `/api/v1/ws/{ws_slug}/projects/{project_slug}/summary` | GET | `otask_project_get`, `otask_project_summary` |
| `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards` | GET | `otask_project_boards_list`, `otask_project_boards_compact_list`, `otask_project_board_columns_list` |
| `/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` | GET | `otask_project_board_tasks_list`, `otask_board_snapshot`, `otask_board_tasks` |
| `/api/v1/ws/{ws_slug}/storages/{folder_slug}` | GET | `otask_storage_browse_folder`, `otask_storage_folder_body` |
| `/api/v1/ws/{ws_slug}/tasks/{task_slug}` | PATCH | `otask_task_patch`, `otask_task_complete` |
| `/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description` | POST | `otask_project_update`, `otask_project_update_description` |
| `/api/v1/ws/{ws_slug}/tasks/{task_slug}/update` | POST | `otask_task_update`, `otask_task_tags_update` |
| `/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list` | POST | `otask_crm_deals_list`, `otask_crm_deals_compact_list` |

---

## 8. RECOMMENDATIONS

### Fix immediately (runtime breakage)
1. **`otask_workspace_overview`, `otask_workspace_cleanup`, `otask_cache_invalidate`** — All map to GET `/ws/{ws_slug}` but the catalog says POST. At most one of them can be correct. Verify which endpoint the API actually accepts for each.

### Fix soon (path/method will fail)
2. **`otask_global_search`** — Change path from `/search` to `/global-search` to match catalog.
3. **`otask_member_get`** — Change path from `/members/{member_slug}` to `/members/{member_slug}/info` to match the catalog's `/members/{id}/info`.
4. **`otask_member_delete`** — Change suffix from `/delete` to `/destroy` to match catalog.
5. **`otask_member_remove`** — Align with catalog's `/destroy` pattern.
6. **`otask_storage_download`** — Add `/media/` segment: `/storages/media/{media_slug}/download`.
7. **`otask_storage_rename`** — Add `/media/` segment and change `/rename` to `/editname`.
8. **`otask_crm_deal_create`** — Change from `/crm/deals/create` to bare POST `/crm/deals`.
9. **`otask_article_create`** — Change from `/articles/create` to bare POST `/articles`.

### Update GAP_ANALYSIS.md
The document dated 2026-06-10 contains several claims that are already fixed in the current code:
- `otask_kanban_tasks_list` method was incorrectly reported  
- `otask_crm_deal_delete` path was incorrectly reported  
- `otask_article_delete` path was incorrectly reported  
- Storage `/media/` segment situation is partially fixed
