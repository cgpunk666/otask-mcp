# oTask MCP — Contract Ledger (Risk-Priority Seed)

> **⚠ This is a risk-priority seed ledger, NOT a usage-derived one.**
> No telemetry data was used. Tool selection is based on:
> - Criticality of failure (destructive writes, data-loss potential)
> - Complexity of fallback chains (multi-hop error recovery)
> - Structural correctness requirements (envelope shape, parameter routing)
> - Representative coverage of read/write/delete/follow-on patterns

Each contract document captures the **observed-and-expected** behaviour of an oTask MCP tool as implemented in the current source. Contracts are versioned (`v1`). When a tool's behaviour changes, the corresponding contract must be bumped and annotated.

## Index

| # | Tool | Domain | Methods | Fallbacks | File |
|---|------|--------|---------|-----------|------|
| 1 | `otask_task_list_get_children` | Tasks | POST | none | `task_get_children.json` |
| 2 | `otask_crm_tasks_list` | CRM Tasks | POST | none | `crm_tasks_list.json` |
| 3 | `otask_crm_tasks_list_view` | CRM Tasks | POST | none | `crm_tasks_list_view.json` |
| 4 | `otask_crm_task_update` | CRM Tasks | PATCH | none | `crm_task_update.json` |
| 5 | `otask_crm_tasks_bulk_delete` | CRM Tasks | DELETE | none | `crm_tasks_bulk_delete.json` |
| 6 | `otask_comments_list` | Comments | POST | none | `comments_list.json` |
| 7 | `otask_comment_add` | Comments | POST | none | `comment_add.json` |
| 8 | `otask_task_comment_update` | Comments | PATCH | 405→delete+recreate | `comment_update.json` |
| 9 | `otask_members_list` | Members | GET | 404→`/members/list` | `members_list.json` |
| 10 | `otask_member_cancel` | Members | DELETE | 404→`/members/{id}/invite` | `member_cancel.json` |
| 11 | `otask_storage_browse` | Storage | GET | 500→`/storages/media` | `storage_browse.json` |
| 12 | `otask_storage_create_folder` | Storage | POST | none | `storage_create_folder.json` |

## Contract format

Every contract is a JSON file with:

```json
{
  "$schema": "contract-v1",
  "tool_name": "otask_...",
  "domain": "...",
  "version": 1,
  "methods": ["GET"|"POST"|"PATCH"|"DELETE"],
  "endpoint_template": "/api/v1/ws/{ws_slug}/...",
  "params": { ... },
  "body_schema": { ... },
  "success_envelope": {
    "keys_always_present": ["ok", "method", "endpoint", "data"],
    "data_structure": { ... }
  },
  "error_codes": {
    "missing_ws": "...",
    "validation": "...",
    "fallback": { "trigger": "...", "target": "..." }
  },
  "source_files": ["path/to/implementation.py"]
}
```

## Running the regression matrix

Tests live in `tests/test_contract_ledger.py`. They run offline using
the `FakeClient` fixture from `tests/conftest_tools.py`:

```bash
# Focused run
pytest tests/test_contract_ledger.py -v

# Full offline suite
pytest tests/ -v --ignore=tests/test_phase4_compact_live.py --ignore=tests/test_coverage_gaps_wp8.py
```
