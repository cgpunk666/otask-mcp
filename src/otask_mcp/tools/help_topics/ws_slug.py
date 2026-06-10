"""Help topic: ws_slug"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'What ws_slug is and how to find the correct workspace UUID.', 'tools': ['otask_teams_list', 'otask_workspace_overview', 'otask_auth_status'], 'example': 'otask_teams_list()', 'tips': ["ws_slug is a UUID string like '866076a5-0711-4045-8b42-00d5b1e6f70c'.", 'Do not use the workspace display name as ws_slug — the API returns 404.', 'Set OTASK_DEFAULT_WS_SLUG env var to skip passing ws_slug on every call.', 'otask_teams_list shows all workspaces you can access with their slugs.'], 'next_tool': 'otask_teams_list', 'related_topics': ['getting_started', 'workspace-setup']}
