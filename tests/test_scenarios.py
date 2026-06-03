"""Tests for scenario facade tools (scenarios.py)."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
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
    """Record requests and return canned or sequenced responses."""

    def __init__(
        self,
        response: Any = None,
        error: OtaskAPIError | None = None,
        login_response: dict[str, Any] | None = None,
    ) -> None:
        self._response = response if response is not None else {"data": []}
        self._error = error
        self._login_response = login_response or {
            "token": "secret-token",
            "refresh_token": "secret-refresh",
            "status_join_team": True,
        }
        self.requests: list[dict[str, Any]] = []
        self.login_called = False
        self.closed = False

    async def login(self) -> dict[str, Any]:
        self.login_called = True
        if self._error:
            raise self._error
        return self._login_response

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        self.requests.append(
            {"method": method, "path": path, "params": params, **kwargs}
        )
        if self._error:
            raise self._error
        return self._response


@pytest.fixture()
def setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(
            user="user",
            password="pw",
            base_url="https://api.test",
            default_ws_slug="00000000-0000-0000-0000-000000000001",
        ),
    }
    clients: list[FakeClient] = []

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> FakeClient:
        client = FakeClient(
            response=state.get("response"),
            error=state.get("error"),
            login_response=state.get("login_response"),
        )
        clients.append(client)
        state["last_config"] = config
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    state["clients"] = clients
    return state


def _sample_tasks() -> list[dict[str, Any]]:
    """Return a realistic sample task list."""
    now = datetime.now(UTC)
    return [
        {
            "id": 1,
            "slug": "task-1",
            "name": "Fix login bug",
            "end_at": (now - timedelta(days=2)).isoformat(),
            "localtz_end_at": (now - timedelta(days=2)).isoformat(),
            "performers": [{"id": 100, "name": "Alice"}],
            "project": {"id": 10, "name": "Web App"},
            "priority": {"id": 3, "name": "High"},
            "status": {"id": 1, "name": "In Progress"},
            "created_at": (now - timedelta(days=30)).isoformat(),
            "updated_at": (now - timedelta(hours=1)).isoformat(),
            "description": "Users cannot log in with SSO",
        },
        {
            "id": 2,
            "slug": "task-2",
            "name": "Update user documentation",
            "end_at": (now + timedelta(days=2)).isoformat(),
            "localtz_end_at": (now + timedelta(days=2)).isoformat(),
            "performers": [{"id": 200, "name": "Bob"}],
            "project": {"id": 10, "name": "Web App"},
            "priority": {"id": 2, "name": "Medium"},
            "status": {"id": 2, "name": "Review"},
            "created_at": (now - timedelta(days=14)).isoformat(),
            "updated_at": (now - timedelta(days=14)).isoformat(),
            "description": "Need to write user docs for v2",
        },
        {
            "id": 3,
            "slug": "task-3",
            "name": "Deploy frontend hotfix",
            "end_at": None,
            "performers": [],
            "project": {"id": 11, "name": "Infra"},
            "priority": {"id": 4, "name": "Critical"},
            "status": {"id": 3, "name": "Blocked"},
            "created_at": (now - timedelta(days=5)).isoformat(),
            "updated_at": (now - timedelta(hours=5)).isoformat(),
            "description": "Deploy is stuck on CI pipeline",
        },
        {
            "id": 4,
            "slug": "task-4",
            "name": "Code review for PR #42",
            "end_at": (now + timedelta(days=1)).isoformat(),
            "localtz_end_at": (now + timedelta(days=1)).isoformat(),
            "performers": [{"id": 100, "name": "Alice"}],
            "project": {"id": 10, "name": "Web App"},
            "priority": {"id": 2, "name": "Medium"},
            "status": {"id": 4, "name": "In Review"},
            "created_at": (now - timedelta(days=3)).isoformat(),
            "updated_at": (now - timedelta(hours=2)).isoformat(),
            "description": "",
        },
        {
            "id": 5,
            "slug": "task-5",
            "name": "Archive old tasks",
            "end_at": (now + timedelta(days=7)).isoformat(),
            "localtz_end_at": None,
            "performers": [{"id": 200, "name": "Bob"}],
            "project": {"id": 11, "name": "Infra"},
            "priority": {"id": 1, "name": "Low"},
            "status": {"id": 1, "name": "In Progress"},
            "created_at": (now - timedelta(days=60)).isoformat(),
            "updated_at": (now - timedelta(days=30)).isoformat(),
            "description": "",
        },
    ]


def _sample_members() -> list[dict[str, Any]]:
    return [
        {"user_id": 100, "id": 100, "name": "Alice", "email": "alice@example.com", "slug": "alice"},
        {"user_id": 200, "id": 200, "name": "Bob", "email": "bob@example.com", "slug": "bob"},
    ]


def _sample_projects() -> list[dict[str, Any]]:
    return [
        {"id": 10, "slug": "web-app", "name": "Web App", "status": "active"},
        {"id": 11, "slug": "infra", "name": "Infra", "status": "active"},
    ]


# ── Tests: otask_task_resolve ─────────────────────────────────────────────


async def test_task_resolve_returns_ranked_candidates(setup: dict[str, Any]) -> None:
    setup["response"] = {"data": {"tasks": _sample_tasks()}}

    result = await server.otask_task_resolve(query="login")

    assert result["ok"] is True
    data = result["data"]
    assert data["query"] == "login"
    assert data["count"] >= 1
    assert data["count"] <= 10
    assert len(data["candidates"]) == data["count"]
    # "Fix login bug" should rank highest for "login"
    assert any("login" in c.get("title", "").casefold() for c in data["candidates"])

    # Verify endpoint
    req = setup["clients"][-1].requests[-1]
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks"
    assert req["params"]["search"] == "login"


async def test_task_resolve_respects_max_candidates(setup: dict[str, Any]) -> None:
    setup["response"] = {"data": {"tasks": _sample_tasks()}}

    result = await server.otask_task_resolve(query="task", max_candidates=3)

    assert result["ok"] is True
    assert result["data"]["count"] == 3


async def test_task_resolve_rejects_empty_query(setup: dict[str, Any]) -> None:
    result = await server.otask_task_resolve(query="   ")

    assert result["ok"] is False
    assert "query" in result["error"].casefold()


async def test_task_resolve_scopes_by_project_and_performer(setup: dict[str, Any]) -> None:
    setup["response"] = {"data": {"tasks": _sample_tasks()}}

    result = await server.otask_task_resolve(query="fix", project="10", performer=100)

    assert result["ok"] is True
    req = setup["clients"][-1].requests[-1]
    assert req["params"]["project"] == "10"
    assert req["params"]["performer"] == 100


async def test_task_resolve_handles_api_error(setup: dict[str, Any]) -> None:
    setup["error"] = OtaskAPIError(
        status_code=500, method="GET", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks", message="Server error"
    )

    result = await server.otask_task_resolve(query="test")

    assert result["ok"] is False
    assert "Server error" in result["error"]


# ── Tests: otask_project_health ───────────────────────────────────────────


async def test_project_health_returns_snapshot(setup: dict[str, Any]) -> None:
    setup["response"] = {
        "data": {"tasks": _sample_tasks(), "projects": _sample_projects()}
    }

    result = await server.otask_project_health(project="10")

    assert result["ok"] is True
    data = result["data"]
    assert "project" in data
    assert "tasks" in data
    assert "deadlines" in data
    assert "member_load" in data

    # Verify health indicators
    tasks_section = data["tasks"]
    assert tasks_section["total"] >= 1
    # Task-1 has end_at in the past → overdue >= 1
    assert tasks_section["overdue"] >= 1
    # Task-2 status is "Review" → in_review count
    assert tasks_section["in_review"] >= 1
    # Task-3 status is "Blocked" → blocked count
    assert tasks_section["blocked"] >= 1


async def test_project_health_rejects_missing_project(setup: dict[str, Any]) -> None:
    result = await server.otask_project_health(project="   ")

    assert result["ok"] is False
    assert "project" in result["error"].casefold()


async def test_project_health_handles_api_error(setup: dict[str, Any]) -> None:
    setup["error"] = OtaskAPIError(
        status_code=404, method="GET", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks", message="Not found"
    )

    result = await server.otask_project_health(project="10")

    assert result["ok"] is False


# ── Tests: otask_workload ─────────────────────────────────────────────────


async def test_workload_resolves_member_by_name(setup: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    members_resp = {"data": {"members": _sample_members()}}
    tasks_resp = {"data": {"tasks": _sample_tasks()}}

    calls: list[str] = []

    class SeqClient:
        def __init__(self, config=None):
            self.login_called = False
            self.token = "tok"

        async def login(self):
            self.login_called = True
            return {"token": "tok", "refresh_token": "rt", "status_join_team": True}

        async def request(self, method, path, **kwargs):
            calls.append(path)
            if "/members" in path:
                return members_resp
            return tasks_resp

    monkeypatch.setattr(server, "_client_factory", SeqClient)
    server._reset_shared_client()

    result = await server.otask_workload(member_or_team="Alice")

    assert result["ok"] is True
    data = result["data"]
    assert data["member"]["name"] == "Alice"
    assert data["member"]["email"] == "alice@example.com"
    assert "summary" in data
    assert "by_project" in data
    assert any("/members" in c for c in calls)
    assert any("/tasks" in c for c in calls)
    server._reset_shared_client()


async def test_workload_resolves_member_by_id(setup: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    members_resp = {"data": {"members": _sample_members()}}
    tasks_resp = {"data": {"tasks": _sample_tasks()}}

    calls: list[str] = []

    class MemberClient:
        def __init__(self, config=None):
            self.token = "tok"
            self.login_called = False

        async def login(self):
            self.login_called = True
            return {"token": "tok", "refresh_token": "rt", "status_join_team": True}

        async def request(self, method, path, **kwargs):
            calls.append(path)
            if "/members" in path:
                return members_resp
            return tasks_resp

    monkeypatch.setattr(server, "_client_factory", MemberClient)
    server._reset_shared_client()

    result = await server.otask_workload(member_or_team="200")

    assert result["ok"] is True
    assert result["data"]["member"]["name"] == "Bob"
    assert any("/members" in c for c in calls)
    assert any("/tasks" in c for c in calls)
    server._reset_shared_client()


async def test_workload_member_not_found(setup: dict[str, Any]) -> None:
    setup["response"] = {"data": {"members": _sample_members()}}

    result = await server.otask_workload(member_or_team="UnknownPerson")

    assert result["ok"] is False
    assert "not found" in result["error"].casefold()


# ── Tests: otask_changes_since ─────────────────────────────────────────────


async def test_changes_since_returns_changelog(setup: dict[str, Any]) -> None:
    setup["response"] = {"data": {"tasks": _sample_tasks()}}

    result = await server.otask_changes_since(since="1d")

    assert result["ok"] is True
    data = result["data"]
    assert "summary" in data
    assert "created" in data
    assert "updated" in data
    assert "completed" in data
    assert data["summary"]["total_scanned"] > 0


async def test_changes_since_rejects_invalid_time(setup: dict[str, Any]) -> None:
    result = await server.otask_changes_since(since="invalid")

    assert result["ok"] is False
    assert "since" in result["error"].casefold()


async def test_changes_since_scopes_by_project(setup: dict[str, Any]) -> None:
    setup["response"] = {"data": {"tasks": _sample_tasks()}}

    result = await server.otask_changes_since(since="7d", project="10")

    assert result["ok"] is True
    req = setup["clients"][-1].requests[-1]
    assert req["params"]["project"] == "10"


async def test_changes_since_handles_api_error(setup: dict[str, Any]) -> None:
    setup["error"] = OtaskAPIError(
        status_code=502, method="GET", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks", message="Gateway error"
    )

    result = await server.otask_changes_since(since="1d")

    assert result["ok"] is False
    assert "Gateway error" in result["error"]


# ── Tests: otask_review_queue ─────────────────────────────────────────────


async def test_review_queue_returns_grouped_sections(setup: dict[str, Any]) -> None:
    setup["response"] = {"data": {"tasks": _sample_tasks()}}

    result = await server.otask_review_queue()

    assert result["ok"] is True
    data = result["data"]
    for section in ("overdue", "unassigned", "blocked", "in_review", "stale_14d"):
        assert section in data
        assert "count" in data[section]
        assert "items" in data[section]

    # Task-3 is Blocked and has no performers → unassigned
    assert data["blocked"]["count"] >= 1
    assert data["unassigned"]["count"] >= 1


async def test_review_queue_scopes_by_project(setup: dict[str, Any]) -> None:
    setup["response"] = {"data": {"tasks": _sample_tasks()}}

    result = await server.otask_review_queue(project="11")

    assert result["ok"] is True
    req = setup["clients"][-1].requests[-1]
    assert req["params"]["project"] == "11"


async def test_review_queue_handles_api_error(setup: dict[str, Any]) -> None:
    setup["error"] = OtaskAPIError(
        status_code=503, method="GET", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks", message="Service unavailable"
    )

    result = await server.otask_review_queue()

    assert result["ok"] is False
    assert "Service unavailable" in result["error"]


# ── Tests: missing ws_slug ────────────────────────────────────────────────


async def test_resolve_missing_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    config = OtaskConfig(
        user="user",
        password="pw",
        base_url="https://api.test",
        default_ws_slug="",  # no default
    )
    monkeypatch.setattr(server, "_config_factory", lambda: config)

    result = await server.otask_task_resolve(query="test")

    assert result["ok"] is False
    assert "ws_slug" in result["error"]


async def test_health_missing_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    config = OtaskConfig(
        user="user",
        password="pw",
        base_url="https://api.test",
        default_ws_slug="",
    )
    monkeypatch.setattr(server, "_config_factory", lambda: config)

    result = await server.otask_project_health(project="10")

    assert result["ok"] is False
    assert "ws_slug" in result["error"]
