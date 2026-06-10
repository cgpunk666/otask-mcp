"""Help topic: kb-links"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Internal link format for KB articles and task descriptions (alias for task-description + articles).', 'tools': ['otask_article_create', 'otask_task_patch', 'otask_help', 'otask_list_prompts'], 'example': '<a href="/ws/{ws_slug}/document/{article_slug}">KB title</a> or <a href="/ws/{ws_slug}/tasks/{task_slug}">#42 Task name</a>', 'tips': ['Panel SPA routes only: /ws/{ws_slug}/document/{slug} (KB) or /tasks/{slug} (task).', "Before otask_article_create/update: otask_help(topic='articles') or otask_list_prompts(name='kb-markup').", "Before task description with links: otask_help(topic='task-description') or otask_list_prompts(name='task-description-markup').", "Compact link reference: otask_list_prompts(name='kb-links') or MCP prompt kb-links.", 'Forbidden: api.otask.ru, otask.ru/.../articles/, Markdown [text](url), bare URLs in text.'], 'next_tool': 'otask_help', 'related_topics': ['task-description', 'articles']}
