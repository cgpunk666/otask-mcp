"""Unit tests for task patch merge helper."""

from otask_mcp.tools._envelopes import build_task_move_update_body, merge_task_patch_body


def test_merge_task_patch_body_name_only_keeps_nested_priority():
    task_obj = {
        "name": "Original",
        "priority": {"id": 2, "name": "Medium"},
        "performers": [{"id": 7}],
    }

    body = merge_task_patch_body(task_obj, {"name": "Renamed"})

    assert body["name"] == "Renamed"
    assert body["priority_id"] == 2
    assert "priority_id" not in body or body["priority_id"] != 0


def test_merge_task_patch_body_omits_zero_priority_when_not_patched():
    task_obj = {
        "name": "Original",
        "priority_id": 0,
        "performers": [],
    }

    body = merge_task_patch_body(task_obj, {"name": "Renamed"})

    assert body["name"] == "Renamed"
    assert "priority_id" not in body


def test_merge_task_patch_body_allows_explicit_zero_priority():
    task_obj = {
        "name": "Original",
        "priority": {"id": 2},
    }

    body = merge_task_patch_body(task_obj, {"priority_id": 0})

    assert body["priority_id"] == 0


def test_merge_task_patch_body_preserves_project_and_board_context():
    task_obj = {
        "name": "Original",
        "priority": {"id": 3},
        "project": {"id": 42},
        "board_id": 99,
        "performers": [],
    }

    body = merge_task_patch_body(task_obj, {"description": "Updated"})

    assert body["description"] == "Updated"
    assert body["project_id"] == 42
    assert body["board_id"] == 99
    assert body["priority_id"] == 3


def test_merge_task_patch_body_preserves_existing_tags_on_status_only_patch():
    task_obj = {
        "name": "Original",
        "tags": [{"id": 7, "name": "bug"}],
        "performers": [],
        "board_column_id": 10,
    }

    body = merge_task_patch_body(task_obj, {"board_column_id": 11})

    assert body["board_column_id"] == 11
    assert body["tags"] == [7]


def test_merge_task_patch_body_omits_tags_when_task_has_none():
    task_obj = {
        "name": "Original",
        "performers": [],
        "board_column_id": 10,
    }

    body = merge_task_patch_body(task_obj, {"board_column_id": 11})

    assert "tags" not in body


def test_merge_task_patch_body_honors_explicit_empty_tags():
    task_obj = {
        "name": "Original",
        "tags": [{"id": 7, "name": "bug"}],
        "performers": [],
    }

    body = merge_task_patch_body(task_obj, {"tags": []})

    assert body["tags"] == []


def test_merge_task_patch_body_uses_title_when_name_missing():
    task_obj = {"title": "Subtask title", "priority_id": 2}
    body = merge_task_patch_body(task_obj, {"board_column_id": 11})
    assert body["name"] == "Subtask title"


def test_build_task_move_update_body_omits_name_and_priority():
    task_obj = {
        "title": "Subtask title",
        "name": "Subtask title",
        "priority_id": 3,
        "board_id": 10,
        "project_id": 20,
        "performers": [{"id": 1}],
    }
    body = build_task_move_update_body(task_obj, 99)
    assert body == {
        "board_column_id": 99,
        "name": "Subtask title",
        "priority_id": 3,
        "board_id": 10,
        "project_id": 20,
    }
    assert "performers" not in body
