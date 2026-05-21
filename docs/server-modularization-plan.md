# server.py Modularization Implementation Plan

## Status (May 2026)

✅ **Completed** (non-breaking modular split + CRUD consolidation finished).

- `src/otask_mcp/server.py` reduced from ~5k LOC monolith to orchestration-focused layer (~927 LOC, includes profile system, domain loading, consolidated tool exclusion logic).
- Tool behavior preserved: full profile exposes **169** tools, consolidated profile exposes **115** tools.
- Domain modules live under `src/otask_mcp/tools/`:
  - `tasks.py` (56)
  - `crm.py` (18)
  - `projects.py` (36)
  - `clients.py` (4)
  - `members.py` (12)
  - `finance.py` (9)
  - `storage.py` (6)
  - `articles.py` (5)
  - `accounts.py` (8)
  - `misc.py` (6)
- Consolidated modules (v0.10.0):
  - `consolidated_crm.py` (4 tools — replaces 18 individual CRM tools)
  - `consolidated_finance_members.py` (2 tools — replaces 21 finance + member tools)
  - `consolidated_simple.py` (3 tools — replaces 15 article + storage + tag tools)
- Helper modules:
  - `_pagination.py` — pagination helper with `auto_paginate` support for list tools
  - `_member_resolver.py` — member resolution utilities

Quality gates on completion:
- `ruff check src/` ✅
- `mypy src/ --ignore-missing-imports` ✅
- `python -m pip wheel . --no-deps` ✅
- Import verification: `python -c "from otask_mcp.server import main; print('OK')"` ✅

## Goal (achieved)

Split `src/otask_mcp/server.py` into domain modules **without runtime behavior changes**. In v0.10.0, additionally consolidate 54 fine-grained tools into 9 action-based tools behind the `consolidated` profile.

## Profile system

The server supports runtime tool filtering via environment variables:

| Variable | Purpose |
|---|---|
| `OTASK_TOOL_PROFILE` | Select tool set: `full` (169), `consolidated` (115), `tasks-only`, `crm-only`, `projects-only`, `ops` |
| `OTASK_TOOL_DOMAINS` | Comma-separated domain filter (e.g. `tasks,crm`) applied on top of profile |
| `OTASK_TOOL_INCLUDE` | CSV tool names to force-include after profile selection |
| `OTASK_TOOL_EXCLUDE` | CSV tool names to remove after profile selection |
| `OTASK_SHORT_DESCRIPTIONS` | Set to `1` to truncate tool descriptions for token savings |

## Target module tree (actual)

- `src/otask_mcp/server.py`
  - `mcp = FastMCP("otask")`, startup wiring, profile filtering entrypoint.
  - `_CONSOLIDATED_REPLACED` frozenset listing 54 tools excluded in consolidated profile.
  - imports/registers tools from domain modules.
- `src/otask_mcp/server_core.py`
  - shared factories (`_config_factory`, `_get_client`), error normalization, logging wrappers, compact params.
- `src/otask_mcp/_pagination.py`
  - `paginate()` helper, `auto_paginate()` wrapper for list tools.
- `src/otask_mcp/tool_inventory.py`
  - profile prefix definitions, domain classification, tool counting/reporting.
- `src/otask_mcp/tools/`
  - `__init__.py` (domain registration orchestration)
  - `tasks.py` (`tasks`, `task`, `kanban`, `columns`, timers/intervals/files/reminders)
  - `crm.py` (`crm_*`) — 18 tools (original, used in full profile)
  - `projects.py` (`projects`, `project`, `boards`, `notes`, `media`, `payments`)
  - `clients.py` (`client_*`, `clients_*`)
  - `members.py` (`member_*`, `members_*`) — 12 tools (original, used in full profile)
  - `finance.py` (`payment`, `payments`, `payment_categories`, `analytics`) — 9 tools (original, used in full profile)
  - `storage.py` (`storage_*`) — 6 tools (original, used in full profile)
  - `articles.py` (`article_*`, `articles_*`) — 5 tools (original, used in full profile)
  - `accounts.py` (user/account tools)
  - `misc.py` (tags, custom fields, global search, reports, exports, kanban)
  - `consolidated_crm.py` (4 action-based CRM tools for consolidated profile)
  - `consolidated_finance_members.py` (2 action-based finance+member tools for consolidated profile)
  - `consolidated_simple.py` (3 action-based article+storage+tag tools for consolidated profile)
  - `_member_resolver.py` (member resolution utilities)
  - `_pagination.py` (pagination helper)

## Non-breaking rules (maintained)

- No tool name changes in full profile.
- Consolidated profile is opt-in (`OTASK_TOOL_PROFILE=consolidated`); full profile unchanged.
- No endpoint/method template changes.
- No parameter schema or return envelope changes.
- Preserve error taxonomy fields (`ok`, `error`, `status_code`, `detail`, `error_code`, etc.).
- Preserve profile prefix behavior and include/exclude override semantics.

## Definition of done

- ✅ `server.py` is orchestration-focused (~927 LOC) with profile + consolidation logic.
- ✅ All 169 tools live in domain modules with unchanged external behavior (full profile).
- ✅ Consolidated profile reduces to 115 tools (9 consolidated replacing 54 originals).
- ✅ CI quality gates pass (ruff, mypy, build, import check).
