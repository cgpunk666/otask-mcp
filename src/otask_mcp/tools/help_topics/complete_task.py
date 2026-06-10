"""Help topic: complete-task"""
from typing import Any


def load() -> dict[str, Any]:
    return {'summary': 'Mark tasks complete via kanban status (board column), not description text.', 'tools': ['otask_task_complete', 'otask_task_patch', 'otask_task_move', 'otask_project_board_columns_list', 'otask_task_checklist_change_status', 'otask_task_archive'], 'example': "otask_task_complete(ws_slug='<your-ws-slug>', task_slug='my-task')\n# or: otask_task_patch(..., status='done')", 'tips': ['Use otask_task_complete when the user says «отметить выполненным» / mark done.', 'Do NOT put ✅/«Выполнено» only in description or KB article — that is not task status.', 'Verify _meta.resolved_board_column_id in the response; if missing, list board columns and set board_column_id.', 'Single-column boards cannot show «done» visually — add a completed column or use archive.', 'Checklist rows: otask_task_checklist_change_status (per item), not markdown checkmarks.', 'Subtasks: call otask_task_complete for each subtask, then the parent.'], 'next_tool': 'otask_task_complete', 'related_topics': ['update-task', 'boards']}
