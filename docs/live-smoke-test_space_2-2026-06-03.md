# Live smoke â€” test_space_2

- Workspace: **test_space_2** (`dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e`)
- Date (UTC): 2026-06-03 17:28
- Prefix: `[LIVE-SMOKE]`

## Summary by domain

| Domain | OK | Fail | Skip |
|---|---:|---:|---:|
| cleanup | 4 | 0 | 1 |
| clients | 0 | 0 | 1 |
| crm | 4 | 0 | 0 |
| discovery | 1 | 0 | 0 |
| finance | 2 | 0 | 0 |
| kb | 3 | 0 | 0 |
| projects | 4 | 0 | 3 |
| storage | 1 | 0 | 0 |
| tasks | 8 | 0 | 0 |
| workspace | 5 | 0 | 0 |

## task_complete

- Status: **ok** — resolved_board_column_id=303996

## Failures

No failures.

## Skipped (plan / preconditions)

- **projects** / project_boards: boards/kanban unavailable on current oTask plan (not an MCP bug)
- **projects** / board_columns: boards/kanban unavailable on current oTask plan (not an MCP bug)
- **projects** / board_snapshot: boards/kanban unavailable on current oTask plan (not an MCP bug)
- **clients** / client_create: clients module unavailable on plan — use otask_crm_company
- **cleanup** / project_delete: project already removed (HTTP 404)

## Improvement backlog (from smoke)

1. Verify `otask_task_complete` returns `resolved_board_column_id` on multi-column boards.
2. Map remaining scanner false-positives (`/projects/all`, `/files/get` PUT vs POST) in coverage matrix.
3. Document DELETE 405 entities if cleanup fails â€” include IDs in report.
4. Prefer `otask_workspace_overview` over `panel/summary` for agents.
5. CRM deal cleanup: confirm bulk delete API accepts slug arrays.
