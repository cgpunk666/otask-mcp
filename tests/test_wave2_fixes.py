"""Unit tests for Wave 2 fixes: task_id, status shorthand, tasks_list search."""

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
from otask_mcp.config import OtaskConfig


class FakeClient:
    def __init__(self, response: Any = None) -> None:
        self.response = response if response is not None else {"data": {"id": 1, "slug": "task-1"}}
        self.requests: list[dict[str, Any]] = []

    def __enter__(self) -> FakeClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    async def login(self) -> dict[str, Any]:
        return {"token": "t"}

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        return self.response


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(
            user="user",
            password="pw",
            base_url="https://api.test",
            default_ws_slug="00000000-0000-0000-0000-000000000001",
        ),
        "response": {"data": {"id": 42, "slug": "task-42", "name": "Task"}},
    }
    clients: list[FakeClient] = []

    monkeypatch.setattr(server, "_config_factory", lambda: state["config"])
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: FakeClient(response=state["response"]),
    )

    def client_factory() -> FakeClient:
        client = FakeClient(response=state["response"])
        clients.append(client)
        return client

    monkeypatch.setattr(server, "_client_factory", lambda config=None: client_factory())
    state["clients"] = clients
    return state


async def test_tasks_list_maps_search_to_query(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": [
            {"id": 1, "slug": "task-a", "name": "urgent bug fix"},
            {"id": 2, "slug": "task-b", "name": "other"},
        ],
        "meta": {"total": 2},
    }
    result = await server.otask_tasks_list(search="urgent bug")

    assert result["ok"] is True
    req = fake_setup["clients"][-1].requests[0]
    assert req["params"]["query"] == "urgent bug"
    assert req["params"]["search"] == "urgent bug"
    assert req["params"]["title"] == "urgent bug"
    assert result["_meta"]["filtered_client_side"] is True
    assert len(result["data"]["data"]) == 1


async def test_task_tree_accepts_task_id(monkeypatch: pytest.MonkeyPatch) -> None:
    list_response = {
        "tasks": [{"id": 99, "slug": "resolved-slug", "name": "Root"}],
        "meta": {"last_page": 1},
    }
    root_response = {"id": 99, "slug": "resolved-slug", "name": "Root"}

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/tasks") and method == "GET":
                return list_response
            return root_response

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(user="u", password="p", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )
    result = await server.otask_task_tree(task_id=99, depth=1)

    assert result["ok"] is True
    paths = [req["path"] for req in clients[-1].requests]
    assert "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/resolved-slug" in paths
    assert "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/99" not in paths


async def test_task_patch_accepts_task_id(monkeypatch: pytest.MonkeyPatch) -> None:
    list_response = {
        "tasks": [{"id": 5, "slug": "task-5", "name": "Original"}],
        "meta": {"last_page": 1},
    }
    task_response = {
        "id": 5,
        "slug": "task-5",
        "name": "Original",
        "performers": [],
    }

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/tasks") and method == "GET":
                return list_response
            return task_response

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(user="u", password="p", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )
    result = await server.otask_task_patch(task_id=5, name="Renamed")

    assert result["ok"] is True
    paths = [req["path"] for req in clients[-1].requests]
    assert "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-5" in paths
    assert "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/5" not in paths
    assert "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-5/update" in paths


async def test_task_patch_status_done_resolves_board_column(monkeypatch: pytest.MonkeyPatch) -> None:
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
            if path.endswith("/boards"):
                return responses["boards"]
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
    assert result["_meta"]["status"] == "done"
    assert result["_meta"]["resolved_board_column_id"] == 102
    update_req = clients[-1].requests[-1]
    assert update_req["path"].endswith("/update")
    assert update_req["json"]["board_column_id"] == 102
