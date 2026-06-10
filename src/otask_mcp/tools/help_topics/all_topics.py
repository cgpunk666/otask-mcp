"""Help topic: all-topics"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Index of all available help topics.', 'tools': ['otask_help'], 'example': "otask_help(topic='all-topics')", 'tips': ["Pick a topic from related_topics and call otask_help(topic='...').", 'Use otask_help() without topic to see the list of available topics.'], 'next_tool': 'otask_help', 'related_topics': ['getting_started', 'ws_slug', 'assign-performer', 'create-subtask', 'create-task', 'update-task', 'task-description', 'kb-links', 'complete-task', 'create-project', 'manage-priorities', 'payments', 'articles', 'crm-deal', 'crm-delete', 'boards', 'performance', 'members', 'tasks-overview', 'workspace-setup']}
