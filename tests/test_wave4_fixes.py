"""Unit tests for Wave 4 live-verification fixes."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from otask_mcp.tools._envelopes import (
    build_task_reminder_body,
    build_task_reminder_body_variants,
    looks_like_task_uuid,
)


class FakeClient:
    def __init__(self, responses: list[Any] | None = None, error: Exception | None = None) -> None:
        self.responses = list(responses or [{"days": []}])
        self.error = error
        self.requests: list[dict[str, Any]] = []

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if self.error is not None:
            raise self.error
        if self.responses:
            return self.responses.pop(0)
        return {}


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(
            user="user",
            password="pw",
            base_url="https://api.test",
            default_ws_slug="00000000-0000-0000-0000-000000000001",
        ),
        "responses": [{"days": []}],
        "error": None,
    }
    clients: list[FakeClient] = []

    monkeypatch.setattr(server, "_config_factory", lambda: state["config"])

    def client_factory(config: OtaskConfig | None = None) -> FakeClient:
        client = FakeClient(responses=list(state["responses"]), error=state["error"])
        clients.append(client)
        return client

    monkeypatch.setattr(server, "_client_factory", client_factory)
    state["clients"] = clients
    return state


def test_build_task_reminder_body_splits_iso_datetime() -> None:
    assert build_task_reminder_body("2026-06-01T10:00:00") == {
        "date": "2026-06-01",
        "time": "10:00",
    }


def test_build_task_reminder_body_variants_include_dmy() -> None:
    variants = build_task_reminder_body_variants("2026-06-01T10:00:00")
    assert variants["iso"] == {"date": "2026-06-01", "time": "10:00"}
    assert variants["dmy"] == {"date": "01.06.2026", "time": "10:00"}


def test_looks_like_task_uuid() -> None:
    assert looks_like_task_uuid("56807001-f6a8-4321-86f4-f2d7bdbc5d45") is True
    assert looks_like_task_uuid("598773") is False


async def test_task_calendar_falls_back_to_month_calendar(monkeypatch: pytest.MonkeyPatch) -> None:
    calendar_error = OtaskAPIError(
        status_code=404,
        method="GET",
        path="/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/calendar",
        message="not found",
    )
    month_response = {"days": [{"date": "2026-05-01"}]}

    class CalendarClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/tasks/calendar"):
                raise calendar_error
            if path.endswith("/tasks/month-calendar"):
                return month_response
            return {}

    clients: list[CalendarClient] = []
    cfg = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(CalendarClient()) or clients[-1],
    )

    result = await server.otask_task_calendar(date_from="2026-05-19", date_to="2026-05-25")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/month-calendar"
    assert result["_meta"]["fallback"] == "month_calendar"
    assert result["_meta"]["month"] == "2026-05"
    requests = clients[-1].requests
    assert requests[0]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/calendar"
    assert requests[1]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/month-calendar"
    assert requests[1]["params"] == {"month": "2026-05"}


async def test_task_patch_status_done_uses_project_board_when_workspace_board_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses: dict[str, Any] = {
        "list": {
            "tasks": [{"id": 7, "slug": "task-7", "name": "Do me"}],
            "meta": {"last_page": 1},
        },
        "task": {
            "id": 7,
            "slug": "task-7",
            "name": "Do me",
            "board_id": 10,
            "board_column_id": 101,
            "performers": [],
            "project": {"slug": "proj-1", "id": 1},
        },
        "boards_empty": {"boards": [{"id": 10, "columns": []}]},
        "project_boards": {
            "boards": [
                {
                    "id": 10,
                    "columns": [
                        {"id": 101, "name": "Todo"},
                        {"id": 102, "name": "Done", "is_final": True},
                    ],
                }
            ]
        },
    }

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/tasks") and method == "GET":
                return responses["list"]
            if path.endswith("/boards") and "/projects/" not in path:
                return responses["boards_empty"]
            if path.endswith("/projects/proj-1/boards"):
                return responses["project_boards"]
            if path.endswith("/update"):
                return responses["task"]
            return responses["task"]

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(user="u", password="p", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = await server.otask_task_patch(task_slug="task-7", status="done")

    assert result["ok"] is True
    assert result["_meta"]["resolved_board_column_id"] == 102


async def test_task_patch_status_done_prefers_completed_column_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses: dict[str, Any] = {
        "task": {
            "id": 7,
            "slug": "task-7",
            "name": "Do me",
            "board_id": 10,
            "board_column_id": 101,
            "performers": [],
        },
        "boards": {
            "boards": [
                {
                    "id": 10,
                    "columns": [
                        {"id": 101, "name": "В работе", "type": "in_progress"},
                        {"id": 300613, "name": "Завершено", "type": "completed"},
                    ],
                }
            ]
        },
    }

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/boards"):
                return responses["boards"]
            if path.endswith("/update"):
                return responses["task"]
            return responses["task"]

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(user="u", password="p", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = await server.otask_task_patch(task_slug="task-7", status="done")

    assert result["ok"] is True
    assert result["_meta"]["resolved_board_column_id"] == 300613
    assert clients[-1].requests[-1]["json"]["board_column_id"] == 300613


async def test_task_patch_status_done_uses_calendar_status_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses: dict[str, Any] = {
        "task": {
            "id": 7,
            "slug": "task-7",
            "name": "Do me",
            "board_id": 58622,
            "board_column_id": 300614,
            "project": {"slug": "proj-1"},
            "performers": [],
        },
        "calendar": {
            "success": True,
            "data": {
                "options": {
                    "statuses": [
                        {
                            "id": 300594,
                            "name": "Сделать",
                            "type": "new",
                            "ids": [300594, 300614],
                        },
                        {
                            "id": 300613,
                            "name": "Завершено",
                            "type": "completed",
                            "ids": [300613],
                        },
                    ]
                }
            },
        },
    }

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/boards"):
                raise OtaskAPIError(status_code=404, method=method, path=path, message="not found")
            if path.endswith("/projects/proj-1/boards"):
                raise OtaskAPIError(status_code=404, method=method, path=path, message="not found")
            if path.endswith("/month-calendar"):
                return responses["calendar"]
            if path.endswith("/update"):
                return responses["task"]
            return responses["task"]

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(user="u", password="p", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = await server.otask_task_patch(task_slug="task-7", status="done")

    assert result["ok"] is True
    assert result["_meta"]["resolved_board_column_id"] == 300613
    calendar_calls = [req for req in clients[-1].requests if req["path"].endswith("/month-calendar")]
    assert calendar_calls
