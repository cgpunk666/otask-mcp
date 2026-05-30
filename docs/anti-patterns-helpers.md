# Anti-pattern audit: `helpers=globals()` service locator

> WP2 Phase A — audit snapshot (branch `wp2/server-core-toolcontext`, 2026-05-30)

## Problem

Every tool module registers via `register_*_tools(mcp, helpers=globals())` in `server.py`. That passes the **entire** `server.py` namespace as an untyped `dict[str, Any]`. Each module then repeats ~10–19 proxy wrappers:

```python
def _do_request(*args, **kwargs):
    return helpers["_do_request"](*args, **kwargs)
```

**Why this is an anti-pattern (service locator):**

| Symptom | Impact |
|---------|--------|
| Hidden dependencies | Tool code depends on 30+ names in `server.py`; static analysis and IDE navigation fail |
| Duplication | ~175 lines of identical wrappers across 14 files |
| Untyped surface | Typos in `helpers["..."]` fail at runtime only |
| Test coupling | Works only because `helpers` is live `globals()` — fragile if registration order changes |
| Bloated `server.py` | Profile/filter logic mixed with 40+ HTTP/response helpers |

## Target pattern

1. **`server_core.py`** — stateless shared helpers (`_do_request`, `_normalize_*`, `_resolve_ws_slug`, …). Explicit imports in tool modules.
2. **`context.py` + `ToolContext`** — runtime-only dependencies (`config_factory`, `get_client`) built via `build_tool_context(runtime_module=server)` so existing test monkeypatches on `otask_mcp.server` keep working.
3. **`server.py` runtime block** — `_config_factory`, `_client_factory`, `_get_client`, shared client cache, `_get_json`/`_post_json` remain here (test hooks patch `server.OtaskClient`).
4. **`register_*(mcp, ctx: ToolContext)`** — typed registration; no `helpers` dict.
5. **`server.py`** — re-exports `server_core` symbols for backward compat + remaining `helpers=globals()` until each module migrates.

```python
# server.py (target steady state for a migrated module)
_TOOL_CTX = build_tool_context(runtime_module=sys.modules[__name__])
_ARTICLES_TOOL_EXPORTS = register_articles_tools(mcp, ctx=_TOOL_CTX)
```

```python
# tools/articles.py (migrated)
from ..server_core import _do_request, _normalize_success, ...
from ..context import ToolContext

def register_articles_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    config = ctx.config_factory()
    client = ctx.get_client(config)
    ...
```

## Audit counts (`rg` on `src/`)

| Pattern | Count (baseline) | After pilot |
|---------|------------------|-------------|
| `helpers=globals()` in `server.py` | 16 | 14 (−articles, −misc) |
| `helpers[` references in `tools/` | 180 across 15 files | 168 across 13 files |
| `register_*` with `helpers: dict` | 14 modules | 12 modules |
| `register_*` with `ctx: ToolContext` | 0 | 2 (articles, misc) |
| `register_*` without helpers | 1 (scenarios) | 1 |

## `register_*` signatures

| Module | Signature | Status |
|--------|-----------|--------|
| `articles.py` | `(mcp, *, ctx: ToolContext)` | **Migrated (pilot)** |
| `misc.py` | `(mcp, *, ctx: ToolContext)` | **Migrated (pilot)** |
| `tasks.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `projects.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `crm.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `consolidated_crm.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `clients.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `members.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `finance.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `storage.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `accounts.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `workspace_tools.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `consolidated_simple.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `consolidated_finance_members.py` | `(mcp, *, helpers: dict[str, Any])` | Pending |
| `discovery.py` | `(mcp, *, helpers: dict[str, Any])` | Pending (2 helpers only) |
| `scenarios.py` | `(mcp)` only | N/A |

## Migration priority

| Priority | Module | `helpers[` uses | Rationale |
|----------|--------|-----------------|-----------|
| **P0 ✓** | `articles.py` | 11 → 0 | Pilot; small, isolated domain |
| **P0 ✓** | `misc.py` | 11 → 0 | Pilot; auth/health/search |
| **P1** | `accounts.py` | 11 | Small CRUD surface |
| **P1** | `storage.py` | 10 | Medium; few unique helpers |
| **P1** | `workspace_tools.py` | 8 | Team/workspace; moderate |
| **P2** | `clients.py` | 12 | Legacy clients API |
| **P2** | `finance.py` | 13 | Payments + pagination |
| **P2** | `consolidated_finance_members.py` | 12 | Consolidated; depends on finance patterns |
| **P2** | `consolidated_simple.py` | 11 | Dispatches to articles/storage/tags |
| **P3** | `members.py` | 14 | Pagination + compact output |
| **P3** | `crm.py` | 19 | Many extract/compact helpers |
| **P3** | `consolidated_crm.py` | 19 | Same helper set as crm |
| **P4** | `projects.py` | 18 | Task/board compact helpers |
| **P4** | `tasks.py` | 19 | Largest tool surface |
| **P5** | `discovery.py` | 2 | Only `_make_error`, `_validation_error` |

## Helper function → consumer files

| Helper | Consumer tool modules |
|--------|----------------------|
| `OtaskAPIError` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, members, projects, storage, tasks, workspace_tools |
| `_compact_params` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, members, projects, tasks |
| `_config_factory` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, members, projects, storage, tasks, workspace_tools |
| `_do_request` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, members, projects, storage, tasks, workspace_tools |
| `_get_client` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, members, projects, storage, tasks, workspace_tools |
| `_missing_ws_error` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, members, projects, storage, tasks, workspace_tools |
| `_normalize_error` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, members, projects, storage, tasks |
| `_normalize_success` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, members, projects, storage, tasks |
| `_resolve_ws_slug` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, members, projects, storage, tasks, workspace_tools |
| `_validation_error` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, discovery, finance, members, projects, storage, tasks, workspace_tools |
| `_is_missing` | accounts, clients, consolidated_crm, consolidated_finance_members, consolidated_simple, crm, finance, projects, storage, tasks |
| `_extract_ws_slug_from_endpoint` | clients, consolidated_crm, consolidated_finance_members, crm, finance, members, projects, tasks, workspace_tools |
| `_paginate_all` | consolidated_crm, crm, finance, members, projects, tasks |
| `_extract_items` | consolidated_crm, crm, members, projects, tasks |
| `_compact_collection_response` | consolidated_crm, crm, projects |
| `_apply_compact_output` | members, projects, tasks |
| `_compact_task` | projects, tasks |
| `_extract_task_items` | projects, tasks |
| `_extract_response_meta` | tasks |
| `_extract_compact_pagination` | tasks |
| `_first_present` | consolidated_crm, crm |
| `_pick_name` | consolidated_crm, crm |
| `_compact_people` | consolidated_crm, crm |
| `_post_json` | consolidated_crm, crm |
| `_make_error` | discovery |
| `_is_absolute_or_protocol_relative_path` | *(was misc only — now direct import in misc)* |

**Pilot modules (`articles`, `misc`)** now import stateless helpers from `server_core` and use `ToolContext` for `config_factory` / `get_client`.

## Blockers for downstream work packages

| WP | Blocker | Notes |
|----|---------|-------|
| **WP4** (middleware / error envelope) | Helpers still split: migrated modules use `server_core._normalize_*`; others use `globals()` indirection | Finish P1–P4 migration before central middleware hooks |
| **WP6** (ws_slug UUID validation) | `_resolve_ws_slug` lives in `server_core` — single place to add validation once all modules import it | Pilot already uses direct import |
| **Tests** | `tests/test_meta_integration.py` calls `sys.exit()` at import — breaks bare `pytest -q` | Script-style integration test; unit suite passes with `--ignore` |
| **Tests** | Monkeypatch targets `otask_mcp.server._config_factory` | `ToolContext` must delegate via `runtime_module` (implemented) |

## Verification commands

```bash
rg 'helpers\s*=\s*globals\(\)' src/
rg 'helpers\[' src/otask_mcp/tools --count
uv run pytest -q --ignore=tests/test_meta_integration.py
```
