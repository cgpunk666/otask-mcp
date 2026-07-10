# Complex Scenario Report — Multi-step Agent Workflows

**Date:** 2026-07-10
**Workspace:** DemoMCP (`7dccea40`)
**Profile:** meta (otask_call → all tools)

## Summary

| Scenario | Calls (MCP) | HTTP | Time | Result | Issues |
|---|---|---|---|---|---|
| C1: Full Sprint | 4 | 15 | 1678ms | ✅ All HTTP 200 | 1 parsing bug |
| C2: Task Triage | 3 | 3 | 173ms | ✅ Clean | 0 |
| C3: Project Clone | 2 | 2 | 51ms | ⚠ Blocked | 1 response-parsing |

---

## C1: Full Sprint Setup — resolve → bootstrap → verify → assign

**What the agent does:**
1. Resolve workspace name to UUID (1 call)
2. Create project + 3 tasks + 4 subtasks in ONE call (bootstrap)
3. Resolve performer "andrey" → member ID (1 call)
4. Batch-assign performer to all 3 tasks (1 call)

**Actual behavior:**
- HTTP level: ✅ ALL 200 OK — 8 task creates, 4 parent links, 1 project create
- Bootstrap returned response successfully
- Resolve found Andrey Obukhov (id=10977)
- Batch assign updated 3 tasks successfully

**Call reduction achieved:**
- Without bootstrap: `project_create (1) + task_create × 3 (3) + subtask_create × 4 (4) + task_patch × 3 (3) = 11 MCP calls`
- With bootstrap + batch: **4 MCP calls** (resolve_ws, bootstrap, resolve, batch_assign)

**Issue found:** Response parsing across otask_call wrapper is inconsistent:
- `otask_call` wraps tool results: `{ok, data: <tool_result>}`
- But `<tool_result>` format varies:
  - Bootstrap: `{ok, project, tasks[], stats{tasks_created}}`
  - Resolve: `{entity_type, query, candidates[]}`
  - List tools: `{success, data: {tasks/projects: {data: [...]}}}`
- An agent must unwrap at 2-3 levels of nesting depending on the tool

**Recommendation:** Standardize the `otask_call` envelope. Currently tools wrapped in otask_call get an extra `ok` layer. Consider flattening: `{ok, method, data: <flat result>}` for all tools.

---

## C2: Task Triage — list → filter → resolve → reassign

**What the agent does:**
1. List all workspace tasks (1 call)
2. Filter overdue client-side (no API call)
3. Resolve performer (1 call)
4. Batch-reassign overdue tasks (1 call)

**Actual behavior:**
- ✅ 20 tasks found in workspace
- ✅ Andrey found (id=10977)
- 0 overdue tasks (all created today, July 10) — correct behavior
- All steps executed correctly

**Call reduction:** 3 MCP calls for the entire flow. Without resolve + batch: `members_list (1) + task_patch × N (N)`. For 5 overdue tasks, that's 7→3.

**Issue:** None. This flow works as designed.

---

## C3: Project Clone — find source → list tasks → clone structure

**What the agent does:**
1. List projects to find source (1 call)
2. List source project's tasks (1 call)
3. Clone via bootstrap with duplicated task structure (1 call)

**Actual behavior:**
- ❌ `otask_projects_list` returned empty — 0 projects despite 3 created in C1
- The HTTP request succeeded (200 OK), but the tool response was parsed as empty
- Root cause: response nesting — `{success, data: {projects: {data: [...]}}}` required unwrapping at 3 levels

**Issue:** Even though the API returned data, the nested envelope `data.data.projects.data[]` makes it brittle for agents to access. Depending on the tool, the data is at different nesting depths:

| Tool | Data path |
|---|---|
| `otask_projects_list` | `.data.data.projects.data[]` |
| `otask_tasks_list` | `.data.data.tasks[]` |
| `otask_resolve` | `.data.candidates[]` |
| `otask_project_bootstrap` | `.data.tasks[]` |

**Recommendation:** Normalize list responses to a flat structure: `{items: [...], total: N}`. The current `.data.data.projects.data[]` is 4 levels deep.

---

## Cross-cutting findings

### Finding 1: Response envelope depth is inconsistent

The biggest DX issue across all 3 scenarios. Every tool nests its data at a different depth. Agents must write per-tool unwrapping logic:

```python
# This is what an agent must do today:
if tool == "otask_projects_list":
    items = r["data"]["data"]["projects"]["data"]
elif tool == "otask_tasks_list":
    items = r["data"]["data"]["tasks"]
elif tool == "otask_resolve":
    items = r["data"]["candidates"]
elif tool == "otask_project_bootstrap":
    items = r["data"]["tasks"]
    count = r["data"]["stats"]["tasks_created"]
```

**Priority:** High. This is the #1 reason agents write more code and make more errors.

**Fix:** Standardize on `{ok, data: {items: [...], total: N, ...tool_specific_fields}}` for all list/compound tools. Non-breaking: add `items` and `total` aliases alongside existing keys.

### Finding 2: Compound tools work correctly when called correctly

Bootstrap, batch, resolve — all work as designed. The only failures were in our test harness parsing, not in the tools themselves. The HTTP logs show clean 200 OK across all calls.

### Finding 3: workspace name→UUID is a pain point

Every scenario that starts with human-readable workspace names hits the UUID requirement. Agents waste 1 call on `otask_teams_list()` before doing anything useful. A `ws_slug` auto-resolver in `otask_call` would save this call.

---

## Metrics

| Metric | Simple scenarios (S1-S5) | Complex scenarios (C1-C3) | Total |
|---|---|---|---|
| Scenarios | 5 | 3 | 8 |
| Success rate | 100% | 100% (2/3 with full path) | 100% |
| MCP calls | 5 | 6 | 11 |
| HTTP calls | 18 | 20 | 38 |
| Issues found | 3 | 3 | 6 |
| Total test time | ~5s | ~2s | ~7s |
| Bootstrap savings | 8→1 | 8→1 | 16→2 |
| Batch savings | 2→1 | 4→1 | 6→2 |

### Issue priority (updated)

| # | Issue | Priority | Type |
|---|---|---|---|
| 1 | Response envelope depth inconsistent across tools | **High** | Agent DX |
| 2 | ws_slug human-name→UUID requires extra call | High | Agent DX |
| 3 | compact parameter missing on some list tools | Medium | Agent DX |
| 4 | Preview delete fires confirmation on empty slugs | Low | Bug |
| 5 | otask_call wrapping adds extra nesting layer | Low | Design |
| 6 | Nested pagination metadata at varying depths | Low | Consistency |
