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

Keep this disabled unless you explicitly need the escape hatch:

- `OTASK_ENABLE_RAW_REQUEST=0`

Load env into your shell:

```bash
set -a
source .env
set +a
```

## 4) Run safe smoke check

```bash
python scripts/smoke_otask.py
```

For live contract verification (classifies expected feature-gated 404 vs real failures):

```bash
python scripts/live_contract_smoke.py
```

What this validates:

- Required env vars are present
- Config loads correctly
- Client can call low-risk `GET /api/v1/teams`
- Output does not print secret values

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
