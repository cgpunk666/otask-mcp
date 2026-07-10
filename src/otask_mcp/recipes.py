"""Recipe prompts — job-to-be-done workflows registered as MCP prompts.

Each prompt is a concrete, copy-pasteable recipe that agents can load
dynamically via ``otask_list_prompts(name="recipe-<slug>")``.
"""

from __future__ import annotations

from pathlib import Path

RECIPE_DIR = Path(__file__).resolve().parent.parent.parent / "docs" / "recipes"

RECIPES: dict[str, str] = {
    "recipe-create-project": "create-project-with-tasks.md",
    "recipe-overdue-tasks": "find-overdue-tasks.md",
    "recipe-crm-funnel": "build-crm-funnel.md",
    "recipe-import-tasks": "import-tasks.md",
    "recipe-mass-update": "mass-update-statuses.md",
    "recipe-tasks-by-performer": "tasks-by-performer.md",
    "recipe-create-workspace": "create-workspace.md",
    "recipe-compound-tools": "compound-tools-guide.md",
}

RECIPE_DESCRIPTIONS: dict[str, str] = {
    "recipe-create-project": "Create a project with tasks and Kanban columns from scratch.",
    "recipe-overdue-tasks": "Find overdue tasks and assign a performer in bulk.",
    "recipe-crm-funnel": "Build a CRM pipeline with client contacts and deals.",
    "recipe-import-tasks": "Bulk-import tasks from a CSV or JSON file.",
    "recipe-mass-update": "Move multiple tasks to a different status column in one batch.",
    "recipe-tasks-by-performer": "Review all tasks assigned to a specific team member.",
    "recipe-create-workspace": "Create a new workspace, invite members, and set up initial project.",
    "recipe-compound-tools": "★ Decision tree: when to use bootstrap, call_batch, resolve, and preview_delete to minimize call count.",
}


def load_recipe(name: str) -> str | None:
    """Load a recipe by its prompt name. Returns None if not found."""
    filename = RECIPES.get(name)
    if filename is None:
        return None
    path = RECIPE_DIR / filename
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")
