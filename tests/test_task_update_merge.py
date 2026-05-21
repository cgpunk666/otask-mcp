"""Tests for otask_task_update merge behavior (#4, #16)."""

from otask_mcp.tools._envelopes import merge_task_update_body


def test_partial_priority_update_merges_required_name():
    task_obj = {
        "name": "Keep me",
        "priority": {"id": 1},
        "project": {"id": 46614},
        "board_id": 58424,
        "board_column_id": 299686,
        "performers": [{"id": 10977}],
    }

    body = merge_task_update_body(task_obj, {"priority_id": 2})

    assert body["name"] == "Keep me"
    assert body["priority_id"] == 2
    assert body["project_id"] == 46614
    assert body["board_id"] == 58424


def test_project_id_only_update_includes_name_and_board_context():
    task_obj = {
        "name": "Task in project",
        "project": {"id": 46614},
        "board_id": 58424,
        "board_column_id": 299686,
        "performers": [],
    }

    body = merge_task_update_body(task_obj, {"project_id": 46614})

    assert body["name"] == "Task in project"
    assert body["project_id"] == 46614
    assert body["board_id"] == 58424
