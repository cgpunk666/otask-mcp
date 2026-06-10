"""Help topic: manage-priorities"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Set and understand task/project priorities.', 'tools': ['otask_task_patch', 'otask_task_create', 'otask_workspace_overview'], 'example': "otask_task_patch(ws_slug='<your-ws-slug>', task_slug='urgent-task', priority_id=4)", 'tips': ['Task priorities: 1=low, 2=medium, 3=high, 4=critical.', 'Project priorities: 100=low, 200=medium, 300=high.', 'See reference_data in otask_workspace_overview for full list.'], 'next_tool': 'otask_workspace_overview', 'related_topics': ['create-task', 'update-task']}
