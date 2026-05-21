# server.py Modularization Implementation Plan

## Status (May 2026)

✅ **Completed** (non-breaking modular split finished).

- `src/otask_mcp/server.py` reduced from ~5k LOC monolith to orchestration-focused layer (~662 LOC).
- Tool behavior preserved (names/signatures/envelopes): inventory remains **149** tools.
- Domain modules now live under `src/otask_mcp/tools/`:
  - `tasks.py` (50)
  - `crm.py` (18)
  - `projects.py` (35)
  - `clients.py` (4)
  - `members.py` (11)
  - `finance.py` (8)
  - `storage.py` (6)
  - `articles.py` (5)
  - `accounts.py` (7)
  - `misc.py` (5)

Quality gates on completion:
- `pytest -q` ✅
- `ruff check src/` ✅
- `mypy src/ --ignore-missing-imports` ✅
- `python scripts/generate_tool_inventory.py` → `Total tools: 149` ✅

## Goal
Split `src/otask_mcp/server.py` (149 tools, ~5k lines) into domain modules **without runtime behavior changes**.

## Target module tree

- `src/otask_mcp/server.py`
  - keep `mcp = FastMCP("otask")`, startup wiring, profile filtering entrypoint.
  - import/register tools from domain modules.
- `src/otask_mcp/server_core.py`
  - shared factories (`_config_factory`, `_get_client`), error normalization, logging wrappers, compact params.
- `src/otask_mcp/tools/`
  - `__init__.py` (domain registration orchestration)
  - `system_tools.py` (`health`, `auth_status`, `endpoint_search`, `raw_request`)
  - `workspace_tools.py` (`teams`, `workspace_statistics`, `members`, `roles`, `user`)
  - `project_tools.py` (`projects`, `project`, `boards`, `notes`, `media`, `payments`)
  - `task_tools.py` (`tasks`, `task`, `kanban`, `columns`, timers/intervals/files/reminders)
  - `comment_tools.py` (`comment`, `comments`)
  - `crm_tools.py` (`crm_*`)
  - `finance_tools.py` (`payment`, `payments`, `payment_categories`, `analytics`)
  - `storage_tools.py` (`storage_*`)
  - `knowledge_base_tools.py` (`article_*`, `articles_*`)
  - `client_tools.py` (`client_*`, `clients_*`)
  - `reporting_tools.py` (`report_*`, exports/import examples)
- `src/otask_mcp/tool_inventory.py`
  - static inventory/classification helpers (already extracted; no runtime network)

## Mapping strategy for 149 tools

Deterministic mapping = exact-name override first, then first matching prefix.

- `otask_crm_*` -> `crm_tools.py`
- `otask_project_*`, `otask_projects_*`, `otask_board_*` -> `project_tools.py`
- `otask_task_*`, `otask_tasks_*`, `otask_kanban_*`, `otask_task_column_*`, `otask_task_columns*` -> `task_tools.py`
- `otask_comment_*`, `otask_comments_*` -> `comment_tools.py`
- `otask_payment_*`, `otask_payments_*`, finance analytics/categories -> `finance_tools.py`
- `otask_storage_*` -> `storage_tools.py`
- `otask_article_*`, `otask_articles_*` -> `knowledge_base_tools.py`
- `otask_client_*`, `otask_clients_*` -> `client_tools.py`
- `otask_report_*` -> `reporting_tools.py`
- Specials:
  - `otask_health`, `otask_auth_status`, `otask_endpoint_search`, `otask_raw_request` -> `system_tools.py`
  - `otask_teams_list`, `otask_workspace_statistics`, member/role/user tools -> `workspace_tools.py`

## Migration waves (non-breaking)

### Wave 0 — Baseline safety net
- Freeze behavior with current tests + add snapshot-like assertions:
  - tool count (149)
  - exact tool-name set
  - profile filtering behavior (`full/tasks-only/crm-only/projects-only`)
- Add inventory generator artifacts for drift visibility.

**Risk controls/tests**
- `pytest -q tests/test_tool_profiles.py tests/test_tool_inventory.py`
- Run inventory script; verify deterministic JSON/MD output.

### Wave 1 — Extract shared core helpers
- Move shared internals from `server.py` to `server_core.py`.
- Re-export or import back into `server.py` with same names to preserve call sites.

**Risk controls/tests**
- Contract tests for `_make_error`, `_normalize_success`, error-code mapping.
- Smoke on representative tools across domains.

### Wave 2 — Domain extraction with registration shims
- For each domain module:
  - copy tool functions verbatim (logic unchanged),
  - keep decorator names unchanged,
  - import shared helpers from `server_core.py`.
- In `server.py`, replace inline defs with `register_<domain>_tools(mcp)` style calls.
- Keep wave batched by low/high coupling:
  1) system + metadata
  2) comments/tags/custom-fields
  3) projects/boards
  4) tasks/kanban
  5) CRM
  6) finance/storage/kb/clients/reports/workspace

**Risk controls/tests per batch**
- Assert no tool add/remove/rename.
- Compare profile selections against baseline.
- Run targeted API contract unit tests for moved domain.

### Wave 3 — Cleanup and guardrails
- Remove dead imports/helpers from `server.py`.
- Add CI check: generated inventory must be up-to-date.
- Document module ownership and codeowners-style review hints.

**Risk controls/tests**
- Full `pytest -q`
- `ruff check .`
- `mypy src/otask_mcp`

## Non-breaking rules

- No tool name changes.
- No endpoint/method template changes.
- No parameter schema or return envelope changes.
- Preserve error taxonomy fields (`ok`, `error`, `status_code`, `detail`, `error_code`, etc.).
- Preserve profile prefix behavior and include/exclude override semantics.

## Rollback plan

- Keep each wave as isolated commit(s) with inventory diff.
- If any drift appears (tool set/profile mismatch), revert the wave commit and re-run baseline checks.

## Definition of done

- `server.py` is orchestration-focused (<~500 LOC target).
- All 149 tools live in domain modules with unchanged external behavior.
- Inventory artifacts and tests pass in CI.
