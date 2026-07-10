# Recipe: Create a project with tasks and columns

**Goal:** Set up a new project with tasks, subtasks, performers, and deadlines —
in **1-2 calls instead of 20-25**.

## Path A: Bootstrap (recommended — 1 call)

Use `otask_project_bootstrap` when you know all tasks upfront:

```
otask_project_bootstrap(
    ws_slug="<workspace-slug>",
    project_name="Q3 Launch",
    project_description="<p>Q3 product launch deliverables</p>",
    project_end_at="2026-09-30",
    folder_name="Q3 Projects",          # auto-creates folder if missing
    member_ids=[10117, 11431],          # project members
    tasks=[
        {
            "name": "Write PRD",
            "description": "<p>Product requirements document</p>",
            "priority_id": 4,           # 4 = urgent
            "end_at": "2026-07-15",
            "performers": [10117],
            "subtasks": [
                {"name": "Draft outline", "end_at": "2026-07-10"},
                {"name": "Review with stakeholders", "end_at": "2026-07-14"},
            ]
        },
        {
            "name": "Design mocks",
            "end_at": "2026-08-01",
            "performers": [11431],
            "subtasks": [
                {"name": "Wireframes", "end_at": "2026-07-20"},
                {"name": "High-fidelity", "end_at": "2026-07-30"},
            ]
        },
    ]
)
```

Response includes:
- `data.project` — created project details (slug, id)
- `data.tasks[]` — each parent task with `subtasks[]`
- `data.stats` — `project_created`, `tasks_created`, `subtasks_created`, `errors`
- `data.errors[]` — any creation failures

**When to use:** you know 80%+ of the task structure in advance.
This is the canonical path. The agent should default to this.

## Path B: Staged CRUD (5-10 calls — only when needed)

Use individual calls when you need **fine-grained control** between steps:
the project must exist before you can discover columns, or tasks depend on
dynamic resolution results.

Step 1 — Create the project:

```
otask_project_create(
    ws_slug="<workspace-slug>",
    name="Q3 Launch",
    description="<p>Q3 product launch deliverables</p>"
)
→ save project_slug
```

Step 2 — Seed tasks via batch:

```
otask_call_batch(calls=[
    {"tool_name": "otask_task_create", "args": {"ws_slug": "...", "name": "Write PRD", "project_slug": "..."}},
    {"tool_name": "otask_task_create", "args": {"ws_slug": "...", "name": "Design mocks", "project_slug": "..."}},
])
→ saves 1 call vs N individual otask_call
```

Step 3 — Add subtasks to created parents:

```
otask_subtask_create(ws_slug="...", parent_task_slug="<slug>", name="Draft outline")
```

## Decision tree

```
Agent wants to create project + tasks + subtasks
│
├─ Knows tasks upfront? → otask_project_bootstrap   (1-2 calls)
│
├─ Tasks depend on dynamic discovery?
│   ├─ Same workspace? → otask_call_batch            (2-3 calls)
│   └─ Cross-workspace? → individual + batch          (3-5 calls)
│
└─ Only a project, no tasks? → otask_project_create  (1 call)
```

## Pitfalls

- Bootstrap: `project_end_at` is ISO date, not datetime
- Bootstrap: `member_ids` is numeric, not slugs — use `otask_resolve` first
- batch: 5 concurrent calls max, preserves input order
- CRUD: `otask_call_batch` for parallel creates, not sequential dependency chains
