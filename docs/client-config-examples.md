# Client config examples

> Updated for otask-mcp v1.3.0 (2026-05-25)

All examples keep `OTASK_ENABLE_RAW_REQUEST` disabled by default.

> Security: never hardcode real credentials in client config files committed to git.

## Shared env vars

**Authentication** — set **either** `OTASK_API_TOKEN` **or** both `OTASK_USER` + `OTASK_PASSWORD`:

- `OTASK_API_TOKEN` (optional) — pre-issued bearer token; skips `/api/v1/auth/login`. On HTTP 401 the client raises a clear error unless login credentials are also configured (then it re-logins once).
- `OTASK_USER` (required with password when no API token)
- `OTASK_PASSWORD` (required with user when no API token)
- `OTASK_BASE_URL` (optional, default `https://api.otask.ru`)
- `OTASK_DEFAULT_WS_SLUG` (optional but recommended)
- `OTASK_TIMEOUT` (optional, default `30`)
- `OTASK_MAX_RETRIES` (optional, default `3` — max retry attempts for 5xx/network errors)
- `OTASK_ENABLE_RAW_REQUEST` (optional, default `0`)
- `OTASK_TOOL_PROFILE` (optional, default `meta`; values: `meta`, `full`, `consolidated`, `core`, `tasks-only`, `crm-only`, `projects-only`, `ops`)
- `OTASK_TOOL_INCLUDE` (optional, CSV list of tool names to force-include)
- `OTASK_TOOL_EXCLUDE` (optional, CSV list of tool names to remove)
- `OTASK_TOOL_DOMAINS` (optional, CSV of domains: tasks,crm,finance,projects,members,storage,articles,clients)
- `OTASK_SHORT_DESCRIPTIONS` (optional, `1` to truncate descriptions to first sentence)

---

## MCP Client (YAML)

Use `config/mcp-example.yaml` as source of truth.

```yaml
mcp_servers:
  otask:
    command: "python"
    args: ["-m", "otask_mcp"]
    env:
      OTASK_BASE_URL: "${OTASK_BASE_URL:-https://api.otask.ru}"
      OTASK_USER: "${OTASK_USER}"
      OTASK_PASSWORD: "${OTASK_PASSWORD}"
      OTASK_DEFAULT_WS_SLUG: "${OTASK_DEFAULT_WS_SLUG}"
      OTASK_TIMEOUT: "${OTASK_TIMEOUT:-30}"
      OTASK_MAX_RETRIES: "${OTASK_MAX_RETRIES:-3}"
      OTASK_ENABLE_RAW_REQUEST: "${OTASK_ENABLE_RAW_REQUEST:-0}"
      OTASK_TOOL_DOMAINS: "${OTASK_TOOL_DOMAINS:-}"
      OTASK_SHORT_DESCRIPTIONS: "${OTASK_SHORT_DESCRIPTIONS:-0}"
```

---

## Cursor (mcp.json)

Common location: your code editor's MCP config (e.g., `.cursor/mcp.json` in project root).

```json
{
  "mcpServers": {
    "otask": {
      "command": "python",
      "args": ["-m", "otask_mcp"],
      "env": {
        "OTASK_BASE_URL": "https://api.otask.ru",
        "OTASK_USER": "${OTASK_USER}",
        "OTASK_PASSWORD": "${OTASK_PASSWORD}",
        "OTASK_DEFAULT_WS_SLUG": "${OTASK_DEFAULT_WS_SLUG}",
        "OTASK_TIMEOUT": "30",
        "OTASK_MAX_RETRIES": "3",
        "OTASK_ENABLE_RAW_REQUEST": "0",
        "OTASK_TOOL_DOMAINS": "",
        "OTASK_SHORT_DESCRIPTIONS": "0"
      }
    }
  }
}
```

If your Cursor build does not expand `${VAR}` in JSON, inject values from OS env instead.

---

## Claude Desktop / Claude Code

### MCP-compatible desktop (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "otask": {
      "command": "python",
      "args": ["-m", "otask_mcp"],
      "env": {
        "OTASK_BASE_URL": "https://api.otask.ru",
        "OTASK_USER": "${OTASK_USER}",
        "OTASK_PASSWORD": "${OTASK_PASSWORD}",
        "OTASK_DEFAULT_WS_SLUG": "${OTASK_DEFAULT_WS_SLUG}",
        "OTASK_TIMEOUT": "30",
        "OTASK_MAX_RETRIES": "3",
        "OTASK_ENABLE_RAW_REQUEST": "0",
        "OTASK_TOOL_DOMAINS": "",
        "OTASK_SHORT_DESCRIPTIONS": "0"
      }
    }
  }
}
```

### Claude Code (project `mcp.json` style)

```json
{
  "mcpServers": {
    "otask": {
      "command": "python",
      "args": ["-m", "otask_mcp"],
      "env": {
        "OTASK_USER": "${OTASK_USER}",
        "OTASK_PASSWORD": "${OTASK_PASSWORD}",
        "OTASK_MAX_RETRIES": "3",
        "OTASK_ENABLE_RAW_REQUEST": "0",
        "OTASK_TOOL_DOMAINS": "",
        "OTASK_SHORT_DESCRIPTIONS": "0"
      }
    }
  }
}
```

Use full env set from Shared env vars for production usage.

---

## OpenClaw

OpenClaw commonly consumes standard MCP JSON server blocks. Use the same structure as Cursor/Claude Code.

```json
{
  "mcpServers": {
    "otask": {
      "command": "python",
      "args": ["-m", "otask_mcp"],
      "env": {
        "OTASK_USER": "${OTASK_USER}",
        "OTASK_PASSWORD": "${OTASK_PASSWORD}",
        "OTASK_BASE_URL": "https://api.otask.ru",
        "OTASK_DEFAULT_WS_SLUG": "${OTASK_DEFAULT_WS_SLUG}",
        "OTASK_TIMEOUT": "30",
        "OTASK_MAX_RETRIES": "3",
        "OTASK_ENABLE_RAW_REQUEST": "0",
        "OTASK_TOOL_DOMAINS": "",
        "OTASK_SHORT_DESCRIPTIONS": "0"
      }
    }
  }
}
```

If your OpenClaw build uses a different key name (`servers` vs `mcpServers`), keep the same command/args/env payload.

---

## API token only (no login)

Use when you already have a bearer token (e.g. from the oTask web UI or a prior login). Do **not** commit the token.

```json
{
  "mcpServers": {
    "otask": {
      "command": "python",
      "args": ["-m", "otask_mcp"],
      "env": {
        "OTASK_API_TOKEN": "${OTASK_API_TOKEN}",
        "OTASK_BASE_URL": "https://api.otask.ru",
        "OTASK_DEFAULT_WS_SLUG": "${OTASK_DEFAULT_WS_SLUG}",
        "OTASK_ENABLE_RAW_REQUEST": "0"
      }
    }
  }
}
```

`otask_auth_status` reports `auth_mode: "api_token"` without exposing the secret.

---

## Generic stdio MCP client

```json
{
  "name": "otask",
  "transport": "stdio",
  "command": "python",
  "args": ["-m", "otask_mcp"],
  "env": {
    "OTASK_USER": "${OTASK_USER}",
    "OTASK_PASSWORD": "${OTASK_PASSWORD}",
    "OTASK_BASE_URL": "https://api.otask.ru",
    "OTASK_DEFAULT_WS_SLUG": "${OTASK_DEFAULT_WS_SLUG}",
    "OTASK_TIMEOUT": "30",
    "OTASK_MAX_RETRIES": "3",
    "OTASK_ENABLE_RAW_REQUEST": "0",
    "OTASK_TOOL_DOMAINS": "",
    "OTASK_SHORT_DESCRIPTIONS": "0"
  }
}
```

## Verification checklist for any client

1. `otask_health` returns `{status: "ok"}`.
2. `otask_auth_status` returns `ok: true`.
3. `otask_teams_list` returns data.
4. `otask_raw_request` returns disabled error (expected default).

---

## Profile & Optimization Examples

### Consolidated profile (118 tools, action-based CRUD)

```json
{
  "mcpServers": {
    "otask": {
      "command": "python",
      "args": ["-m", "otask_mcp"],
      "env": {
        "OTASK_USER": "${OTASK_USER}",
        "OTASK_PASSWORD": "${OTASK_PASSWORD}",
        "OTASK_DEFAULT_WS_SLUG": "${OTASK_DEFAULT_WS_SLUG}",
        "OTASK_TOOL_PROFILE": "consolidated"
      }
    }
  }
}
```

### Domain loading (only tasks + CRM)

```json
{
  "mcpServers": {
    "otask": {
      "command": "python",
      "args": ["-m", "otask_mcp"],
      "env": {
        "OTASK_USER": "${OTASK_USER}",
        "OTASK_PASSWORD": "${OTASK_PASSWORD}",
        "OTASK_DEFAULT_WS_SLUG": "${OTASK_DEFAULT_WS_SLUG}",
        "OTASK_TOOL_DOMAINS": "tasks,crm"
      }
    }
  }
}
```

### Short descriptions

```json
{
  "mcpServers": {
    "otask": {
      "command": "python",
      "args": ["-m", "otask_mcp"],
      "env": {
        "OTASK_USER": "${OTASK_USER}",
        "OTASK_PASSWORD": "${OTASK_PASSWORD}",
        "OTASK_DEFAULT_WS_SLUG": "${OTASK_DEFAULT_WS_SLUG}",
        "OTASK_SHORT_DESCRIPTIONS": "1"
      }
    }
  }
}
```

### Maximum token savings (~60%)

```json
{
  "mcpServers": {
    "otask": {
      "command": "python",
      "args": ["-m", "otask_mcp"],
      "env": {
        "OTASK_USER": "${OTASK_USER}",
        "OTASK_PASSWORD": "${OTASK_PASSWORD}",
        "OTASK_DEFAULT_WS_SLUG": "${OTASK_DEFAULT_WS_SLUG}",
        "OTASK_TOOL_PROFILE": "consolidated",
        "OTASK_TOOL_DOMAINS": "tasks,crm",
        "OTASK_SHORT_DESCRIPTIONS": "1"
      }
    }
  }
}
```
