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


class FakeClient:
    def __init__(self, response: Any = None, error: OtaskAPIError | None = None, login_response: dict[str, Any] | None = None) -> None:
        self.response = response if response is not None else {"data": [{"id": 1}]}
        self.error = error
        self.login_response = login_response or {"token": "secret-token", "refresh_token": "secret-refresh", "status_join_team": True}
        self.requests: list[dict[str, Any]] = []
        self.login_called = False
        self.closed = False

    def __enter__(self) -> "FakeClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.closed = True

    def login(self) -> dict[str, Any]:
        self.login_called = True
        if self.error:
            raise self.error
        return self.login_response

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if self.error:
            raise self.error
        return self.response


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"config": OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="main")}
    clients: list[FakeClient] = []

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> FakeClient:
        client = FakeClient(response=state.get("response"), error=state.get("error"), login_response=state.get("login_response"))
        clients.append(client)
        state["last_config"] = config
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    state["clients"] = clients
    return state


def last_request(state: dict[str, Any]) -> dict[str, Any]:
    return state["clients"][-1].requests[-1]


def test_auth_status_reports_config_and_redacts_login_tokens(fake_setup: dict[str, Any]) -> None:
    fake_setup["login_response"] = {"token": "do-not-return", "refresh_token": "do-not-return", "status_join_team": True}

    result = server.otask_auth_status()

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/auth/login"
    assert result["data"]["credentials_configured"] is True
    assert result["data"]["authenticated"] is True
    assert result["data"]["login"] == {"status_join_team": True}
    assert "do-not-return" not in repr(result)
    assert fake_setup["clients"][-1].login_called is True


def test_auth_status_missing_credentials_does_not_create_client(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(base_url="https://api.test", default_ws_slug="main")

    result = server.otask_auth_status()

    assert result["ok"] is False
    assert "OTASK_USER" in result["error"]
    assert result["data"]["credentials_configured"] is False
    assert fake_setup["clients"] == []


def test_teams_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_teams_list()

    assert result == {"ok": True, "method": "GET", "endpoint": "/api/v1/teams", "data": {"data": [{"id": 1}]}}
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/teams", "params": None}


def test_projects_list_defaults_workspace_and_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = server.otask_projects_list(query="roadmap", page=2, per_page=None, tag_ids=[1, 2], is_regular=False)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/main/panel/projects"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/main/panel/projects",
        "params": {"query": "roadmap", "is_regular": False, "tag_ids": [1, 2], "page": 2},
    }


def test_projects_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_projects_list(ws_slug="other", sort_field="created_at", sort_type="desc")

    assert result["endpoint"] == "/api/v1/ws/other/panel/projects"
    assert last_request(fake_setup)["params"] == {"sort_field": "created_at", "sort_type": "desc"}


def test_project_get_uses_summary_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_get("proj-1")

    assert result["endpoint"] == "/api/v1/ws/main/projects/proj-1/summary"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/main/projects/proj-1/summary", "params": None}


def test_tasks_list_uses_expected_filters(fake_setup: dict[str, Any]) -> None:
    result = server.otask_tasks_list(project="proj-1", performer=10, tag=None, priority="high", separate_subtasks=True)

    assert result["endpoint"] == "/api/v1/ws/main/tasks"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/main/tasks",
        "params": {"separate_subtasks": True, "project": "proj-1", "performer": 10, "priority": "high"},
    }


def test_task_get_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_get("task-1", ws_slug="custom")

    assert result["endpoint"] == "/api/v1/ws/custom/tasks/task-1"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/custom/tasks/task-1", "params": None}


def test_global_search_requires_query_param_and_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_global_search("needle")

    assert result["endpoint"] == "/api/v1/ws/main/global-search"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/main/global-search",
        "params": {"query": "needle"},
    }


@pytest.mark.parametrize(
    "tool,args",
    [
        (server.otask_projects_list, {}),
        (server.otask_project_get, {"project_slug": "proj-1"}),
        (server.otask_tasks_list, {}),
        (server.otask_task_get, {"task_slug": "task-1"}),
        (server.otask_global_search, {"query": "needle"}),
    ],
)
def test_workspace_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any], tool: Any, args: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = tool(**args)

    assert result["ok"] is False
    assert "ws_slug is required" in result["error"]
    assert result["method"] == "GET"
    assert fake_setup["clients"] == []


def test_api_error_is_returned_with_endpoint_metadata(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=500, method="GET", path="/api/v1/teams", body={"message": "boom"})

    result = server.otask_teams_list()

    assert result == {
        "ok": False,
        "error": "oTask API request failed",
        "status_code": 500,
        "method": "GET",
        "path": "/api/v1/teams",
        "body": {"message": "boom"},
        "endpoint": "/api/v1/teams",
    }
