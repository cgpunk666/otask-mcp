# Recipe: Create a project with tasks and columns

**Goal:** Set up a new project with columns (Kanban) and seed tasks.

**Tools:** 4 calls · **Workspace:** required

## Step 1 — Resolve or create the workspace

```
otask_resolve(entity_type="workspace", query="my-team")
→ pick workspace from candidates
```

## Step 2 — Create the project

```
otask_project_create(
    ws_slug="<workspace-slug>",
    name="Q3 Launch",
    description="Q3 product launch deliverables"
)
→ save project_slug from response
```

## Step 3 — Verify default columns exist

```
otask_project_columns_list(
    ws_slug="<workspace-slug>",
    project_slug="<project-slug>"
)
→ default columns: Backlog, To Do, In Progress, Done
  (skip step 4 if columns are already correct)
```

## Step 4 — Create custom columns (optional)

```
otask_board_column_create(
    ws_slug="<workspace-slug>",
    project_slug="<project-slug>",
    name="Review",
    color="#FFA500"
)
```

## Step 5 — Seed initial tasks

```
otask_task_create(
    ws_slug="<workspace-slug>",
    name="Write PRD",
    description="Product requirements document for Q3 launch",
    project_slug="<project-slug>"
)
→ repeat for each seed task
```

## Pitfalls

- `project_slug` ≠ `project_id` — use the slug from the create response
- Default columns are auto-created by oTask; only create custom ones
- Assign performers via `otask_task_patch` after creation if needed
