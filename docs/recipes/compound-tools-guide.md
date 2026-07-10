# Recipe: Call optimization — when to use compound tools

**Goal:** Minimize MCP call count for multi-step operations. Every compound tool
replaces 3-25 individual calls.

## Available compound tools

| Tool | Replaces | Call reduction | When |
|---|---|---|---|
| `otask_project_bootstrap` | `project_create` + N×`task_create` + M×`subtask_create` + `folder_create` | **20-25 → 1** | Project with tasks + subtasks known upfront |
| `otask_call_batch` | N×`otask_call(tool_name=X)` | **N → 1** | Any set of independent calls |
| `otask_resolve` | N domain-specific lookups | **N → 1** | Find a member/task/project by name |
| `otask_preview_delete` | N×`get` + review + N×`delete` | **2N → 1** | Check what would be deleted before committing |

## Decision tree per task type

### 1. Create a project with tasks

```
Knows tasks upfront?
├─ YES → otask_project_bootstrap          (1 call)
└─ NO (tasks discovered dynamically)
    ├─ All in same workspace → otask_call_batch  (1-2 calls)
    └─ Cross-workspace → individual otask_task_create + batch
```

### 2. Find an entity by name

```
Single entity type?
├─ YES → otask_resolve(entity_type="...")   (1 call per entity type)
└─ NO → domain-specific list + filter        (2-3 calls)
```

### 3. Update multiple tasks

```
Same operation on all?
├─ YES → otask_call_batch                   (1 call)
└─ NO → individual otask_task_patch          (N calls)
```

### 4. Delete multiple entities

```
Need preview first?
├─ YES → otask_preview_delete → review → otask_call_batch   (2 calls)
└─ NO (confident) → otask_call_batch                        (1 call)
```

### 5. Find+assign overdue tasks

```
otask_tasks_list(end_at_to="...") → otask_resolve(member) → otask_call_batch(patch)
```
3 calls total, regardless of task count. Without compound tools: 2 + N calls.

## Anti-patterns

| ❌ Don't | ✅ Do | Why |
|---|---|---|
| `otask_call(tool=create)` × 10 | `otask_call_batch([create × 10])` | 10 calls → 1 |
| `otask_project_create` + `task_create` × 5 + `subtask_create` × 10 | `otask_project_bootstrap(tasks=[...])` | 16 calls → 1 |
| `otask_members_list` + filter by name | `otask_resolve(entity_type="member")` | 2 calls → 1 |
| `otask_task_get` per slug → review → `otask_task_delete` per slug | `otask_preview_delete(slugs)` | 2N calls → 1 |

## When NOT to use compound tools

Compound tools are NOT the right choice when:
- Operations have sequential dependencies (create A → use A.id to create B → use B.slug to create C)
- You need intermediate validation between steps
- Error handling requires per-entity granularity
- The compound tool's overhead (larger JSON payloads) outweighs the call savings

The agent should always ask: "Can I express this as one `call_batch` or one `bootstrap`?"
> If yes — use it. If no — sequential is fine.

## Response envelope — always use `items` and `total`

Every `otask_call` response now carries flat aliases:

```json
{"ok": true, "items": [...], "total": 5, "data": {...}}
```

**Always prefer `r["items"]` over `r["data"]["data"]["projects"]["data"]`.** 
The flat aliases work consistently across ALL tool types —
`otask_projects_list`, `otask_tasks_list`, `otask_resolve`, 
`otask_project_bootstrap` — same path, every time.

**Anti-pattern:**
```python
if tool == "otask_projects_list":
    items = r["data"]["data"]["projects"]["data"]  # ❌ 4 levels, tool-specific
elif tool == "otask_tasks_list":
    items = r["data"]["data"]["tasks"]              # ❌ 3 levels
```

**Correct:**
```python
items = r["items"]  # ✅ works for all tools
```
