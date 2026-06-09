"""Regression tests for post test_space_2 milestone backlog."""

from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.server_core import _normalize_error
from otask_mcp.tools._envelopes import (
    attach_create_response_meta,
    extract_board_identity_from_payload,
)


def test_extract_board_identity_from_nested_create_payload() -> None:
    payload = {
        "data": {
            "project": {"id": 10, "slug": "proj-1"},
            "board": {"id": 59130, "slug": "board-abc", "name": "Main"},
        }
    }

    board = extract_board_identity_from_payload(payload)

    assert board == {"board_id": 59130, "board_slug": "board-abc", "name": "Main"}


def test_attach_create_response_meta_sets_board_and_project() -> None:
    result: dict[str, Any] = {"ok": True}
    payload = {"data": {"board_id": 1, "board_slug": "b-1"}}

    attach_create_response_meta(result, payload, project_identity=("proj-1", 10))

    assert result["_meta"]["board"]["board_id"] == 1
    assert result["_meta"]["project_slug"] == "proj-1"
    assert result["_meta"]["project_id"] == 10


def test_extract_board_identity_from_task_create_data_data_task() -> None:
    """#033 — board at data.data.task.board (task_create shape) must resolve."""
    payload = {
        "data": {
            "data": {
                "task": {
                    "id": 123,
                    "slug": "task-abc",
                    "board": {"id": 59130, "slug": "board-abc", "name": "Main"},
                }
            }
        }
    }

    board = extract_board_identity_from_payload(payload)

    assert board is not None
    assert board["board_id"] == 59130
    assert board["board_slug"] == "board-abc"
    assert board["name"] == "Main"


def test_attach_create_response_meta_sets_board_from_task_create() -> None:
    """#033 — _meta.board populated from task_create response envelope."""
    result: dict[str, Any] = {"ok": True}
    payload = {
        "data": {
            "data": {
                "task": {
                    "id": 123,
                    "slug": "task-abc",
                    "board": {"id": 456, "slug": "b-slug", "name": "Kanban"},
                }
            }
        }
    }

    attach_create_response_meta(result, payload)

    assert "_meta" in result
    assert "board" in result["_meta"]
    assert result["_meta"]["board"]["board_id"] == 456
    assert result["_meta"]["board"]["board_slug"] == "b-slug"


def test_attach_create_response_meta_project_create_no_board() -> None:
    """#033 — project_create payload has no board; result._meta still has project identity."""
    result: dict[str, Any] = {"ok": True}
    payload = {
        "data": {
            "project": {"id": 10, "slug": "proj-1", "name": "Test Project"}
        }
    }

    attach_create_response_meta(result, payload, project_identity=("proj-1", 10))

    assert result["_meta"]["project_slug"] == "proj-1"
    assert result["_meta"]["project_id"] == 10
    # Board is not in create payload — attach_create_response_meta won't set it.
    # The follow-up _fetch_and_attach_project_board (in projects.py) handles this.


def test_normalize_error_distinguishes_project_and_workspace_404() -> None:
    project_exc = OtaskAPIError(
        status_code=404,
        method="GET",
        path="/api/v1/ws/uuid/projects/missing/summary",
        message="not found",
    )
    project_err = _normalize_error(
        project_exc,
        method="GET",
        endpoint="/api/v1/ws/00000000-0000-0000-0000-000000000099/projects/missing/summary",
    )
    assert "Project not found" in project_err["hint"]
    assert project_err["alternative_tool"] == "otask_projects_list"

    ws_exc = OtaskAPIError(
        status_code=404,
        method="GET",
        path="/api/v1/ws/bad-name",
        message="not found",
    )
    ws_err = _normalize_error(
        ws_exc,
        method="GET",
        endpoint="/api/v1/ws/bad-name",
    )
    assert "Invalid ws_slug" in ws_err["hint"]
    assert ws_err["alternative_tool"] == "otask_teams_list"


def test_normalize_error_task_create_missing_project_hint() -> None:
    exc = OtaskAPIError(
        status_code=422,
        method="POST",
        path="/api/v1/ws/u/tasks/create",
        body={"message": "Выберите проект"},
        message="validation failed",
    )
    err = _normalize_error(
        exc,
        method="POST",
        endpoint="/api/v1/ws/u/tasks/create",
    )
    assert "project_id is required" in err["hint"]
    assert err["alternative_tool"] == "otask_project_create"
    assert "create-task" in err["hint"]


async def test_help_without_topic_returns_index() -> None:
    result = await server.otask_help()

    assert result["ok"] is True
    assert result["topic"] is None
    assert "getting_started" in result["available_topics"]
    assert "create-task" in result["topic_summaries"]
    assert "topic='all'" in result["usage"]


async def test_tool_search_marks_plan_gated_tools() -> None:
    result = await server.otask_tool_search(query="clients_list")

    clients = [row for row in result["tools"] if row["name"] == "otask_clients_list"]
    assert clients
    assert clients[0]["plan_gated"] is True
    assert "[restricted/plan-gated]" in clients[0]["tag"]


async def test_tool_search_ru_zadacha_filters_weak_hits() -> None:
    result = await server.otask_tool_search(query="задача")

    assert result["count"] <= 30
    assert result["count"] >= 5
    kinds = {row["relevance_kind"] for row in result["tools"]}
    assert "weak" not in kinds
    assert "name_contains" in kinds or "word_match" in kinds


@pytest.mark.asyncio()
async def test_project_update_tags_404_returns_structured_error(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(
        status_code=404,
        method="POST",
        path="/api/v1/ws/u/projects/p/update-tags",
        message="not found",
    )

    result = await server.otask_project_update_tags("proj-1", tag_ids=[1])

    assert result["ok"] is False
    assert result["error_code"] == "endpoint_not_found"
    assert "update-tags" in result["hint"]
    assert result["_meta"]["tool_status"] == "deprecated"


@pytest.mark.asyncio()
async def test_project_create_attaches_board_meta(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "project": {"id": 10, "slug": "new-proj"},
            "board": {"id": 59130, "slug": "board-1"},
        }
    }

    result = await server.otask_project_create(name="New")

    assert result["ok"] is True
    assert result["_meta"]["board"]["board_id"] == 59130
    assert result["_meta"]["project_slug"] == "new-proj"


@pytest.mark.asyncio()
async def test_task_create_attaches_board_meta(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "task": {"id": 1, "slug": "t-1"},
            "board_id": 99,
            "board_slug": "b-99",
        }
    }

    result = await server.otask_task_create(name="Task", project_id=10)

    assert result["ok"] is True
    assert result["_meta"]["board"]["board_id"] == 99
    assert result["_meta"]["board"]["board_slug"] == "b-99"
