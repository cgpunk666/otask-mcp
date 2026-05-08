# server.py Modularization Implementation Plan

## Status (May 2026)

✅ **Completed** (non-breaking modular split finished).

- `src/otask_mcp/server.py` reduced from ~5k LOC monolith to orchestration-focused layer (~662 LOC).
- Tool behavior preserved (names/signatures/envelopes): inventory now at **160** tools.
- Domain modules live under `src/otask_mcp/tools/`:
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
- Additional modules:
  - `_pagination.py` — pagination helper with `auto_paginate` support for list tools (added in v0.8.3)

Quality gates on completion:
- `ruff check src/` ✅
- `mypy src/ --ignore-missing-imports` ✅
- `python -m pip wheel . --no-deps` ✅
- Import verification: `python -c "from otask_mcp.server import main; print('OK')"` ✅

## Goal (achieved)

Split `src/otask_mcp/server.py` into domain modules **without runtime behavior changes**.

## Target module tree (actual)

- `src/otask_mcp/server.py`
  - `mcp = FastMCP("otask")`, startup wiring, profile filtering entrypoint.
  - imports/registers tools from domain modules.
- `src/otask_mcp/server_core.py`
  - shared factories (`_config_factory`, `_get_client`), error normalization, logging wrappers, compact params.
- `src/otask_mcp/_pagination.py`
  - `paginate()` helper, `auto_paginate()` wrapper for list tools.
- `src/otask_mcp/tools/`
  - `__init__.py` (domain registration orchestration)
  - `tasks.py` (`tasks`, `task`, `kanban`, `columns`, timers/intervals/files/reminders)
  - `crm.py` (`crm_*`)
  - `projects.py` (`projects`, `project`, `boards`, `notes`, `media`, `payments`)
  - `clients.py` (`client_*`, `clients_*`)
  - `members.py` (`member_*`, `members_*`)
  - `finance.py` (`payment`, `payments`, `payment_categories`, `analytics`)
  - `storage.py` (`storage_*`)
  - `articles.py` (`article_*`, `articles_*`)
  - `accounts.py` (user/account tools)
  - `misc.py` (tags, custom fields, global search, reports, exports, kanban)

## Non-breaking rules (maintained)

- No tool name changes.
- No endpoint/method template changes.
- No parameter schema or return envelope changes.
- Preserve error taxonomy fields (`ok`, `error`, `status_code`, `detail`, `error_code`, etc.).
- Preserve profile prefix behavior and include/exclude override semantics.

## Definition of done

- ✅ `server.py` is orchestration-focused (~662 LOC).
- ✅ All 160 tools live in domain modules with unchanged external behavior.
- ✅ CI quality gates pass (ruff, mypy, build, import check).
