# oTask MCP Coverage Report

## Summary

- Total catalog endpoints: 240
- Total MCP tools (@mcp.tool): 149
- Tools with typed endpoint mapping: 143
- Unique typed method+path pairs: 134
- Covered (typed): 134
- Covered (raw only): 106
- Uncovered: 0
- Typed endpoints not present in catalog: 0

## Heuristic mapping rules

- tool is counted if decorated with @mcp.tool()
- typed endpoint mapping uses first string assignment to method/METHOD and endpoint_template/endpoint/ENDPOINT
- covered_raw_only requires catalog endpoint path to start with /api/v1/ and method in GET,POST,PUT,PATCH,DELETE

## Coverage buckets

### covered_typed
Count: 134
- `GET /api/v1/ws/{ws_slug}/panel/projects` -> otask_projects_list
- `POST /api/v1/ws/{ws_slug}/projects/create` -> otask_project_create
- `POST /api/v1/ws/{ws_slug}/projects/export` -> otask_projects_export
- `POST /api/v1/ws/{ws_slug}/projects/example-import` -> otask_projects_import_example
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/update-pinned` -> otask_project_update_pinned
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/update-description` -> otask_project_update, otask_project_update_description
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/update-tags` -> otask_project_update_tags
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/destroy` -> otask_project_delete
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/close` -> otask_project_close
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/summary` -> otask_project_get, otask_project_summary
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/statistics` -> otask_project_statistics
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/boards` -> otask_project_boards_compact_list, otask_project_boards_list
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/boards` -> otask_board_create
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` -> otask_board_tasks, otask_project_board_tasks_list
- `PATCH /api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` -> otask_board_update
- `DELETE /api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` -> otask_board_delete
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/media` -> otask_project_media
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/media/create-folder` -> otask_project_media_create_folder
- `DELETE /api/v1/ws/{ws_slug}/projects/{project_slug}/media/destroy` -> otask_project_media_destroy
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/notes` -> otask_project_notes
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/notes/create` -> otask_project_note_create
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update` -> otask_project_note_update
- `DELETE /api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/destroy` -> otask_project_note_delete
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/applications` -> otask_project_applications
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/tasks` -> otask_project_tasks
- ... and 109 more (see coverage-report.json)

### covered_raw_only
Count: 106
- `GET /api/v1/ws/{ws_slug}/projects/all`
- `GET /api/v1/ws/{ws_slug}/projects/list`
- `GET /api/v1/ws/{ws_slug}/projects/grouped-by-manager`
- `POST /api/v1/ws/{ws_slug}/projects/grouped-by-manager/load-more`
- `POST /api/v1/ws/{ws_slug}/projects/import`
- `PATCH /api/v1/ws/{ws_slug}/projects/{project_slug}`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}`
- `PUT /api/v1/ws/{ws_slug}/projects/{project_slug}/change-position`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/move-kanban`
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/files`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/boards/change-position`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/media/mediaDownloadGenerate`
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}`
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/download`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/editname`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/upload`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/notes/update-list`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update-pinned`
- `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/pdf/download`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/applications`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/applications/change-position`
- `DELETE /api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}`
- `PUT /api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}`
- `POST /api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}/update-pinned`
- `DELETE /api/v1/ws/{ws_slug}/projects/{project_slug}/tasks/destroy`
- ... and 81 more (see coverage-report.json)

### uncovered
Count: 0

## Typed endpoints not in catalog

Count: 0

## Repro

- `python scripts/generate_coverage_report.py`
