# Recipe: Find all tasks for a performer

**Goal:** Review one person's workload across all projects.

**Tools:** 2 calls · **Workspace:** required

## Step 1 — Resolve the performer

```
otask_resolve(entity_type="member", query="Bob", ws_slug="<workspace-slug>")
→ note user_id from candidates
```

## Step 2 — List their tasks

```
otask_tasks_list(
    ws_slug="<workspace-slug>",
    performer="<user-id>"
)
→ all tasks assigned to this performer across all projects
```

## Optional: filter by status

```
otask_tasks_list(
    ws_slug="<workspace-slug>",
    performer="<user-id>",
    status_id="<in-progress-status-id>"
)
→ only tasks currently in progress
```

## Pitfalls

- `performer` expects a numeric user ID, not a name or slug
- Use `otask_resolve` to get the ID — guessing is unreliable
- Tasks in "Done" / completed columns still appear — add `status_id` to exclude them
