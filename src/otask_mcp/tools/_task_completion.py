"""Helpers for marking oTask tasks complete via board status, not description text."""

from __future__ import annotations

import re

# Markers agents often put in description instead of changing kanban status.
_COMPLETION_TEXT_RE = re.compile(
    r"(?:"
    r"✅|☑|✓|\[x\]|\[X\]"
    r"|(?:^|\s)(?:выполнено|завершено|done|completed|closed)(?:\s|$|[.:,;])"
    r"|(?:^|\s)готово[!.]?(?:\s*$)"
    r")",
    re.IGNORECASE | re.MULTILINE,
)

_ALTERNATIVE_TOOL = "otask_task_complete"


def description_suggests_completion_marking(description: str | None) -> bool:
    """True when description text looks like a manual «done» stamp without API status."""
    if not description or not str(description).strip():
        return False
    return _COMPLETION_TEXT_RE.search(str(description)) is not None


def completion_via_description_error(*, method: str, endpoint: str) -> dict:
    """Validation payload when only description is used to mark completion."""
    return {
        "ok": False,
        "error": (
            "Do not mark tasks complete by editing description with ✅/«Выполнено»/done. "
            "Use otask_task_complete or otask_task_patch(..., status='done') to move the "
            "task to a completed board column."
        ),
        "status_code": None,
        "method": method,
        "endpoint": endpoint,
        "field": "description",
        "hint": (
            "otask_task_complete(task_slug=..., ws_slug=...) sets status via board_column_id. "
            "For checklist rows use otask_task_checklist_change_status."
        ),
        "alternative_tool": _ALTERNATIVE_TOOL,
        "help_topic": "complete-task",
    }


SERVER_INSTRUCTIONS_TASK_COMPLETION = (
    "Task completion: use otask_task_complete or otask_task_patch(status='done'). "
    "Never mark done only in task description or KB article text. "
    "Verify _meta.resolved_board_column_id in the response. "
    "Help: otask_help(topic='complete-task')."
)
