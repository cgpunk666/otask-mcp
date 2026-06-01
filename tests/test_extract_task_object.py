"""Tests for subtask-aware task object extraction (#023)."""

from otask_mcp.tools._tasks_helpers import extract_task_object


def test_extract_task_object_prefers_subtask_over_nested_parent():
    payload = {
        "success": True,
        "data": {
            "id": 608346,
            "slug": "sub-slug",
            "name": "MCP-REG-subtask-KEEP-NAME",
            "priority_id": 3,
            "parent_id": 608345,
            "task": {
                "id": 608345,
                "slug": "parent-slug",
                "name": "MCP-REG-parent",
                "priority_id": 1,
            },
        },
    }

    task_obj = extract_task_object(payload)

    assert task_obj["id"] == 608346
    assert task_obj["name"] == "MCP-REG-subtask-KEEP-NAME"
    assert task_obj["priority_id"] == 3
