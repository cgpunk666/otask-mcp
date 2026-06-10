"""Help topic: create-subtask"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Create a subtask under an existing parent task.', 'tools': ['otask_task_create_subtask', 'otask_task_set_parent', 'otask_task_create', 'otask_task_tree'], 'example': "otask_task_create_subtask(ws_slug='<your-ws-slug>', parent_slug='parent-task', name='Sub-item')\nAliases: parent_task_slug and parent_id map to parent_slug.", 'tips': ['Use otask_task_create_subtask (one call) — required: ws_slug, parent_slug, name.', 'parent_slug aliases: parent_task_slug, parent_id (numeric id also accepted).', 'Two-step fallback: otask_task_create(..., project_id=...) then otask_task_set_parent.', 'Use otask_task_tree to view the full subtask hierarchy.', 'To comment on tasks use otask_comment_add (not otask_task_comment_create).'], 'next_tool': 'otask_task_create_subtask', 'related_topics': ['create-task', 'tasks-overview']}
