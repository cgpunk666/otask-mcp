"""Help topic: tasks-overview"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Get a quick overview of tasks across workspace.', 'tools': ['otask_workspace_overview', 'otask_tasks_digest', 'otask_tasks_for_member'], 'example': "otask_tasks_digest(ws_slug='<your-ws-slug>', performer='John')", 'tips': ['otask_workspace_overview for high-level summary with reference_data.', 'otask_tasks_digest for overdue/unassigned/review/stale slices.', 'otask_tasks_for_member for all tasks of a specific person.'], 'next_tool': 'otask_workspace_overview', 'related_topics': ['getting_started', 'performance']}
