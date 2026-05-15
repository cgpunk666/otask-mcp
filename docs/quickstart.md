# Quickstart

This guide gets `otask-mcp` running in ~5 minutes with a safe smoke check.

## 1) Prerequisites

- Python 3.11+
- oTask account credentials
- Network access to your oTask API base URL (default `https://api.otask.ru`)

## 2) Install

```bash
git clone <repo-url> otask-mcp
cd otask-mcp
python -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
```

## 3) Configure environment

```bash
cp .env.example .env
```

Fill required values in `.env`:

- `OTASK_USER`
- `OTASK_PASSWORD`

Optional but recommended:

- `OTASK_DEFAULT_WS_SLUG`
- `OTASK_TIMEOUT`
- `OTASK_MAX_RETRIES` (default: 3, max retries for 5xx/network errors)

Keep this disabled unless you explicitly need the escape hatch:

- `OTASK_ENABLE_RAW_REQUEST=0`

Optional profile/optimization (v0.9.0+, stable in v1.0.0):

- `OTASK_TOOL_PROFILE` — `meta` (default), `full`, `consolidated` (118 tools, action-based CRUD), `core`, `tasks-only`, `crm-only`, `projects-only`, `ops`
- `OTASK_TOOL_DOMAINS` — CSV of domains to load (e.g. `tasks,crm`)
- `OTASK_SHORT_DESCRIPTIONS` — set to `1` to truncate tool descriptions

Load env into your shell:

```bash
set -a
source .env
set +a
```

## 4) Verify installation

```bash
python -c "from otask_mcp.server import main; print('OK')"
```

What this validates:

- Package installed correctly
- All imports resolve without errors

## 5) Start MCP server

```bash
python -m otask_mcp
```

or

```bash
otask-mcp
```

Use one of the client configs from `docs/client-config-examples.md`.

## 6) First tool calls to verify host integration

- `otask_health`
- `otask_auth_status`
- `otask_teams_list`

If `otask_auth_status` says credentials are missing, your host likely did not pass env vars.
