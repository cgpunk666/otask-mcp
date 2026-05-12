"""Tests for board extraction from raw API payloads (#8, #28)."""

from otask_mcp.tools._envelopes import extract_boards_from_payload, extract_created_task_identity


def test_extract_boards_from_tasks_envelope():
    payload = {
        "success": True,
        "data": {
            "tasks": {
                "data": [
                    {
                        "id": 596468,
                        "board_id": 58406,
                        "board_column_id": 299596,
                        "board": {"id": 58406, "name": "Первая доска"},
                        "board_column": {"id": 299596, "name": "To Do"},
                    }
                ]
            }
        },
    }

    boards = extract_boards_from_payload(payload)

    assert len(boards) == 1
    assert boards[0]["id"] == 58406
    assert boards[0]["name"] == "Первая доска"
    assert len(boards[0]["columns"]) == 1
    assert boards[0]["columns"][0]["id"] == 299596


def test_extract_created_task_slug_from_data_task_envelope():
    payload = {
        "data": {
            "task": {
                "slug": "a36a7fb9-7bba-409c-81a2-39a4a851d6ce",
                "id": 596471,
            }
        }
    }

    slug, child_id = extract_created_task_identity(payload)

    assert slug == "a36a7fb9-7bba-409c-81a2-39a4a851d6ce"
    assert child_id == 596471
