# Agent Playbook — otask MCP

Guide for AI agents (Cursor, Claude Desktop, Claude Code, Continue.dev, and any
other MCP client) using `otask-mcp` to interact with oTask workspaces.
Covers the recommended workflow, common pitfalls, and best practices.

---

## Recommended Workflow

The golden standard for every oTask MCP interaction:

1. **`otask_help(topic="…")`** — load rules and markup guides before writing
2. **`otask_tool_search(query="…", category="…")`** — find the right tool (supports RU)
3. **`otask_tool_schema(tool_name="…")`** — inspect required params and input schema
4. **`otask_call(tool_name="…", arguments={…})`** — execute the tool

### Discovery Sequence

```
otask_help()                         → available topics, no topic needed
otask_tool_search(query="задача")    → find task tools (RU supported)
otask_tool_schema(tool_name="otask_task_create") → see required params
otask_call(tool_name="otask_task_create", arguments={...}) → execute
```

---

## Finding the Workspace

```python
# Always use compact mode — returns UUID slugs and names
teams = otask_teams_list(compact=true)

# Verify auth status for a specific workspace
auth = otask_auth_status(ws_slug="866076a5-0711-4045-8b42-00d5b1e6f70c")

# Resolve by name if needed
ws = otask_workspace_resolve(query="test workspace")
```

### Critical: `ws_slug` is Always a UUID

**NEVER** pass the workspace display name as `ws_slug` — the API returns 404.

| Wrong | Right |
|-------|-------|
| `ws_slug="test workspace"` | `ws_slug="866076a5-0711-4045-8b42-00d5b1e6f70c"` |
| `ws_slug="Argument"` | Copy UUID from `otask_teams_list` |

---

## Test Workspace

All testing and development operations use the **test workspace**:

- **Name:** test workspace (display name in API: "Argument")
- **ws_slug:** `866076a5-0711-4045-8b42-00d5b1e6f70c`
- **ID:** 11025

Never switch to other workspaces without an explicit request.

---

## Common Pitfalls and How to Avoid Them

### 1. `project_id` is Required on New Workspaces

On workspaces with no default project, `otask_task_create` fails with 422:

```
Error: project_id is required
→ Hint: Call otask_project_create first, then pass project_id
→ Alternative tool: otask_project_create
```

**Fix:** Create a project first, then use its ID.

### 2. Reminders Are UI-Only

`otask_task_set_reminder` returns `_meta.ui_only_until_upstream_fix=true` — the upstream API returns 422 for all payload types. Reminders can only be set via the oTask web UI.

**Do NOT** retry with different payload formats; this is a known upstream bug (#004).

### 3. KB Content Must Be CKEditor HTML

oTask stores KB article content and task descriptions in CKEditor 5 HTML — **not Markdown**.

**Before** `otask_article_create` / `otask_article_update`:
```python
otask_help(topic="articles")
# or
otask_list_prompts(name="kb-markup")
```

**Before** writing task `description`:
```python
otask_help(topic="task-description")
# or
otask_list_prompts(name="task-description-markup")
```

**After** writing, check `_meta.content_*_warning` or `_meta.description_*_warning` — fix and retry if warnings appear.

### 4. Internal Links Use `/ws/{ws_slug}/…` Paths

| Resource | Path |
|----------|------|
| KB article | `/ws/{ws_slug}/document/{article_slug}` |
| Task | `/ws/{ws_slug}/tasks/{task_slug}` |

**NEVER** use:
- `api.otask.ru/...` (API hostname)
- `/articles/...` (wrong route — use `/document/`)
- Bare URLs as link text
- Markdown `[text](url)` syntax

Compact reference: `otask_list_prompts(name="kb-links")`

### 5. Destructive Operations Require Confirm

All delete/destroy operations via `otask_call` use a two-step preview gate:

```python
# Step 1: Preview (no side effects)
otask_call(tool_name="otask_payments_delete", args={"ids": [123]})
# → Returns entities, impact, retry info

# Step 2: Confirm — confirm_destructive is TOP-LEVEL on otask_call, not inside args
otask_call(
    tool_name="otask_payments_delete",
    args={"ids": [123]},
    confirm_destructive=True,
)
```

**For `otask_payments_delete`:** use `ids=[...]` parameter (not `payment_ids`).
**For `otask_storage_delete`:** use **slug** values (not numeric IDs) — find slugs via `otask_storage_browse`.

### 6. CRM Deal Workflow

In v1.8.0+, `funnel_id` is optional — the first available funnel is auto-selected:

```python
# Minimal (auto-funnel + auto-status)
otask_crm_deal_create(
    ws_slug="...",
    name="New Deal"
)
```

For explicit funnel control, use the 3-step preflight:

```python
# Step 1: List available funnels
funnels = otask_crm_funnels_list(ws_slug="...")
funnel_id = funnels["data"][0]["id"]

# Step 2: Get statuses for that funnel
statuses = otask_crm_funnel_statuses_list(
    ws_slug="...",
    funnel_id=funnel_id
)
status_id = statuses["data"][0]["id"]  # first status = initial stage

# Step 3: Create deal
otask_crm_deal_create(
    ws_slug="...",
    funnel_id=funnel_id,
    status_id=status_id,
    name="New Deal"
)
```

### 7. Batch Calls Are Parallel — Not Sequential

`otask_call_batch` runs up to 5 calls in parallel via `asyncio.gather`. Do NOT use it for dependent chained calls (create → patch → delete) — race conditions will occur. Use sequential `otask_call` for dependencies.

### 8. Comment Tool Naming

The primary comment tool is `otask_comment_add`. In v1.8.0+, `otask_task_comment_create` is available as an alias — both work identically. The parameter is `comment` (not `text`). Use `otask_tool_search(query="комментарий")` if you forget.

---

## Caching Behavior

In v1.8.0+, the following read tools cache results for 120 seconds:

- `otask_projects_list`
- `otask_members_list`
- `otask_crm_funnels_list`
- `otask_teams_list`

Cached responses include `_meta.cached: true` and `_meta.cache_age_seconds`.

To manually invalidate the cache:
```python
otask_cache_invalidate(tool_name="otask_projects_list")  # single tool
otask_cache_invalidate()  # all cached tools
```

Cache is automatically invalidated on create/delete operations in the same domain.

---

## Profile Selection

Choose the right tool profile for your task:

| Profile | Use Case | Tool Count |
|---------|----------|------------|
| `meta` | Discovery only — search, schema, help | 6 |
| `core` | Daily task/project work | ~30 |
| `tasks-only` | Task-focused operations | ~50 |
| `crm-only` | CRM-only operations | ~40 |
| `projects-only` | Projects & boards & reports | ~15 |
| `ops` | Task/project + CRM + members + reports | ~60 |
| `consolidated` | Universal mixed-use, compact tools | 214 |
| `full` | Complete catalog for edge cases | 274 |

Set via `OTASK_TOOL_PROFILE` env var or `--profile` flag.

---

## Input Validation (v1.9.0+)

Starting in v1.9.0, common input patterns are validated locally before reaching the
oTask API. Validators live in `src/otask_mcp/tools/_validation.py`:

- **`validate_email`** — rejects malformed email addresses immediately
- **`validate_iso_date`** — ensures ISO-8601 format (`2024-01-15`, `2024-01-15T12:00:00Z`)
- **`validate_amount`** — rejects non-numeric payment amounts
- **`validate_positive_int`** — enforces min/max bounds on page, per_page, limit
- **`validate_non_empty`** — rejects whitespace-only strings

Validation errors return immediately with `ok: false` and a clear `error` message —
no API round-trip is made. See [cookbook.md](cookbook.md#input-validation-_validationpy) for examples.

---

## Destructive Confirmation Gate

All destructive operations (delete/destroy/remove/archive) via `otask_call` /
`otask_call_batch` require a mandatory two-step preview/confirm gate.
**The gate is always active** — no environment variable is needed.

```python
# Step 1 — Preview (no side effects)
otask_call(tool_name="otask_payments_delete", args={"ids": [123]})
# → Returns ok=false, error_code="confirmation_required",
#   entities, impact, retry info

# Step 2 — Confirm
# confirm_destructive is a top-level param on otask_call / otask_call_batch,
# NOT inside args
otask_call(
    tool_name="otask_payments_delete",
    args={"ids": [123]},
    confirm_destructive=True,
)
```

**Before/after example:**

```python
# First call — returns preview
response = otask_call(tool_name="otask_task_delete", args={"task_slug": "TASK-1001"})
# response == {
#     "ok": False,
#     "error_code": "confirmation_required",
#     "operation": "delete",
#     "entities": [{"type": "task", "slug": "TASK-1001", ...}],
#     "impact": ["Deletion is permanent after archive steps.", "Re-run with confirm_destructive=True"],
#     "retry": {"tool_name": "otask_task_delete", "args": {"task_slug": "TASK-1001"}, "confirm_destructive": True, "compact": True}
# }

# Second call — passes confirmation (top-level, not inside args)
result = otask_call(
    tool_name="otask_task_delete",
    args={"task_slug": "TASK-1001"},
    confirm_destructive=True,
)
# result == {"ok": True, "data": {...}}
```

> **Note:** Prior to v2.0.0 the gate was opt-in via `OTASK_REQUIRE_CONFIRM_DESTRUCTIVE=1`. As of v2.0.0 it is always active — destructive calls return `confirmation_required` on first invocation.
> As of the current release it is always-on per [ADR-004](adr/ADR-004-destructive-preview-gate.md).
> Remove any `OTASK_REQUIRE_CONFIRM_DESTRUCTIVE` or `OTASK_DESTRUCTIVE_SKIP` env vars — they have no effect.

---

## Error Self-Correction

oTask MCP errors include `hint` and `alternative_tool` fields. Always read them before retrying:

```json
{
  "ok": false,
  "error": "Project not found",
  "hint": "Verify project_slug or project_id via otask_projects_list.",
  "alternative_tool": "otask_projects_list"
}
```

Common error codes:
- `not_found` — verify identifiers with list/get tools
- `validation_failed` — check `otask_tool_schema` for required params
- `feature_unavailable` — plan-gated endpoint (use CRM companies instead of clients)
- `invalid_ws_slug` — UUID format required, not display name
- `missing_ws_slug` — set `OTASK_DEFAULT_WS_SLUG` or pass explicitly

---

## Marking Tasks Complete

To mark a task as done:

1. **Change status:** `otask_task_patch(status="done")` or `otask_task_patch(board_column_id=<done_column_id>)`
2. **Check response:** `_meta.status` and `_meta.resolved_board_column_id` must show completion
3. **Checklist items:** Use `otask_task_checklist_change_status` for each existing item (NOT checkboxes in description). There is no `otask_task_checklist_add` — adding items is UI/upstream only.
4. **Subtasks:** Mark each subtask done individually before the parent

Do NOT just edit the `description` with "✅ Выполнено" — that does NOT change the actual status.

---

## CI and Quality

The project maintains:
- **923+ tests** — pytest with async mode
- **ruff** — strict linting
- **mypy** — type checking
- **CI** — runs on every PR via GitHub Actions

All tests must pass before a release.

---

## New in v1.8.2 — Agent-Focused Tools

### `otask_mcp_version`

Quick diagnostics — version, git SHA, active profile, tool counts:

```
otask_mcp_version()
→ {"version": "1.8.2", "git_sha": "65c3bde7", "tool_profiles": {"active": "meta"}, "tools": {"exposed": 7, "total": 285}}
```

### `otask_agent_playbook`

10-section interactive guide. Use `section='...'` for a single topic:

```python
otask_agent_playbook(section='discovery')
# → {"title": "Workspace Discovery", "steps": [...], "best_practice": "..."}
```

Available sections: `discovery`, `member_resolution`, `task_workflows`, `knowledge_base`, `finance`, `crm`, `storage`, `profiles`, `safety`, `call_optimization`.

### `otask_task_unarchive`

Symmetrical to `otask_task_archive`:

```python
# Archive
otask_call("otask_task_archive", {"task_slug": "..."})
# Unarchive
otask_call("otask_task_unarchive", {"task_slug": "..."})
```

### `otask_tasks_compact_list(archived=True)`

Show hidden archived tasks:

```python
otask_call("otask_tasks_compact_list", {"archived": true, "limit": 50})
```

### Compact Parameters

`otask_members_list` and `otask_projects_list` now accept `compact` for reduced payloads:

```python
otask_call("otask_members_list", {"compact": true})
otask_call("otask_projects_list", {"compact": true})
```
