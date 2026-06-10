"""Help topic: assign-performer"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Assign a performer to a task using their user_id.', 'tools': ['otask_task_patch', 'otask_task_create', 'otask_members_list', 'otask_member_resolve'], 'example': "otask_task_patch(ws_slug='<your-ws-slug>', task_slug='my-task', performers=[123], merge=True)", 'tips': ["Use field 'performers' (array, not 'performer_id'). Accepts user_id integers from otask_member_resolve.", "Alias 'performer_ids' is also accepted and maps to 'performers'.", 'Use otask_member_resolve to find user_id by name/email.', 'performers is an array of user_id integers.', 'With merge=True (default), other fields are preserved.'], 'next_tool': 'otask_member_resolve', 'related_topics': ['members', 'create-task', 'update-task']}
