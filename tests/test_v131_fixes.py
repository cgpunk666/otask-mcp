"""Regression tests for otask MCP v1.3.1 critical fixes."""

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
from otask_mcp.tools.discovery import HELP_TOPICS


class FakeClient:
    def __init__(self, response: Any = None) -> None:
        self.response = response if response is not None else {"data": []}
        self.requests: list[dict[str, Any]] = []

    def __enter__(self) -> "FakeClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def login(self) -> dict[str, Any]:
        return {"token": "t"}

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        return self.response


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(
            user="user",
            password="pw",
            base_url="https://api.test",
            default_ws_slug="main",
        ),
        "response": {
            "data": [
                {"id": 1, "slug": "task-a", "name": "Simulation task"},
                {"id": 2, "slug": "task-b", "name": "Other work"},
            ],
            "meta": {"total": 2},
        },
    }
    clients: list[FakeClient] = []

    monkeypatch.setattr(server, "_config_factory", lambda: state["config"])
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(FakeClient(response=state["response"])) or clients[-1],
    )
    state["clients"] = clients
    return state


def test_help_getting_started_returns_guide() -> None:
    result = server.otask_help(topic="getting_started")

    assert result["topic"] == "getting_started"
    assert result["guide"] is not None
    assert "ws_slug" in result["guide"]["summary"].lower() or any(
        "ws_slug" in tip for tip in result["guide"]["tips"]
    )
    assert "getting_started" in HELP_TOPICS
    assert "getting_started" in result["available_topics"]


def test_mcp_registry_uses_discovery_help() -> None:
    tool = server.mcp._tool_manager._tools["otask_help"]
    assert tool.fn.__module__ == "otask_mcp.tools.discovery"


def test_payment_create_missing_type_via_call(fake_setup: dict[str, Any]) -> None:
    result = server.otask_call(
        tool_name="otask_payment_create",
        args={"name": "Rent", "date": "2026-05-20", "ws_slug": "main"},
    )

    assert result["ok"] is False
    assert "type is required" in result["error"]
    assert result.get("missing_fields") == ["type"]


def test_payment_create_missing_name_via_call(fake_setup: dict[str, Any]) -> None:
    result = server.otask_call(
        tool_name="otask_payment_create",
        args={"date": "2026-05-20", "type": "expense", "ws_slug": "main"},
    )

    assert result["ok"] is False
    assert result.get("missing_fields") == ["name"]


def test_tasks_list_search_sends_query_params_and_filters_client_side(fake_setup: dict[str, Any]) -> None:
    result = server.otask_tasks_list(search="Simulation")

    assert result["ok"] is True
    req = fake_setup["clients"][-1].requests[0]
    assert req["params"]["query"] == "Simulation"
    assert req["params"]["search"] == "Simulation"
    assert req["params"]["title"] == "Simulation"
    assert result["_meta"]["filtered_client_side"] is True
    items = result["data"]["data"]
    assert len(items) == 1
    assert items[0]["name"] == "Simulation task"


def test_payment_create_requires_type(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_create(name="Rent", date="2026-05-20", type="")

    assert result["ok"] is False
    assert "type is required" in result["error"]
    assert result.get("missing_fields") == ["type"]


def test_payment_create_rejects_invalid_type(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_create(name="Rent", date="2026-05-20", type="refund")

    assert result["ok"] is False
    assert result.get("field") == "type"


def test_task_create_resolves_uuid_project_id(monkeypatch: pytest.MonkeyPatch) -> None:
    projects_response = {
        "data": [
            {"id": 46784, "slug": "d7339fca-afb2-4098-a67c-c96222d69983", "name": "Demo"},
        ]
    }
    create_response = {"id": 99, "slug": "new-task", "name": "Created"}

    class RoutingClient(FakeClient):
        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/panel/projects"):
                return projects_response
            return create_response

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(user="u", password="p", base_url="https://api.test", default_ws_slug="main")
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = server.otask_task_create(
        name="From UUID project",
        project_id="d7339fca-afb2-4098-a67c-c96222d69983",
    )

    assert result["ok"] is True
    create_req = clients[-1].requests[-1]
    assert create_req["path"] == "/api/v1/ws/main/tasks/create"
    assert create_req["json"]["project_id"] == 46784


def test_task_create_accepts_project_slug_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    projects_response = {
        "data": [
            {"id": 12, "slug": "abc123-de45-6789-abcd-ef0123456789", "name": "Alias project"},
        ]
    }
    create_response = {"id": 1, "slug": "task-1", "name": "Created"}

    class RoutingClient(FakeClient):
        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/panel/projects"):
                return projects_response
            return create_response

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(user="u", password="p", base_url="https://api.test", default_ws_slug="main")
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = server.otask_task_create(
        name="Via project_slug",
        project_slug="abc123-de45-6789-abcd-ef0123456789",
    )

    assert result["ok"] is True
    assert clients[-1].requests[-1]["json"]["project_id"] == 12
