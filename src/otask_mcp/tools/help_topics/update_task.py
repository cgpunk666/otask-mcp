"""Help topic: update-task"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Safely update task fields without resetting others.', 'tools': ['otask_task_patch', 'otask_task_update', 'otask_task_complete'], 'example': 'otask_task_patch(ws_slug=\'<your-ws-slug>\', task_slug=\'my-task\', description=\'<p><a href="/ws/<ws-slug>/document/<article-slug>">KB</a></p>\', merge=True)', 'tips': ['Prefer otask_task_patch with merge=True for partial updates.', 'otask_task_update requires a full JSON body and may reset unset fields.', "To mark done use otask_task_complete or status='done' — not ✅ in description.", 'priority_id: 1=low, 2=medium, 3=high, 4=critical.', "Before patching description with KB/task links: otask_help(topic='task-description') or otask_list_prompts(name='task-description-markup').", 'Links must be HTML <a href="/ws/{ws_slug}/document/{slug}"> — not Markdown or plain URL text.'], 'next_tool': 'otask_task_patch', 'related_topics': ['create-task', 'task-description', 'manage-priorities', 'complete-task']}
