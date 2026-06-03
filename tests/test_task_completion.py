"""Tests for task completion guardrails and otask_task_complete."""

from __future__ import annotations

from typing import Any

import pytest

import otask_mcp.server as server
from otask_mcp.config import OtaskConfig
from otask_mcp.tools._task_completion import (
    description_suggests_completion_marking,
)
from tests.conftest_tools import FakeClient


@pytest.mark.parametrize(
    "text,expected",
    [
        ("✅ Выполнено", True),
        ("Статус: done", True),
        ("☑ пункт чеклиста", True),
        ("Обычное описание без маркеров", False),
        ("Готово к ревью", False),
    ],
)
def test_description_suggests_completion_marking(text: str, expected: bool) -> None:
    assert description_suggests_completion_marking(text) is expected


async def test_task_patch_rejects_completion_only_description(fake_setup: dict[str, Any]) -> None:
    task_patch = getattr(server, "otask_task_patch")
    result = await task_patch(
        task_slug="task-7",
        description="✅ Выполнено. См. статью в базе знаний.",
    )

    assert result["ok"] is False
    assert "Do not mark tasks complete" in result["error"]
    assert result["alternative_tool"] == "otask_task_complete"
    assert result["help_topic"] == "complete-task"
    assert len(fake_setup["clients"]) == 0


async def test_task_patch_allows_description_with_status_done(monkeypatch: pytest.MonkeyPatch) -> None:
    """Description with checkmarks is OK when status=done is also provided."""
    responses: dict[str, Any] = {
        "task": {
            "id": 7,
            "slug": "task-7",
            "name": "Task",
            "board_id": 10,
            "board_column_id": 101,
            "performers": [],
        },
        "boards": {
            "boards": [
                {
                    "id": 10,
                    "columns": [
                        {"id": 101, "name": "Сделать", "type": "new"},
                        {"id": 102, "name": "Готово", "type": "completed"},
                    ],
                }
            ]
        },
    }

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            if path.endswith("/boards"):
                return responses["boards"]
            if path.endswith("/update"):
                return responses["task"]
            return responses["task"]

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(
        user="u",
        password="p",
        base_url="https://api.test",
        default_ws_slug="00000000-0000-0000-0000-000000000001",
    )
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = await server.otask_task_patch(
        task_slug="task-7",
        description="✅ Выполнено",
        status="done",
    )

    assert result["ok"] is True
    assert result["_meta"]["resolved_board_column_id"] == 102


async def test_task_complete_delegates_to_patch_with_status(monkeypatch: pytest.MonkeyPatch) -> None:
    responses: dict[str, Any] = {
        "task": {
            "id": 7,
            "slug": "task-7",
            "name": "Task",
            "board_id": 10,
            "board_column_id": 101,
            "performers": [],
        },
        "boards": {
            "boards": [
                {
                    "id": 10,
                    "columns": [
                        {"id": 101, "name": "Сделать", "type": "new"},
                        {"id": 102, "name": "Готово", "type": "completed"},
                    ],
                }
            ]
        },
    }

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            if path.endswith("/boards"):
                return responses["boards"]
            if path.endswith("/update"):
                return responses["task"]
            return responses["task"]

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(
        user="u",
        password="p",
        base_url="https://api.test",
        default_ws_slug="00000000-0000-0000-0000-000000000001",
    )
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = await server.otask_task_complete(task_slug="task-7")

    assert result["ok"] is True
    assert result["_meta"]["status"] == "done"
    assert result["_meta"]["completion_tool"] == "otask_task_complete"
    assert result["_meta"]["resolved_board_column_id"] == 102


async def test_help_complete_task_topic() -> None:
    result = await server.otask_help(topic="complete-task")
    assert result["topic"] == "complete-task"
    assert "otask_task_complete" in result["guide"]["tools"]


async def test_help_fuzzy_match_complete_task() -> None:
    result = await server.otask_help(topic="complete")
    assert result["topic"] == "complete-task"
