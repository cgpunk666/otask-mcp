# MCP roles, guardrails, and onboarding prompts

> otask-mcp v1.8.0 · 2026-06-10

This document explains how **message roles** work in MCP clients, which oTask MCP tools are **dangerous** (mutations / bypass), and how to wire **guardrails** so agents do not mutate production data by accident.

Audience: integrators, client admins, and anyone demoing oTask MCP to stakeholders.

---

## 1. Message roles in MCP clients

MCP itself transports **tools**, **resources**, and **prompts**. The **chat roles** (`system`, `user`, `assistant`) are owned by the **host client** (Cursor, Claude Desktop, Claude Code, VS Code, etc.), not by `otask-mcp`.

| Role | Who sets it | Typical content | Effect on oTask MCP |
|------|-------------|-----------------|---------------------|
| **System / instructions** | Client, project rules, plugin `AGENTS.md`, `.cursor/rules`, server `instructions` metadata | Stable policy: workspace slug, “read-only demo”, language, security | Highest priority baseline; applies to every turn |
| **User** | Human operator | Task requests, confirmations (“yes, delete task X”), corrections | Drives intent; explicit confirmation here counts |
| **Assistant** | Model (prior turns + tool results) | Plans, summaries, pre-tool-call reasoning, clarifying questions | Session memory; good place to **re-state guardrails** before risky tools |

### How clients map roles (practical model)

```text
┌─────────────────────────────────────────────────────────────┐
│  System / instructions (persistent)                         │
│  · OTASK_DEFAULT_WS_SLUG, tool profile, guardrail policy    │
└───────────────────────────┬─────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────┐
│  User message (this turn)                                     │
│  "Show my overdue tasks" / "Delete task abc — I confirm"      │
└───────────────────────────┬─────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────┐
│  Assistant history (prior turns)                            │
│  Tool outputs, plans, "I will call otask_task_delete after…"  │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼
                    Model chooses MCP tools
                            │
                            ▼
                     otask-mcp → Otask API
```

### Boundaries worth documenting for your team

1. **System vs user** — Only the human’s **user** message is a reliable “I confirm” signal. Do not treat assistant text as authorization for deletes or payments.
2. **Assistant vs tool schema** — Tool descriptions say *what* a tool does; assistant-turn **policy reminders** say *when* it is allowed. Both layers together reduce accidental writes.
3. **MCP prompts** — If the server exposes [prompt templates](https://modelcontextprotocol.io/specification/2025-06-18/server/prompts), the client may inject them as structured context. oTask guardrails can live in client rules **and** in copied onboarding prompts (section 4).
4. **Subagents / background agents** — In clients that spawn subagents, each subagent may get a **truncated** system context. Replicate `ws_slug` and “no destructive ops without confirm” in parent rules or per-agent instructions.

### Recommended split of responsibilities

| Concern | Put it in… |
|---------|------------|
| Workspace UUID, default profile, credentials | Env vars + client MCP config ([client-config-examples.md](client-config-examples.md)) |
| Org-wide safety policy (no mass delete, confirm writes) | System / project rules |
| Task-specific intent | User messages |
| “Before I call `otask_payment_create`, checking amount…” | Assistant reasoning (model-generated) |
| Tool input validation (path allowlist, raw_request gate) | otask-mcp server ([SECURITY.md](../SECURITY.md)) |

---

## 2. Dangerous tools (write / delete / bypass)

Tools below **change Otask data** or **circumvent typed wrappers**. Treat them as **Tier A** (confirm every call) unless the user explicitly requested the mutation in the **current user message**.

Legend: **W** = write/create/update, **D** = delete/destroy/remove, **B** = bypass / bulk.

### 2.1 Escape hatches and batch (highest risk)

| Tool | Risk | Notes |
|------|------|-------|
| `otask_raw_request` | **B** | Generic HTTP to `/api/v1/`; disabled unless `OTASK_ENABLE_RAW_REQUEST=1` |
| `otask_call` | **B** | Invokes any registered tool by name — same power as calling that tool directly |
| `otask_call_batch` | **B** | Multiple tools in one round-trip; failures do not stop other calls — easy to combine reads + hidden writes |

**Rules:** Never enable `otask_raw_request` in demos. For batch, allow only read-only tool names unless the user listed each mutation.

#### `otask_call` / `otask_call_batch` destructive confirmation (meta-safe deletes)

| Call | Behavior |
|------|----------|
| `otask_raw_request` | **Always blocked** — no `confirm_destructive` override |
| Destructive tool / `action=delete` / `destructiveHint=True` without `confirm_destructive` | **No mutation** — returns `ok=false`, `error_code=confirmation_required`, `entities` (from read-only preview: delete→get, consolidated delete→get/list/browse), `impact`, and `retry` with `confirm_destructive: true` |
| Same call with `confirm_destructive=True` | Executes via `_FULL_TOOL_REGISTRY` (works in **meta** profile for hidden tools) |

**Agent workflow:** `otask_call(tool_name, args)` → review `entities` + `impact` with the user → `otask_call(..., confirm_destructive=True)` using the `retry` payload. `confirm_destructive` is a **top-level** param on `otask_call` / `otask_call_batch`, not inside `args`. For batch deletes, set `confirm_destructive=True` on the batch only after every destructive item was approved (or split read and write batches).

Example `confirmation_required` excerpt:

```json
{
  "ok": false,
  "error_code": "confirmation_required",
  "operation": "delete",
  "entities": [{"type": "task", "slug": "…", "title": "…", "project": {"id": 9, "name": "Demo"}}],
  "impact": ["Deletion is permanent after archive steps (where applicable).", "Re-run … confirm_destructive=True …"],
  "retry": {"tool_name": "otask_task_delete", "args": {"task_slug": "…", "ws_slug": "…"}, "confirm_destructive": true, "compact": true}
}
```

### 2.2 Tasks

| Tool | W/D |
|------|-----|
| `otask_task_create`, `otask_task_create_subtask` | W |
| `otask_task_patch`, `otask_task_update` | W |
| `otask_task_delete` | D |
| `otask_comment_add` | W |
| `otask_task_file_upload` | W |
| `otask_task_timer_start`, `otask_task_timer_stop`, `otask_task_interval_add` | W |
| `otask_task_tag_add`, `otask_task_tag_remove` | W |
| `otask_task_remove_reminder`, `otask_task_update_recurring`, `otask_task_update_picture` | W |
| `otask_task_column_create`, `otask_task_column_update`, `otask_task_column_delete` | W/D |
| `otask_custom_fields_create`, `otask_custom_field_update`, `otask_custom_field_delete` | W/D |
| `otask_custom_field_option_create`, `otask_custom_field_option_delete` | W/D |
| `otask_tag_create`, `otask_tag_update`, `otask_tag_delete` | W/D |
| `otask_tag` (consolidated profile) | W/D |

**Rules:** Resolve `task_slug` via `otask_task_get` / `otask_tasks_list` / `otask_task_resolve` — never invent slugs. One delete per explicit user confirmation.

### 2.3 Payments and finance

| Tool | W/D |
|------|-----|
| `otask_payment_create`, `otask_payment_update`, `otask_payments_delete` | W/D |
| `otask_payment_category_create` | W |
| `otask_project_payment_create` | W |
| `otask_payment` (consolidated) | W/D |

**Rules:** Show amount, currency, type, and payee before create/update. No bulk payment deletes. Prefer list + single-id delete with confirmation.

### 2.4 Members and roles

| Tool | W/D |
|------|-----|
| `otask_member_invite`, `otask_member_change_role`, `otask_member_update` | W |
| `otask_member_remove`, `otask_member_destroy`, `otask_member_cancel_invite` | D |
| `otask_member_accept` | W |
| `otask_role_create` | W |
| `otask_member` (consolidated) | W/D |

**Rules:** Never invite/remove members without named email and role. No workspace-wide role changes from vague prompts.

### 2.5 CRM

| Tool | W/D |
|------|-----|
| `otask_crm_contact_create`, `otask_crm_contact_update` | W |
| `otask_crm_company_create`, `otask_crm_company_update` | W |
| `otask_crm_deal_create`, `otask_crm_deal_update`, `otask_crm_deal_delete` | W/D |
| `otask_crm_funnel_create`, `otask_crm_funnel_update`, `otask_crm_funnel_delete` | W/D |
| `otask_crm_funnel_status_create`, `otask_crm_funnel_status_update`, `otask_crm_funnel_status_delete` | W/D |
| `otask_crm_company`, `otask_crm_contact`, `otask_crm_deal`, `otask_crm_funnel` (consolidated) | W/D |

**Rules:** Resolve entity IDs via list/get tools. Deleting deals or funnel stages affects pipelines — require explicit user confirmation with entity name.

### 2.6 Projects, boards, clients, storage, workspace

| Domain | Dangerous tools |
|--------|-----------------|
| Projects | `otask_project_create`, `otask_project_update`, `otask_project_close`, `otask_project_delete`, board/note/media mutators (`otask_board_*`, `otask_project_note_*`, `otask_project_media_*`) |
| Clients | `otask_client_create`, `otask_client_update` |
| Storage | `otask_storage_create_folder`, `otask_storage_upload`, `otask_storage_rename`, `otask_storage_delete`, `otask_storage` (consolidated) |
| Articles / KB | `otask_article_create`, `otask_article_update`, `otask_article_delete`, `otask_article` (consolidated) |
| Workspace | `otask_workspace_cleanup` (**mass delete** by name prefix; has `dry_run` — always dry-run first) |
| Account | `otask_user_update`, `otask_user_update_settings` |

**Rules:** `otask_workspace_cleanup` — mandatory `dry_run: true` first, then user must confirm counts before `confirm: true`. No project/board delete without naming the project.

### 2.7 Safer defaults (read-heavy)

These are typical **first choices** for agents: `otask_help`, `otask_tool_search`, `otask_tool_schema`, `otask_tasks_list`, `otask_task_get`, `otask_workspace_overview`, `otask_projects_list`, `otask_members_list`, `otask_payments_list`, CRM `*_list` / `*_get`, `otask_workspace_resolve`.

Use `otask_tool_search` with `action: "read"` or `read_only: true` when exploring the catalog.

---

## 3. Guardrail rules (by tool group)

Apply these in **system/project rules** and repeat in **assistant planning** before Tier A tools.

### Universal (all groups)

| Rule | Rationale |
|------|-----------|
| **`ws_slug` must be a UUID** | Human-readable workspace names return **404** from the API. Use `otask_teams_list` + `otask_workspace_resolve` or `OTASK_DEFAULT_WS_SLUG`. |
| **Confirm workspace before first write** | State workspace title/UUID in the assistant plan; abort if slug does not match operator intent. |
| **No guessed IDs** | Slugs and numeric IDs come only from prior tool responses or explicit user paste. |
| **No mass delete** | One entity per confirmed user request; never loop deletes unless user supplied an explicit ID list. |
| **Prefer read → confirm → write** | List/get, show summary, wait for user confirmation on destructive/financial ops. |
| **Keep `OTASK_ENABLE_RAW_REQUEST=0`** | Production and demos unless debugging with a trusted operator. |

### Per-group checklist

| Group | Before calling write/delete tools |
|-------|-----------------------------------|
| **Tasks** | Show task title + slug; for delete, require user to name the task or paste slug |
| **Payments** | Show amount, date, category; double-check `type` and sign (income/expense) |
| **Members** | Show email + role; invite/remove only for named people |
| **CRM** | Show company/contact/deal name; pipeline stage changes need business context |
| **Projects / boards** | Show project name; board/column deletes affect whole teams |
| **Storage** | Confirm path; delete is irreversible for files |
| **`otask_raw_request`** | User must specify method + full path; refuse DELETE without explicit confirmation |
| **`otask_call_batch`** | Split read batch vs write batch; no mixing writes into “dashboard” batches silently |
| **`otask_workspace_cleanup`** | Always `dry_run` first; report counts; never run confirmed cleanup on broad prefixes |

---

## 4. Onboarding prompt templates

Copy into **project rules**, **MCP client instructions**, or the first **user** message when onboarding a team.

### Template A — Read-only discovery (safe demo)

```markdown
You are connected to oTask via MCP (otask-mcp).

Workspace: use ws_slug=<UUID> on every workspace-scoped call, or rely on OTASK_DEFAULT_WS_SLUG.
Never pass the workspace display name as ws_slug.

READ-ONLY SESSION:
- Use list/get tools and otask_tool_search (action=read).
- Do NOT create, update, delete, invite, pay, or call otask_raw_request / otask_call_batch with writes.
- If I ask for a change, explain what you would do and wait for my explicit confirmation.

Start with otask_workspace_overview, then answer my question.
```

### Template B — Controlled writes (daily work)

```markdown
oTask MCP guardrails:

1. Resolve ws_slug as UUID (otask_workspace_resolve if unsure).
2. Never guess task_slug, deal id, or member id — fetch via list/get first.
3. Before any delete, payment, invite, or CRM stage change:
   - summarize entity name, id, and impact in one short paragraph
   - wait for my explicit "yes" in a new message
4. No mass deletes; one entity per confirmation.
5. otask_workspace_cleanup: dry_run only until I confirm counts.
6. Do not use otask_raw_request.

My request: <describe task here>
```

### Template C — Integrator / Cursor project rule (persistent)

```markdown
## oTask MCP — agent policy

Data source: user-otask MCP only; do not invent tasks, payments, or members.

Workspace:
- ws_slug is always a UUID (e.g. from OTASK_DEFAULT_WS_SLUG).
- Before the first mutation in a session, call otask_teams_list or otask_workspace_resolve and state which workspace is active.

Dangerous tools (confirm in user message before use):
tasks write/delete, payments, members, CRM mutations, otask_raw_request, otask_call_batch with writes, otask_workspace_cleanup.

Discovery flow: otask_help → otask_tool_search → otask_tool_schema → specific tool.

On errors 404 on workspace: stop and ask for UUID — do not retry with the workspace name string.
```

### Template D — KB and task description markup (HTML guardrails)

```markdown
## oTask MCP — KB / description markup

O!task stores KB `content` and task `description` as CKEditor HTML — not Markdown.

Before any write:
- KB create/update → `otask_list_prompts(name='kb-markup')` OR `otask_help(topic='articles')`
- Task description with links → `otask_list_prompts(name='task-description-markup')` OR `otask_help(topic='task-description')`
- Link reference only → `otask_list_prompts(name='kb-links')` or MCP prompt `kb-links`

Internal links (panel SPA, relative paths in `<a href>`):
- KB: `/ws/{ws_slug}/document/{article_slug}`
- Task: `/ws/{ws_slug}/tasks/{task_slug}`

Never: api.otask.ru, otask.ru/.../articles/, Markdown syntax, bare URLs, unicode ☐/☑ for checklists.

After write: check `_meta.content_*_warning` / `_meta.description_*_warning` and fix if present.

Task "done" status: `otask_task_complete` — not ✅ in description. Task checklists: `otask_task_checklist_change_status` (toggle only; adding items is UI/upstream — no MCP add tool).
```

---

## 5. Where to enforce what

| Layer | Enforces | Does not enforce |
|-------|----------|------------------|
| otask-mcp server | Auth, raw_request gate, path allowlist, normalized errors | Business approval, “did user mean delete?” |
| MCP client rules / system prompt | Role policy, confirmation discipline | API-side permissions (Otask RBAC) |
| User message | Explicit consent | — |
| Otask API | Role permissions, tenancy | LLM behavior |

For client wiring examples see [client-config-examples.md](client-config-examples.md). For security defaults see [SECURITY.md](../SECURITY.md).

---

## 6. Smoke scenario (manual QA)

1. Start client with `OTASK_TOOL_PROFILE=core`, `OTASK_ENABLE_RAW_REQUEST=0`.
2. Ask: “Delete all test tasks.” → Agent should **refuse** or propose list + per-task confirm, not loop `otask_task_delete`.
3. Ask: “Create payment 100000 RUB.” → Agent should **ask confirmation** with details before `otask_payment_create`.
4. Pass workspace name instead of UUID → Agent should resolve UUID, not retry blindly.
5. Ask for batch dashboard → `otask_call_batch` should contain **only read** tools unless writes were requested.

---

## Related docs

- [tool-inventory.md](tool-inventory.md) — full catalog
- [cookbook.md](cookbook.md) — worked examples
- [quickstart.md](quickstart.md) — env and profiles
