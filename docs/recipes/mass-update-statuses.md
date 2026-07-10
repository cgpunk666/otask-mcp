# Recipe: Mass-update task statuses

**Goal:** Move multiple tasks to a different column/status in bulk.

**Tools:** 2 calls · **Workspace:** required

## Step 1 — Find tasks to move

```
otask_tasks_list(
    ws_slug="<workspace-slug>",
    project="<project-slug>",
    status_id="<current-status-id>"
)
→ list of task slugs in the source column
```

## Step 2 — Move all tasks in one batch

```
otask_call_batch(calls=[
    {"tool_name": "otask_task_patch", "args": {
        "task_slug": slug,
        "status_id": "<target-status-id>",
        "ws_slug": "<workspace-slug>"
    }}
    for slug in task_slugs
])
```

## Alternative: single-task update

```
otask_task_patch(
    task_slug="<slug>",
    status_id="<target-status-id>",
    ws_slug="<workspace-slug>"
)
```

## Pitfalls

- `status_id` is numeric — use `otask_project_columns_list` to find IDs
- Column names like "Done" are NOT valid — always use the numeric ID
- Batch size: `otask_call_batch` has no hard limit (concurrency cap is 5)
