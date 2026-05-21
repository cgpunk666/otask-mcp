"""Tests for otask_task_patch merge behavior (#26)."""

from otask_mcp.tools._envelopes import merge_task_patch_body


def test_name_only_patch_preserves_nested_priority():
    task_obj = {
        "name": "Original",
        "priority": {"id": 2, "name": "Medium"},
        "performers": [{"id": 7}],
        "project": {"id": 46593},
        "board_id": 58406,
    }

    body = merge_task_patch_body(task_obj, {"name": "Renamed"})

    assert body["name"] == "Renamed"
    assert body["priority_id"] == 2
    assert body["project_id"] == 46593
    assert body["board_id"] == 58406


def test_name_only_patch_omits_zero_priority_id_from_get():
    task_obj = {
        "name": "Original",
        "priority_id": 0,
        "performers": [],
    }

    body = merge_task_patch_body(task_obj, {"name": "Renamed"})

    assert body["name"] == "Renamed"
    assert "priority_id" not in body
