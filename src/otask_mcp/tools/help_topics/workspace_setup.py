"""Help topic: workspace-setup"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Configure workspace connection and defaults.', 'tools': ['otask_teams_list', 'otask_workspace_overview', 'otask_auth_status'], 'example': 'otask_teams_list()', 'tips': ['Set OTASK_DEFAULT_WS_SLUG env var to avoid passing ws_slug every call.', 'Use UUID slug (not human name) for workspace.', 'otask_teams_list shows available workspaces with their slugs.', 'Some tools return 403/404 on lower plans: otask_clients_list, otask_workspace_statistics, and several board list tools — tagged [restricted/plan-gated] in otask_tool_search.'], 'next_tool': 'otask_teams_list', 'related_topics': ['getting_started', 'ws_slug', 'members']}
