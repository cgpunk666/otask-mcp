# Recipe: Find overdue tasks and assign a performer

**Goal:** Locate all overdue tasks and assign them to a specific team member.

**Tools:** 3 calls · **Workspace:** required

## Step 1 — Find overdue tasks

```
otask_tasks_list(
    ws_slug="<workspace-slug>",
    end_at_to="<today-date>",
    status_id="<open-status-id>"
)
→ list of overdue tasks with slugs
```

Filter: `end_at_to` limits to tasks with deadline on or before today.
Add `project="<project-slug>"` to scope to one project.

## Step 2 — Resolve the performer

```
otask_resolve(entity_type="member", query="Alice", ws_slug="<workspace-slug>")
→ pick member from candidates, note user_id
```

## Step 3 — Assign the performer to all overdue tasks

```
otask_call_batch(calls=[
    {"tool_name": "otask_task_patch", "args": {"task_slug": "<slug>", "performer_id": "<user_id>"}}
    for slug in overdue_task_slugs
])
→ batch assignment, one call instead of N
```

## Alternative: single-task assignment

```
otask_task_patch(
    task_slug="<task-slug>",
    performer_id="<user-id>",
    ws_slug="<workspace-slug>"
)
```

## Pitfalls

- `end_at_to` expects ISO date like `2026-07-31`
- `status_id` must be a numeric ID from `otask_project_columns_list`, not a name
- `performer_id` is a numeric user ID, not a slug — use `otask_resolve` to get it
