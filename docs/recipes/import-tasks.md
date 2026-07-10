# Recipe: Import tasks from a file

**Goal:** Bulk-create tasks from a CSV, JSON, or structured file.

**Tools:** 2 calls · **Workspace:** required

## Step 1 — Get the import template

```
otask_tasks_import_example(ws_slug="<workspace-slug>")
→ returns a JSON example showing the expected format
```

## Step 2 — Import the file

**From a local file:**
```
otask_tasks_import(
    file_path="/path/to/tasks.json",
    ws_slug="<workspace-slug>"
)
```

**From inline JSON body:**
```
otask_tasks_import(
    json_body={
        "tasks": [
            {"name": "Task 1", "description": "..."},
            {"name": "Task 2", "project_slug": "<slug>"}
        ]
    },
    ws_slug="<workspace-slug>"
)
```

## Expected format (from import_example)

```json
{
    "tasks": [
        {
            "name": "Task name",
            "description": "Optional description",
            "project_slug": "<optional>",
            "performer_id": "<optional>",
            "priority": "medium",
            "start_date": "2026-07-01",
            "end_date": "2026-07-15"
        }
    ]
}
```

## Pitfalls

- Import is a single API call — no progress per task (use `otask_task_create` in a batch for progress)
- `file_path` must be an absolute path accessible to the MCP server process
- Duplicate task names are allowed by oTask — verify before import
