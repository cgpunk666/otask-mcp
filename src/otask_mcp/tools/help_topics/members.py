"""Help topic: members"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Find and manage workspace members.', 'tools': ['otask_member_resolve', 'otask_members_list', 'otask_member_invite'], 'example': "otask_member_resolve(ws_slug='<your-ws-slug>', query='John')", 'tips': ['otask_member_resolve returns user_id needed for task performers.', 'Accepts name, email, slug, or numeric id.'], 'next_tool': 'otask_member_resolve', 'related_topics': ['assign-performer', 'workspace-setup']}
