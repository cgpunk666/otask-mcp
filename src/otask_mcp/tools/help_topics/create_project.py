"""Help topic: create-project"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Create a new project with optional board.', 'tools': ['otask_project_create', 'otask_board_create', 'otask_project_boards_list'], 'example': "otask_project_create(ws_slug='<your-ws-slug>', name='My Project', description='...')", 'tips': ['project_id can be UUID or integer.', 'Use otask_project_boards_compact_list to discover board_id and column_id.'], 'next_tool': 'otask_project_create', 'related_topics': ['create-task', 'boards']}
