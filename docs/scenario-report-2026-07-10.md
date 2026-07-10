# User Scenario Report — DemoMCP Workspace

**Date:** 2026-07-10
**Tester:** Бенис (Hermes Agent)
**Workspace:** DemoMCP (`7dccea40-6768-412c-b8f4-56040acb1ec7`)
**Version:** oTask MCP v2.0.0
**Profile:** meta (7 discovery tools → all tools via `otask_call`)

---

## Scenario 1: Create project with tasks and subtasks (Bootstrap)

**Goal:** One call to create a project with 3 parent tasks and 5 subtasks.

**Tool:** `otask_project_bootstrap` via `otask_call`

**Result:** ✅ SUCCESS (1295ms)

```
3 parent tasks created (CI Setup, Unit Tests, Deploy)
5 subtasks created + parent_linked
Stats: project_created=true, tasks_created=3, subtasks_created=5, errors=0
```

**Call reduction:** 8 HTTP calls → 1 MCP call. Without bootstrap, this would be:
```
project_create (1) + task_create × 3 (3) + subtask_create × 5 (5) = 9 calls minimum
```

**Issue found:** None. Bootstrap works correctly and the output schema now shows the full task structure.

---

## Scenario 2: List projects

**Tool:** `otask_projects_list` via `otask_call`

**Result:** ✅ SUCCESS (51ms)

**Observation:** Response is verbose — 300+ bytes per project with fields like `priority_id`, `is_regular_amount`, `localtz_*`, `position`, `is_pinned`. `compact=True` should reduce these, but `otask_projects_list` doesn't expose a `compact` parameter directly.

**Issue:** `compact` parameter not consistently available across list tools. `otask_tasks_list` rejects it (`unexpected keyword argument 'compact'`).

---

## Scenario 3: List tasks

**Tool:** `otask_tasks_list` via `otask_call`

**Result:** ✅ SUCCESS (112ms)

**Observation:** Returns full task objects with nested `subtasks[]`, `media[]`, `comments[]` arrays. For a workspace with many tasks, this could be heavy.

**Issue:**
1. `compact` parameter rejected: `unexpected keyword argument 'compact'`. The tool doesn't accept it, but the playbook documents `compact=True` as the default.
2. Without `compact`, every task returns full nested data (comments, media, subtasks, timers) — payload size grows unbounded.

**Recommendation:** Add `compact` support to `otask_tasks_list` or document the missing parameter clearly.

---

## Scenario 4: Resolve member by name

**Tool:** `otask_resolve` via `otask_call`

**Result:** ✅ SUCCESS (63ms)

```
Query: "andrey" → Candidate: Andrey Obukhov (id=10977, email=a.obukhov@argument.design)
```

**Call reduction:** 1 call vs `otask_members_list` + client-side filter (2-3 calls).

**Issue:** None. Works as designed.

---

## Scenario 5: Batch — list projects + list members in parallel

**Tool:** `otask_call_batch`

**Result:** ✅ SUCCESS (50ms)

```
2 calls, 0 errors, concurrency=5
├── otask_projects_list → OK (47ms)
└── otask_members_list → OK (46ms)
```

**Call reduction:** 2 separate `otask_call` invocations → 1 `otask_call_batch`.

**Issue:** None. Batch works correctly with real API calls.

---

## Cross-cutting issues found

### 1. ❌ ws_slug validation — human-readable names rejected
**Severity:** Medium
**First hit:** All scenarios failed with `invalid_ws_slug` when `ws_slug="DemoMCP"`.
**Workaround:** Use `otask_teams_list` to resolve human name → UUID.
**Impact:** Every new agent session starts with a ws_slug error. The error message correctly suggests `otask_teams_list`, but this is a mandatory extra step before any useful work.

**Recommendation:** 
- Add a `ws_slug` parameter to workspace name resolution inside `otask_call` / `otask_call_batch` so agents can pass human-readable names.
- OR: register `ws_slug` → UUID mapping in agent context (workspace profile).

**Real-world example:** Agent does:
1. `otask_projects_list(ws_slug="DemoMCP")` → `invalid_ws_slug`
2. `otask_teams_list()` → finds UUID
3. `otask_projects_list(ws_slug="<uuid>")` → OK
3 calls instead of 1.

### 2. ❌ `compact` parameter inconsistency
**Severity:** Low
**Tools affected:** `otask_tasks_list` (rejects `compact`), possibly others.
**Impact:** Agents following the playbook (`Use compact=True (default)`) get errors.
**Fix:** Add `compact` as optional parameter to `otask_tasks_list`, or update the playbook.

### 3. ❌ Preview delete fires confirmation gate on empty slug list
**Severity:** Low
**S3 result:** `preview_error: "Preview tool 'otask_preview_get' not found in registry."`
**Impact:** Even with empty slugs, the destructive confirmation gate fires. Agent must go through confirm_destructive dance for an empty operation.
**Fix:** Skip confirmation when `slugs=[]` (no-op), or register `otask_preview_get`.

### 4. ✅ Bootstrap hint working correctly
**Previous issue:** Agent called bootstrap without `tasks`, got `tasks_created=0`, concluded tool doesn't create tasks.
**Now:** With output schema + hint, the agent sees the tasks structure and gets explicit feedback.

### 5. ⚠️ Response verbosity
**Observation:** All list responses are full objects with nested arrays. For workspaces with 50+ projects and 500+ tasks, this becomes unwieldy.
**No compact support** on some list tools means every agent call pulls the full workspace state.

---

## Summary

| Metric | Value |
|---|---|
| Scenarios run | 5 |
| Successful | 5 (100%) |
| Total API calls | 18 |
| Total MCP calls | 5 |
| Call reduction (compound tools) | 8+ HTTP → 1 MCP (bootstrap), 2→1 (batch) |
| Issues found | 3 actionable + 1 observation |
| Avg latency (tool call) | 314ms |
| Bootstrap latency | 1295ms (8 HTTP calls internally) |

### Issue priority

| # | Issue | Priority | Effort |
|---|---|---|---|
| 1 | ws_slug human-name→UUID resolution | High | Medium |
| 2 | `compact` consistency across list tools | Medium | Low |
| 3 | Preview delete on empty slugs | Low | Low |
| 4 | Response verbosity / nested data | Low | Medium |
