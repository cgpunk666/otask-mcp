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

    def __enter__(self) -> FakeClient:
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
    state: dict[str, Any] = {"config": OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")}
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
    fake_setup["config"] = OtaskConfig(base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")

    result = server.otask_auth_status()

    assert result["ok"] is False
    assert "OTASK_USER" in result["error"]
    assert result["data"]["credentials_configured"] is False
    assert fake_setup["clients"] == []


def test_teams_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_teams_list()

    assert result == {"ok": True, "method": "GET", "endpoint": "/api/v1/teams", "data": {"data": [{"id": 1}]}}
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/teams", "params": None}


def test_default_client_is_shared_and_reuses_token(monkeypatch: pytest.MonkeyPatch) -> None:
    class CountingAuthClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.config = config
            self.token: str | None = None
            self.login_count = 0
            self.close_count = 0
            self.requests: list[dict[str, Any]] = []

        def login(self) -> dict[str, Any]:
            self.login_count += 1
            self.token = "shared-token"
            return {"token": self.token}

        def request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            if not self.token:
                self.login()
            self.requests.append({"method": method, "path": path, **kwargs})
            return {"ok": True}

        def close(self) -> None:
            self.close_count += 1

    created: list[CountingAuthClient] = []
    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")

    def config_factory() -> OtaskConfig:
        return config

    def shared_factory(factory_config: OtaskConfig | None = None) -> CountingAuthClient:
        client = CountingAuthClient(factory_config)
        created.append(client)
        return client

    server._reset_shared_client()
    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", shared_factory)
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", shared_factory)

    assert server.otask_teams_list()["ok"] is True
    assert server.otask_projects_list()["ok"] is True

    assert len(created) == 1
    assert created[0].login_count == 1
    assert [request["path"] for request in created[0].requests] == ["/api/v1/teams", "/api/v1/ws/00000000-0000-0000-0000-000000000001/panel/projects"]
    server._reset_shared_client()
    assert created[0].close_count == 1


def test_auth_status_reuses_existing_shared_token(monkeypatch: pytest.MonkeyPatch) -> None:
    class TokenClient:
        token = "already-authenticated"

        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.config = config
            self.login_count = 0

        def login(self) -> dict[str, Any]:
            self.login_count += 1
            return {"token": "new-token"}

        def close(self) -> None:
            return None

    created: list[TokenClient] = []
    config = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    def config_factory() -> OtaskConfig:
        return config

    def shared_factory(factory_config: OtaskConfig | None = None) -> TokenClient:
        client = TokenClient(factory_config)
        created.append(client)
        return client

    server._reset_shared_client()
    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", shared_factory)
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", shared_factory)

    result = server.otask_auth_status()

    assert result["ok"] is True
    assert result["data"]["authenticated"] is True
    assert result["data"]["token_reused"] is True
    assert created[0].login_count == 0
    assert "already-authenticated" not in repr(result)
    server._reset_shared_client()


def test_projects_list_defaults_workspace_and_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = server.otask_projects_list(query="roadmap", page=2, per_page=None, tag_ids=[1, 2], is_regular=False)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/panel/projects"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/panel/projects",
        "params": {"query": "roadmap", "is_regular": False, "tag_ids": [1, 2], "page": 2},
    }


def test_projects_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_projects_list(ws_slug="00000000-0000-0000-0000-000000000002", sort_field="created_at", sort_type="desc")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/panel/projects"
    assert last_request(fake_setup)["params"] == {"sort_field": "created_at", "sort_type": "desc"}


def test_project_get_uses_summary_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_get("proj-1")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/summary"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/summary", "params": None}


def test_project_boards_list_uses_catalog_endpoint(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "boards": [{"id": 10, "slug": "kanban", "name": "Kanban", "position": 1, "columns": []}],
        },
    }
    result = server.otask_project_boards_list("proj-1")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards", "params": None}


def test_project_boards_compact_list_extracts_embedded_columns(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "boards": [
                {
                    "id": 10,
                    "slug": "kanban",
                    "name": "Kanban",
                    "position": 1,
                    "columns": [
                        {"id": 101, "name": "Backlog", "position": 1},
                        {"task_column_id": 102, "title": "Done", "sort": 2},
                    ],
                }
            ],
            "meta": {"total": 1},
        }
    }

    result = server.otask_project_boards_compact_list("proj-1", include_raw=True)

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards"
    assert result["data"]["count"] == 1
    assert result["data"]["items"] == [
        {
            "id": 10,
            "slug": "kanban",
            "name": "Kanban",
            "position": 1,
            "columns": [
                {"id": 101, "slug": None, "name": "Backlog", "position": 1},
                {"id": 102, "slug": None, "name": "Done", "position": 2},
            ],
        }
    ]
    assert result["data"]["raw"] == fake_setup["response"]


def test_project_board_tasks_list_uses_catalog_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_board_tasks_list("proj-1", "kanban")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban", "params": None}


def test_project_board_tasks_list_can_return_compact_filtered_items(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "A", "performers": [{"id": 10977, "full_name": "Andrey"}]},
                {"id": 2, "slug": "b", "name": "B", "performers": [{"id": 55, "full_name": "Other"}]},
            ]
        }
    }

    result = server.otask_project_board_tasks_list("proj-1", "kanban", performer=10977, strict_performer=True)

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert [x["slug"] for x in result["data"]["items"]] == ["a"]
    assert result["filters"] == {"performer": 10977, "strict_performer": True}


def test_board_snapshot_baseline_returns_bounded_items(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 3, "slug": "c", "name": "Task C", "column_name": "Review"},
                {"id": 1, "slug": "a", "name": "Task A", "column_name": "Backlog"},
                {"id": 2, "slug": "b", "name": "Task B", "column_name": "Backlog"},
            ]
        }
    }

    result = server.otask_board_snapshot("proj-1", "kanban", group_by_column=False, max_items=2)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban"
    assert result["data"]["count"] == 2
    assert result["data"]["total_before_limit"] == 3
    assert result["data"]["truncated"] is True
    assert [item["slug"] for item in result["data"]["items"]] == ["a", "b"]


def test_board_snapshot_groups_items_by_column(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "Task A", "column_name": "Backlog"},
                {"id": 2, "slug": "b", "name": "Task B", "column_name": "Review"},
                {"id": 3, "slug": "c", "name": "Task C", "column_name": "Backlog"},
            ]
        }
    }

    result = server.otask_board_snapshot("proj-1", "kanban")

    assert result["ok"] is True
    assert [bucket["column_key"] for bucket in result["data"]["columns"]] == ["name:Backlog", "name:Review"]
    assert [bucket["count"] for bucket in result["data"]["columns"]] == [2, 1]
    assert [[item["slug"] for item in bucket["items"]] for bucket in result["data"]["columns"]] == [["a", "c"], ["b"]]


def test_board_snapshot_strict_performer_filters_items(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "Mine", "performers": [{"id": 10977, "full_name": "Andrey"}]},
                {"id": 2, "slug": "b", "name": "Other", "performers": [{"id": 55, "full_name": "Other"}]},
            ]
        }
    }

    result = server.otask_board_snapshot("proj-1", "kanban", performer=10977, strict_performer=True, group_by_column=False)

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert [item["slug"] for item in result["data"]["items"]] == ["a"]
    assert result["data"]["filters"] == {"performer": 10977, "strict_performer": True, "group_by_column": False}


def test_tasks_list_uses_expected_filters(fake_setup: dict[str, Any]) -> None:
    result = server.otask_tasks_list(
        project="proj-1",
        performer=10,
        tag=None,
        priority="high",
        separate_subtasks=True,
        per_page=50,
        status_id="active",
        end_at_from="2026-05-20",
        end_at_to="2026-05-20",
        start_at_from="2026-05-19",
        start_at_to="2026-05-21",
        created_at_from="2026-05-01",
        created_at_to="2026-05-31",
    )

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks",
        "params": {
            "separate_subtasks": True,
            "project": "proj-1",
            "filter[project]": "proj-1",
            "performer": 10,
            "priority": "high",
            "per_page": 50,
            "status_id": "active",
            "end_at_from": "2026-05-20",
            "end_at_to": "2026-05-20",
            "start_at_from": "2026-05-19",
            "start_at_to": "2026-05-21",
            "created_at_from": "2026-05-01",
            "created_at_to": "2026-05-31",
        },
    }


def test_tasks_list_accepts_limit_and_page_aliases(fake_setup: dict[str, Any]) -> None:
    result = server.otask_tasks_list(limit=5, page=2)

    assert result["ok"] is True
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks",
        "params": {"page": 2, "per_page": 5},
    }


def test_tasks_compact_list_accepts_limit_and_page_aliases(fake_setup: dict[str, Any]) -> None:
    result = server.otask_tasks_compact_list(limit=5, page=2)

    assert result["ok"] is True
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks",
        "params": {"page": 2, "per_page": 5},
    }


def test_tasks_compact_list_extracts_nested_tasks_and_preserves_cyrillic(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "success": True,
        "data": {
            "tasks": [
                {
                    "id": 7,
                    "slug": "task-7",
                    "name": "Созвон с Игорем",
                    "end_at": "2026-05-20T12:00:00Z",
                    "localtz_end_at": "2026-05-20T15:00:00+03:00",
                    "status": {"id": 2, "name": "В работе"},
                    "performers": [{"id": 10117, "full_name": "Игорь Кулешов"}],
                    "project": {"id": 3, "name": "Argument"},
                    "priority": {"id": 1, "name": "Высокий"},
                }
            ],
            "meta": {"current_page": 1, "total": 1},
        },
    }

    result = server.otask_tasks_compact_list(performer=10117, date_from="2026-05-20", date_to="2026-05-20", per_page=25)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks"
    assert result["params"] == {"per_page": 25, "performer": 10117, "end_at_from": "2026-05-20", "end_at_to": "2026-05-20"}
    assert result["data"]["count"] == 1
    assert result["data"]["items"] == [
        {
            "id": 7,
            "slug": "task-7",
            "title": "Созвон с Игорем",
            "end_at": "2026-05-20T12:00:00Z",
            "localtz_end_at": "2026-05-20T15:00:00+03:00",
            "status": {"id": 2, "name": "В работе"},
            "column": None,
            "column_name": None,
            "status_name": "В работе",
            "performers": [{"id": 10117, "name": "Игорь Кулешов"}],
            "project": {"id": 3, "name": "Argument"},
            "priority": {"id": 1, "name": "Высокий"},
            "url": None,
        }
    ]
    assert result["data"]["pagination"] == {"page": 1, "total": 1, "fetched_pages": 1}
    assert "????" not in repr(result)
    assert "raw" not in result["data"]
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks",
        "params": {"per_page": 25, "performer": 10117, "end_at_from": "2026-05-20", "end_at_to": "2026-05-20"},
    }


def test_tasks_compact_list_can_include_raw_response(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"data": [{"id": 1, "title": "Raw task"}], "links": {"next": None}}

    result = server.otask_tasks_compact_list(include_raw=True)

    assert result["data"]["count"] == 1
    assert result["data"]["items"][0]["title"] == "Raw task"
    assert result["data"]["items"][0]["column_name"] is None
    assert result["data"]["items"][0]["status_name"] is None
    assert result["data"]["raw"] == fake_setup["response"]
    assert result["data"]["meta"] == {"links": {"next": None}}
    assert result["data"]["pagination"] == {"has_more": False, "fetched_pages": 1}


def test_tasks_compact_list_strict_performer_filters_out_non_assignee(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "Mine", "performers": [{"id": 10977, "full_name": "Andrey"}]},
                {"id": 2, "slug": "b", "name": "Not mine", "performers": [{"id": 101, "full_name": "Other"}]},
            ]
        }
    }

    result = server.otask_tasks_compact_list(performer=10977, strict_performer=True)

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert [x["slug"] for x in result["data"]["items"]] == ["a"]


def test_tasks_for_member_resolves_string_performer_and_returns_compact_items(monkeypatch: pytest.MonkeyPatch) -> None:
    server._reset_shared_client()
    responses = [
        {"data": {"members": [{"id": 10117, "name": "Alice", "email": "alice@example.com", "slug": "alice"}]}},
        {
            "data": {
                "tasks": [
                    {
                        "id": 7,
                        "slug": "task-7",
                        "name": "Call",
                        "performers": [{"id": 10117, "full_name": "Alice"}],
                        "project": {"id": 3, "name": "Argument"},
                        "column": {"id": 2, "name": "In progress"},
                    }
                ],
                "meta": {"total": 1},
            }
        },
    ]

    class SequenceClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.calls: list[dict[str, Any]] = []

        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.calls.append({"method": method, "path": path, "params": params, **kwargs})
            return responses[len(self.calls) - 1]

        def close(self) -> None:
            return None

    created: list[SequenceClient] = []

    def client_factory(config: OtaskConfig | None = None) -> SequenceClient:
        client = SequenceClient(config)
        created.append(client)
        return client

    monkeypatch.setattr(server, "OtaskClient", SequenceClient)
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", client_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    monkeypatch.setenv("OTASK_DEFAULT_WS_SLUG", "00000000-0000-0000-0000-000000000001")

    tasks_for_member = server.otask_tasks_for_member
    result = tasks_for_member(performer="alice@example.com", open_only=True, max_items=5)

    assert result["ok"] is True
    assert result["filters"]["performer"] == 10117
    assert result["member_resolution"]["email"] == "alice@example.com"
    assert result["data"]["count"] == 1
    assert result["data"]["aggregates"] == {"by_project": {"Argument": 1}, "by_column": {"In progress": 1}}
    assert created[0].calls[0]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members"
    assert created[0].calls[1]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks"
    assert created[0].calls[1]["params"]["status_id"] == "active"
    server._reset_shared_client()


def test_tasks_for_member_strict_performer_filters_tasks(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "Mine", "performers": [{"id": 10977, "full_name": "Andrey"}]},
                {"id": 2, "slug": "b", "name": "Not mine", "performers": [{"id": 101, "full_name": "Other"}]},
            ]
        }
    }

    tasks_for_member = server.otask_tasks_for_member
    result = tasks_for_member(performer=10977)

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert [x["slug"] for x in result["data"]["items"]] == ["a"]


def test_tasks_for_member_prefers_project_board_scoping(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 5, "slug": "board-task", "name": "Board task", "performers": [{"id": 42, "full_name": "M"}]}
            ]
        }
    }

    tasks_for_member = server.otask_tasks_for_member
    result = tasks_for_member(performer=42, project="proj-1", board="kanban", include_subtasks=True, open_only=True)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban"
    assert last_request(fake_setup)["params"] == {"performer": 42, "separate_subtasks": True, "status_id": "active"}


def test_tasks_for_member_validates_and_caps_max_items(fake_setup: dict[str, Any]) -> None:
    tasks_for_member = server.otask_tasks_for_member
    bad = tasks_for_member(performer=1, max_items=0)
    assert bad["ok"] is False
    assert bad["field"] == "max_items"

    fake_setup["response"] = {"data": {"tasks": []}}
    capped = tasks_for_member(performer=1, max_items=999)
    assert capped["ok"] is True
    assert capped["filters"]["max_items"] == 500


def test_tasks_compact_list_auto_paginates_with_max_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {
        1: {"data": {"tasks": [{"id": 1, "slug": "p1"}, {"id": 2, "slug": "p1-2"}]}},
        2: {"data": {"tasks": [{"id": 3, "slug": "p2"}]}},
    }

    class PagingClient:
        def __init__(self, *args, **kwargs):
            self.calls = []

        def request(self, method: str, path: str, params=None, json=None):
            self.calls.append({"method": method, "path": path, "params": params, "json": json})
            page = int((params or {}).get("page", 1))
            return pages.get(page, {"data": {"tasks": []}})

        def close(self) -> None:
            return None

    monkeypatch.setattr(server, "OtaskClient", PagingClient)
    monkeypatch.setenv("OTASK_DEFAULT_WS_SLUG", "00000000-0000-0000-0000-000000000001")

    result = server.otask_tasks_compact_list(page=1, per_page=2, max_pages=3)

    assert result["ok"] is True
    assert [x["slug"] for x in result["data"]["items"]] == ["p1", "p1-2", "p2"]
    assert result["data"]["pagination"] == {"fetched_pages": 2}


def test_tasks_compact_list_enriches_column_and_status_from_alternate_fields(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {
                    "id": 1,
                    "slug": "t-1",
                    "name": "Task",
                    "board_status": {"id": 9, "name": "В работе"},
                    "column_name": "Review",
                    "performers": [{"id": 10977, "full_name": "Andrey"}],
                }
            ]
        }
    }

    result = server.otask_tasks_compact_list()

    item = result["data"]["items"][0]
    assert item["status"] == {"id": 9, "name": "В работе"}
    assert item["column"] == {"id": None, "name": "Review"}
    assert item["status_name"] == "В работе"
    assert item["column_name"] == "Review"


def test_tasks_compact_list_enriches_from_state_and_task_column_shapes(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "items": [
            {
                "id": 2,
                "slug": "t-2",
                "title": "Task 2",
                "state": {"id": 11, "title": "Ready"},
                "task_column": {"id": 12, "title": "Backlog"},
            }
        ]
    }

    result = server.otask_tasks_compact_list()

    item = result["data"]["items"][0]
    assert item["status"] == {"id": 11, "name": "Ready"}
    assert item["column"] == {"id": 12, "name": "Backlog"}
    assert item["status_name"] == "Ready"
    assert item["column_name"] == "Backlog"


def test_tasks_compact_list_pagination_normalizes_meta_and_pagination_shapes(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [{"id": 1, "slug": "t1", "name": "Task 1"}],
            "pagination": {
                "page": 3,
                "per_page": 50,
                "total_count": 120,
                "total_pages": 5,
                "has_next": True,
            },
        }
    }

    result = server.otask_tasks_compact_list(page=3, per_page=50)

    assert result["data"]["pagination"] == {
        "page": 3,
        "per_page": 50,
        "total": 120,
        "last_page": 5,
        "has_more": True,
        "fetched_pages": 1,
    }


def test_tasks_compact_list_validates_max_pages(fake_setup: dict[str, Any]) -> None:
    result = server.otask_tasks_compact_list(max_pages=0)

    assert result["ok"] is False
    assert result["error"] == "max_pages must be >= 1."
    assert result["field"] == "max_pages"


def test_tasks_digest_sections_present_and_bounded(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {
                    "id": 1,
                    "slug": "overdue-review",
                    "name": "Overdue in review",
                    "end_at": "2000-01-01T00:00:00Z",
                    "status": {"name": "Review"},
                    "performers": [],
                    "updated_at": "2000-01-01T00:00:00Z",
                },
                {
                    "id": 2,
                    "slug": "no-owner",
                    "name": "No performer",
                    "status": {"name": "Todo"},
                    "performers": [],
                },
                {
                    "id": 3,
                    "slug": "in-review",
                    "name": "In review",
                    "column_name": "Code Review",
                    "performers": [{"id": 10, "full_name": "A"}],
                },
                {
                    "id": 4,
                    "slug": "stale",
                    "name": "Stale task",
                    "performers": [{"id": 11, "full_name": "B"}],
                    "updated_at": "2001-01-01T00:00:00Z",
                },
                {
                    "id": 5,
                    "slug": "in-review-2",
                    "name": "Also in review",
                    "status": {"name": "QA Review"},
                    "performers": [{"id": 13, "full_name": "D"}],
                },
                {
                    "id": 6,
                    "slug": "future",
                    "name": "Future",
                    "end_at": "2999-01-01T00:00:00Z",
                    "performers": [{"id": 12, "full_name": "C"}],
                },
            ]
        }
    }

    result = server.otask_tasks_digest(limit_per_section=2)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks"
    assert result["data"]["limit_per_section"] == 2
    for section_name in ("overdue", "no_performer", "in_review", "stale"):
        assert section_name in result["data"]
        section = result["data"][section_name]
        assert isinstance(section["count"], int)
        assert len(section["items"]) <= 2

    assert result["data"]["overdue"]["count"] == 1
    assert result["data"]["in_review"]["count"] >= 2
    assert result["data"]["in_review"]["truncated"] is True


def test_tasks_digest_validates_limit(fake_setup: dict[str, Any]) -> None:
    result = server.otask_tasks_digest(limit_per_section=0)

    assert result["ok"] is False
    assert result["error"] == "limit_per_section must be >= 1"
    assert result["field"] == "limit_per_section"


def test_workspace_overview_shape_counts_and_samples(monkeypatch: pytest.MonkeyPatch) -> None:
    server._reset_shared_client()
    responses = [
        {
            "data": {
                "members": [
                    {"id": 1, "name": "Alice", "email": "alice@example.com", "slug": "alice"},
                    {"id": 2, "name": "Bob", "email": "bob@example.com", "slug": "bob"},
                ],
                "meta": {"total": 7},
            }
        },
        {
            "data": {
                "projects": [
                    {"id": 10, "slug": "p1", "name": "P1", "archived": False},
                    {"id": 11, "slug": "p2", "name": "P2", "archived": True},
                ],
                "meta": {"total": 9},
            }
        },
        {
            "data": {
                "tasks": [
                    {"id": 101, "slug": "t1", "name": "Done", "is_done": True, "performers": [{"id": 1, "full_name": "Alice"}]},
                    {"id": 102, "slug": "t2", "name": "Open overdue", "end_at": "2000-01-01T00:00:00Z", "performers": []},
                    {"id": 103, "slug": "t3", "name": "Open", "performers": [{"id": 2, "full_name": "Bob"}]},
                ]
            }
        },
    ]

    class SequenceClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.calls: list[dict[str, Any]] = []

        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.calls.append({"method": method, "path": path, "params": params, **kwargs})
            return responses[len(self.calls) - 1]

        def close(self) -> None:
            return None

    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(server, "_config_factory", lambda: config)
    created: list[SequenceClient] = []

    def shared_factory(factory_config: OtaskConfig | None = None) -> SequenceClient:
        client = SequenceClient()
        created.append(client)
        return client

    monkeypatch.setattr(server, "_client_factory", shared_factory)
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", shared_factory)

    result = server.otask_workspace_overview(sample_limit=2)

    assert result["ok"] is True
    assert result["data"]["members_summary"]["count"] == 7
    assert result["data"]["projects_summary"]["count"] == 9
    assert result["data"]["tasks_summary"] == {"count": 3, "done": 1, "open": 2, "overdue": 1, "no_performer": 1}
    assert result["data"]["sample_limit"] == 2
    assert len(result["data"]["samples"]["members"]) == 2
    assert len(result["data"]["samples"]["projects"]) == 2
    assert len(result["data"]["samples"]["tasks"]) == 2

    # reference_data
    ref = result["data"]["reference_data"]
    assert len(ref["task_priorities"]) == 4
    assert ref["task_priorities"][0] == {"id": 1, "name": "Низкий"}
    assert len(ref["project_priorities"]) == 3
    assert len(ref["payment_types"]) == 2


def test_workspace_overview_validates_sample_limit(fake_setup: dict[str, Any]) -> None:
    result = server.otask_workspace_overview(sample_limit=0)

    assert result["ok"] is False
    assert result["error"] == "sample_limit must be >= 1"
    assert result["field"] == "sample_limit"


def test_crm_funnels_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_funnels_list(ws_slug="00000000-0000-0000-0000-000000000012")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/funnels"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/funnels", "params": None}


def test_crm_funnel_statuses_list_posts_compact_body(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_funnel_statuses_list(funnel_id=5, include_archive=False)

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/statuses"
    assert result["params"] == {"funnel_id": 5, "include_archive": False}
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/statuses",
        "params": None,
        "json": {"funnel_id": 5, "include_archive": False},
    }


def test_crm_deals_list_posts_filters_to_funnel_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_deals_list(funnel="7", page=2, per_page=25, query="лид", status_id="new")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/7/deals/list"
    assert result["params"] == {"page": 2, "per_page": 25, "query": "лид", "status_id": "new"}
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/7/deals/list",
        "params": None,
        "json": {"page": 2, "per_page": 25, "query": "лид", "status_id": "new"},
    }


def test_crm_deals_compact_list_extracts_nested_deals_and_preserves_cyrillic(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "deals": [
                {
                    "id": 11,
                    "slug": "deal-11",
                    "name": "Сделка с Ромашкой",
                    "amount": 0,
                    "price": 150000,
                    "status": {"id": 3, "name": "Переговоры"},
                    "funnel": {"id": 7, "name": "Продажи"},
                    "contact": {"id": 21, "full_name": "Иван Петров"},
                    "company": {"id": 31, "name": "ООО Ромашка"},
                    "responsible": {"id": 41, "full_name_short": "А. Иванова"},
                    "performers": [{"id": 42, "name": "Мария"}],
                    "created_at": "2026-05-01T10:00:00Z",
                    "updated_at": "2026-05-20T10:00:00Z",
                    "closed_at": None,
                    "link": "https://otask.test/deal-11",
                }
            ],
            "meta": {"current_page": 1, "total": 1},
        }
    }

    result = server.otask_crm_deals_compact_list(funnel=7, query="Ромашка", include_raw=True)

    assert result["ok"] is True
    assert result["params"] == {"query": "Ромашка"}
    assert result["data"]["count"] == 1
    assert result["data"]["meta"] == {"meta": {"current_page": 1, "total": 1}}
    assert result["data"]["items"] == [
        {
            "id": 11,
            "slug": "deal-11",
            "title": "Сделка с Ромашкой",
            "amount": 0,
            "status": {"id": 3, "name": "Переговоры"},
            "funnel": {"id": 7, "name": "Продажи"},
            "contact": {"id": 21, "name": "Иван Петров"},
            "company": {"id": 31, "name": "ООО Ромашка"},
            "responsible": {"id": 41, "name": "А. Иванова"},
            "performers": [{"id": 42, "name": "Мария"}],
            "created_at": "2026-05-01T10:00:00Z",
            "updated_at": "2026-05-20T10:00:00Z",
            "closed_at": None,
            "end_at": None,
            "url": "https://otask.test/deal-11",
        }
    ]
    assert result["data"]["raw"] == fake_setup["response"]
    assert "????" not in repr(result)


def test_crm_contacts_list_compacts_contacts_and_body(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "contacts": [
                {
                    "id": 21,
                    "full_name": "Елена Соколова",
                    "email": "elena@example.test",
                    "phone_number": "+79990000000",
                    "company": {"id": 31, "name": "ООО Ромашка"},
                    "manager": {"id": 41, "name": "Алина"},
                }
            ]
        },
        "pagination": {"page": 1},
    }

    result = server.otask_crm_contacts_list(page=1, per_page=10, query="Елена")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts"
    assert result["params"] == {"page": 1, "per_page": 10, "query": "Елена"}
    assert result["data"]["items"][0]["name"] == "Елена Соколова"
    assert result["data"]["items"][0]["company"] == {"id": 31, "name": "ООО Ромашка"}
    assert "raw" not in result["data"]
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts",
        "params": None,
        "json": {"page": 1, "per_page": 10, "query": "Елена"},
    }


def test_crm_companies_list_compacts_companies_and_can_include_raw(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"companies": [{"id": 31, "title": "ООО Василёк", "phone": "+7000"}]}

    result = server.otask_crm_companies_list(query="Василёк", include_raw=True)

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/companies"
    assert result["params"] == {"query": "Василёк"}
    assert result["data"]["items"] == [
        {
            "id": 31,
            "slug": None,
            "name": "ООО Василёк",
            "email": None,
            "phone": "+7000",
            "responsible": None,
            "created_at": None,
            "updated_at": None,
            "url": None,
        }
    ]
    assert result["data"]["raw"] == fake_setup["response"]


def test_task_get_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_get("task-1", ws_slug="00000000-0000-0000-0000-000000000003")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000003/tasks/task-1"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000003/tasks/task-1", "params": None}


def test_task_list_get_children_uses_task_get_subtasks_source(monkeypatch: pytest.MonkeyPatch) -> None:
    server._shared_client = None
    server._shared_client_key = None

    class ChildFallbackClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.requests: list[dict[str, Any]] = []

        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if method == "GET" and path.endswith("/tasks/root"):
                return {
                    "id": 1,
                    "slug": "root",
                    "subtasks": [
                        {"id": 2, "slug": "child-1", "name": "Child 1", "parent_id": 1},
                        {"id": 3, "slug": "child-2", "name": "Child 2", "parent_id": 1},
                    ],
                }
            return {"data": {"tasks": []}}

    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    client = ChildFallbackClient(config)

    monkeypatch.setattr(server, "_config_factory", lambda: config)
    monkeypatch.setattr(server, "_client_factory", lambda _cfg=None: client)

    result = server.otask_task_list_get_children(task_slug="root")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/root"
    assert result.get("source") == "task_get.subtasks"
    assert result["data"]["count"] == 2
    assert any(req["method"] == "GET" and req["path"].endswith("/tasks/root") for req in client.requests)
    server._shared_client = None
    server._shared_client_key = None


def test_task_tree_depth_limit_and_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    server._shared_client = None
    server._shared_client_key = None

    class TreeClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.requests: list[dict[str, Any]] = []

        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if method == "GET" and path.endswith("/tasks/root"):
                return {"id": 1, "slug": "root", "name": "Root", "status": {"name": "In progress"}}
            if method == "POST" and path.endswith("/tasks/list/get-children"):
                slug = (kwargs.get("json") or {}).get("task_slug")
                if slug == "root":
                    return {
                        "data": {
                            "tasks": [
                                {"id": 2, "slug": "child-open", "name": "Child open", "status": {"name": "In progress"}},
                                {"id": 3, "slug": "child-done", "name": "Child done", "status": {"name": "Done"}},
                            ]
                        }
                    }
                if slug == "child-open":
                    return {"data": {"tasks": [{"id": 4, "slug": "grandchild", "name": "Grandchild", "status": {"name": "Done"}}]}}
            return {"data": {"tasks": []}}

    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    client = TreeClient(config)

    monkeypatch.setattr(server, "_config_factory", lambda: config)
    monkeypatch.setattr(server, "_client_factory", lambda _cfg=None: client)

    result = server.otask_task_tree(task_slug="root", depth=2)

    assert result["ok"] is True
    assert result["data"]["counters"] == {"total": 3, "open": 2, "done": 1}
    assert [child["slug"] for child in result["data"]["root"]["children"]] == ["child-done", "child-open"]
    assert not any((req.get("json") or {}).get("task_slug") == "child-open" for req in client.requests)
    server._shared_client = None
    server._shared_client_key = None


def test_task_tree_include_done_false_filters_done_nodes(monkeypatch: pytest.MonkeyPatch) -> None:
    server._shared_client = None
    server._shared_client_key = None

    class TreeClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.requests: list[dict[str, Any]] = []

        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if method == "GET" and path.endswith("/tasks/root"):
                return {"id": 1, "slug": "root", "name": "Root", "status": {"name": "In progress"}}
            if method == "POST" and path.endswith("/tasks/list/get-children"):
                slug = (kwargs.get("json") or {}).get("task_slug")
                if slug == "root":
                    return {
                        "data": {
                            "tasks": [
                                {"id": 2, "slug": "child-open", "name": "Child open", "status": {"name": "In progress"}},
                                {"id": 3, "slug": "child-done", "name": "Child done", "status": {"name": "Done"}},
                            ]
                        }
                    }
                if slug == "child-open":
                    return {
                        "data": {
                            "tasks": [
                                {"id": 4, "slug": "grand-open", "name": "Grand open", "status": {"name": "Todo"}},
                                {"id": 5, "slug": "grand-done", "name": "Grand done", "status": {"name": "Completed"}},
                            ]
                        }
                    }
            return {"data": {"tasks": []}}

    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    client = TreeClient(config)

    monkeypatch.setattr(server, "_config_factory", lambda: config)
    monkeypatch.setattr(server, "_client_factory", lambda _cfg=None: client)

    result = server.otask_task_tree(task_slug="root", depth=3, include_done=False)

    assert result["ok"] is True
    assert [child["slug"] for child in result["data"]["root"]["children"]] == ["child-open"]
    assert [child["slug"] for child in result["data"]["root"]["children"][0]["children"]] == ["grand-open"]
    assert result["data"]["counters"] == {"total": 3, "open": 3, "done": 0}
    server._shared_client = None
    server._shared_client_key = None


def test_task_tree_validates_depth(fake_setup: dict[str, Any]) -> None:
    low = server.otask_task_tree(task_slug="root", depth=0)
    high = server.otask_task_tree(task_slug="root", depth=7)

    assert low["ok"] is False
    assert low["error"] == "depth must be >= 1"
    assert low["field"] == "depth"
    assert high["ok"] is False
    assert high["error"] == "depth must be <= 6"
    assert high["field"] == "depth"


def test_global_search_requires_query_param_and_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_global_search("needle")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/global-search"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/global-search",
        "params": {"query": "needle"},
    }


@pytest.mark.parametrize(
    "tool,args",
    [
        (server.otask_projects_list, {}),
        (server.otask_project_get, {"project_slug": "proj-1"}),
        (server.otask_project_boards_list, {"project_slug": "proj-1"}),
        (server.otask_project_boards_compact_list, {"project_slug": "proj-1"}),
        (server.otask_project_board_tasks_list, {"project_slug": "proj-1", "board_slug": "kanban"}),
        (server.otask_board_snapshot, {"project": "proj-1", "board": "kanban"}),
        (server.otask_tasks_list, {}),
        (server.otask_tasks_compact_list, {}),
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


def test_crm_workspace_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_crm_funnels_list, {}, "GET"),
        (server.otask_crm_funnel_statuses_list, {}, "POST"),
        (server.otask_crm_deals_list, {"funnel": 7}, "POST"),
        (server.otask_crm_deals_compact_list, {"funnel": 7}, "POST"),
        (server.otask_crm_contacts_list, {}, "POST"),
        (server.otask_crm_companies_list, {}, "POST"),
    ]

    for tool, args, method in cases:
        result = tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert result["method"] == method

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
        "error_code": "request_failed",
        "detail": {
            "method": "GET",
            "endpoint": "/api/v1/teams",
            "path": "/api/v1/teams",
            "body": {"message": "boom"},
            "error_code": "request_failed",
        },
    }


class FakeClient404Boards:
    """Client that returns 404 for /boards endpoint and a project summary for /summary."""

    def __init__(self, summary_response: dict[str, Any]) -> None:
        self.summary_response = summary_response
        self.requests: list[dict[str, Any]] = []
        self.login_called = False

    def __enter__(self) -> FakeClient404Boards:
        return self

    def __exit__(self, *exc_info: object) -> None:
        pass

    def login(self) -> dict[str, Any]:
        self.login_called = True
        return {"token": "fake"}

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if "/boards" in path and "/summary" not in path:
            raise OtaskAPIError(status_code=404, method=method, path=path, body={"message": "Неизвестный тип"})
        return self.summary_response


def _patch_404_boards(monkeypatch: pytest.MonkeyPatch, summary_response: dict[str, Any]) -> FakeClient404Boards:
    """Patch factories to use FakeClient404Boards and return the client for assertions."""
    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")

    def config_factory() -> OtaskConfig:
        return config

    client = FakeClient404Boards(summary_response)

    def client_factory(cfg: OtaskConfig | None = None) -> FakeClient404Boards:
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    return client


def test_project_boards_list_falls_back_to_project_summary_on_404(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = {
        "data": {
            "id": 1,
            "name": "My Project",
            "boards": [
                {"id": 10, "slug": "kanban", "name": "Kanban", "position": 1, "columns": []},
                {"id": 20, "slug": "scrum", "name": "Scrum", "position": 2, "columns": []},
            ],
        },
    }
    client = _patch_404_boards(monkeypatch, summary)

    result = server.otask_project_boards_list("proj-1")

    assert result["ok"] is True
    assert result["fallback"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards"
    assert result["data"]["boards"] == [
        {"id": 10, "slug": "kanban", "name": "Kanban", "position": 1, "columns": []},
        {"id": 20, "slug": "scrum", "name": "Scrum", "position": 2, "columns": []},
    ]
    # Two requests: first /boards (404), then /summary (success)
    assert len(client.requests) == 2
    assert "/boards" in client.requests[0]["path"]
    assert "/summary" in client.requests[1]["path"]


def test_project_boards_list_returns_error_when_not_404(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=500, method="GET", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards", body={"message": "boom"})

    result = server.otask_project_boards_list("proj-1")

    assert result["ok"] is False
    assert result["status_code"] == 500
    assert "fallback" not in result


def test_project_boards_list_fallback_returns_error_when_summary_also_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")

    def config_factory() -> OtaskConfig:
        return config

    class DoubleFailClient:
        def __enter__(self) -> DoubleFailClient:
            return self

        def __exit__(self, *exc_info: object) -> None:
            pass

        def login(self) -> dict[str, Any]:
            return {"token": "fake"}

        def request(self, method: str, path: str, **kwargs: Any) -> Any:
            if "/boards" in path and "/summary" not in path:
                raise OtaskAPIError(status_code=404, method=method, path=path, body={"message": "Неизвестный тип"})
            raise OtaskAPIError(status_code=500, method=method, path=path, body={"message": "also broken"})

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", lambda cfg: DoubleFailClient())

    result = server.otask_project_boards_list("proj-1")

    # Returns the original 404 error when fallback also fails
    assert result["ok"] is False
    assert result["status_code"] == 404
    assert "fallback" not in result


def test_project_boards_compact_list_falls_back_to_project_summary_on_404(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = {
        "data": {
            "id": 1,
            "name": "My Project",
            "boards": [
                {
                    "id": 10,
                    "slug": "kanban",
                    "name": "Kanban",
                    "position": 1,
                    "columns": [
                        {"id": 101, "name": "Backlog", "position": 1},
                        {"task_column_id": 102, "title": "Done", "sort": 2},
                    ],
                },
            ],
        },
    }
    client = _patch_404_boards(monkeypatch, summary)

    result = server.otask_project_boards_compact_list("proj-1")

    assert result["ok"] is True
    assert result["fallback"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards"
    assert result["data"]["count"] == 1
    assert result["data"]["items"] == [
        {
            "id": 10,
            "slug": "kanban",
            "name": "Kanban",
            "position": 1,
            "columns": [
                {"id": 101, "slug": None, "name": "Backlog", "position": 1},
                {"id": 102, "slug": None, "name": "Done", "position": 2},
            ],
        }
    ]
    assert len(client.requests) == 2


def test_project_boards_compact_list_fallback_can_include_raw(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = {
        "data": {
            "id": 1,
            "name": "My Project",
            "boards": [{"id": 10, "slug": "kanban", "name": "Kanban", "position": 1, "columns": []}],
        },
    }
    _patch_404_boards(monkeypatch, summary)

    result = server.otask_project_boards_compact_list("proj-1", include_raw=True)

    assert result["ok"] is True
    assert result["fallback"] is True
    assert result["data"]["count"] == 1
    assert result["data"]["raw"]["boards"][0]["slug"] == "kanban"


# ---------------------------------------------------------------------------
# Finance read tools
# ---------------------------------------------------------------------------


def test_payments_list_uses_expected_endpoint_and_filters(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payments_list(
        project_id=5,
        member_id=10,
        category_id=2,
        date_from="2026-01-01",
        date_to="2026-05-20",
        page=1,
        per_page=25,
    )

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments"
    assert result["_meta"]["category_names_resolved"] is False
    assert result["_meta"]["max_items_applied"] is None
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments",
        "params": {
            "project_id": 5,
            "user_id": 10,
            "member_id": 10,
            "category_id": 2,
            "date_from": "2026-01-01",
            "date_to": "2026-05-20",
            "page": 1,
            "per_page": 25,
        },
    }


def test_payments_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payments_list(ws_slug="00000000-0000-0000-0000-000000000010")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments",
        "params": {},
    }


def test_payments_list_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payments_list()

    assert result["ok"] is True
    assert last_request(fake_setup)["params"] == {}


def test_payment_categories_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_categories_list()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/categories"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/categories",
        "params": None,
    }


def test_payment_categories_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_categories_list(ws_slug="00000000-0000-0000-0000-000000000010")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments/categories"


def test_payment_analytics_uses_expected_endpoint_and_filters(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_analytics(
        date_from="2026-01-01",
        date_to="2026-05-20",
        project_id=3,
    )

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/analytics"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/analytics",
        "params": {
            "date_from": "2026-01-01",
            "date_to": "2026-05-20",
            "project_id": 3,
        },
    }


def test_payment_analytics_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_analytics(ws_slug="00000000-0000-0000-0000-000000000010")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments/analytics"
    assert last_request(fake_setup)["params"] == {}


# ---------------------------------------------------------------------------
# Storage read tools
# ---------------------------------------------------------------------------


def test_storage_browse_root_uses_storages_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_browse()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages",
        "params": None,
    }


def test_storage_browse_folder_uses_folder_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_browse(folder_slug="folder-42")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/folder-42"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/folder-42",
        "params": None,
    }


def test_storage_browse_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_browse(ws_slug="00000000-0000-0000-0000-000000000004")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/storages"


def test_storage_browse_folder_with_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_browse(ws_slug="00000000-0000-0000-0000-000000000004", folder_slug="f1")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/storages/f1"


def test_storage_download_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_download(media_slug="media-7")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/media-7/download"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/media-7/download",
        "params": None,
    }


def test_storage_download_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_download(media_slug="m1", ws_slug="00000000-0000-0000-0000-000000000011")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000011/storages/media/m1/download"


@pytest.mark.parametrize("media_slug", [None, "", "   "])
def test_storage_download_validates_media_slug_required(fake_setup: dict[str, Any], media_slug: str | None) -> None:
    result = server.otask_storage_download(media_slug=media_slug)

    assert result["ok"] is False
    assert "media_slug" in result["error"]
    assert result["missing_fields"] == ["media_slug"]


def test_storage_browse_returns_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")
    result = server.otask_storage_browse()

    assert result["ok"] is False
    assert "ws_slug is required" in result["error"]
    assert result["method"] == "GET"


def test_storage_download_returns_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")
    result = server.otask_storage_download(media_slug="x")

    assert result["ok"] is False
    assert "ws_slug is required" in result["error"]
    assert result["method"] == "GET"


def test_finance_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_payments_list, {}),
        (server.otask_payment_categories_list, {}),
        (server.otask_payment_analytics, {}),
    ]

    for tool, args in cases:
        result = tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert result["method"] == "GET"

    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# CRM deal get (read)
# ---------------------------------------------------------------------------


def test_crm_deal_get_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_deal_get("deal-42", ws_slug="00000000-0000-0000-0000-000000000012")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/deals/deal-42"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/deals/deal-42", "params": None}


def test_crm_deal_get_defaults_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_deal_get("deal-7")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals/deal-7"


# ---------------------------------------------------------------------------
# Clients read tools
# ---------------------------------------------------------------------------


def test_clients_list_uses_expected_endpoint_and_filters(fake_setup: dict[str, Any]) -> None:
    result = server.otask_clients_list(page=2, per_page=10, search="Acme")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients",
        "params": {"page": 2, "per_page": 10, "search": "Acme"},
    }


def test_clients_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_clients_list(ws_slug="00000000-0000-0000-0000-000000000004")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/clients"


def test_clients_list_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = server.otask_clients_list()

    assert result["ok"] is True
    assert last_request(fake_setup)["params"] == {}


def test_clients_list_falls_back_to_all_on_404(monkeypatch: pytest.MonkeyPatch) -> None:
    class ClientsFallbackClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.requests: list[dict[str, Any]] = []

        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if method == "GET" and path.endswith("/clients"):
                raise OtaskAPIError(status_code=404, method=method, path=path, message="Not Found")
            if method == "GET" and path.endswith("/clients/all"):
                return {"data": [{"id": 1, "name": "Acme"}]}
            return {"data": []}

    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    client = ClientsFallbackClient(config)

    monkeypatch.setattr(server, "_config_factory", lambda: config)
    monkeypatch.setattr(server, "_client_factory", lambda _cfg=None: client)

    result = server.otask_clients_list(search="Acme")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients/all"
    assert result.get("fallback") is True
    assert result.get("fallback_from") == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients"
    assert any(req["path"].endswith("/clients") for req in client.requests)
    assert any(req["path"].endswith("/clients/all") for req in client.requests)


# ---------------------------------------------------------------------------
# Knowledge Base read tools
# ---------------------------------------------------------------------------


def test_articles_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_articles_list()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles", "params": None}


def test_articles_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_articles_list(ws_slug="00000000-0000-0000-0000-000000000013")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000013/articles"


# ---------------------------------------------------------------------------
# New read tools — ws_slug missing
# ---------------------------------------------------------------------------


def test_new_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_crm_deal_get, {"deal_slug": "deal-1"}),
        (server.otask_clients_list, {}),
        (server.otask_articles_list, {}),
        (server.otask_article_get, {"article_slug": "art-1"}),
    ]

    for tool, args in cases:
        result = tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert result["method"] == "GET"

    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Article get read tools
# ---------------------------------------------------------------------------


def test_article_get_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_get("art-42")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-42"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-42", "params": None}


def test_article_get_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_get("art-7", ws_slug="00000000-0000-0000-0000-000000000013")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000013/articles/art-7"


def test_article_get_defaults_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_get("art-1")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-1"


# ---------------------------------------------------------------------------
# Team/Workspace read tools
# ---------------------------------------------------------------------------


def test_members_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_members_list(page=2, per_page=10, search="alice")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/members",
        "params": {"page": 2, "per_page": 10, "search": "alice"},
    }


def test_members_list_defaults_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_members_list()

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members"
    assert last_request(fake_setup)["params"] == {}


def test_members_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_members_list(ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/members"


def test_member_get_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_get(42)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/42/info"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/42/info", "params": None}


def test_member_get_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_get(7, ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/members/7/info"


def test_member_resolve_exact_match_returns_resolved(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "members": [
                {"id": 1, "name": "Alice Jones", "email": "alice@example.com", "slug": "alice"},
                {"id": 2, "name": "Alicia", "email": "alicia@example.com", "slug": "alicia"},
            ]
        }
    }

    result = server.otask_member_resolve(query="alice@example.com")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members"
    assert result["data"]["resolved"] == {
        "user_id": 1,
        "name": "Alice Jones",
        "email": "alice@example.com",
    }
    assert result["data"]["ambiguous"] is False
    assert result["data"]["matches"][0]["email"] == "alice@example.com"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/members",
        "params": {"search": "alice@example.com"},
    }


def test_member_resolve_ambiguous_match_sets_ambiguous_true(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "members": [
                {"id": 10, "name": "Alice Jones", "email": "alice.j@example.com", "slug": "alice-jones"},
                {"id": 11, "name": "Alice Smith", "email": "alice.s@example.com", "slug": "alice-smith"},
            ]
        }
    }

    result = server.otask_member_resolve(query="alice")

    assert result["ok"] is True
    assert result["data"]["resolved"] is None
    assert result["data"]["ambiguous"] is True
    assert len(result["data"]["matches"]) == 2


def test_member_resolve_not_found_returns_empty_matches(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"data": {"members": []}}

    result = server.otask_member_resolve(query="nobody")

    assert result["ok"] is True
    assert result["data"] == {"resolved": None, "matches": [], "ambiguous": False}


def test_member_resolve_validates_query(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_resolve(query="   ")

    assert result["ok"] is False
    assert result["error"] == "query must not be empty"
    assert result["field"] == "query"
    assert fake_setup["clients"] == []


def test_roles_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_roles_list()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/roles"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/roles", "params": None}


def test_roles_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_roles_list(ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/roles"


def test_workspace_statistics_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_workspace_statistics()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/statistics"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/statistics", "params": None}


def test_workspace_statistics_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_workspace_statistics(ws_slug="analytics")

    assert result["endpoint"] == "/api/v1/ws/analytics/statistics"


def test_team_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_members_list, {}),
        (server.otask_member_get, {"member_id": 1}),
        (server.otask_roles_list, {}),
        (server.otask_workspace_statistics, {}),
    ]

    for tool, args in cases:
        result = tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert result["method"] == "GET"

    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# otask_task_timer_start tests
# ---------------------------------------------------------------------------


def test_task_timer_start_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_timer_start(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/start-timer"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/start-timer"


def test_task_timer_start_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_timer_start(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/tasks/abc-1/start-timer"


def test_task_timer_start_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=404, method="POST", path="/t", message="Not found")
    result = server.otask_task_timer_start(task_slug="abc-1")

    assert result["ok"] is False
    assert "Not found" in result["error"]


# ---------------------------------------------------------------------------
# otask_task_timer_stop tests
# ---------------------------------------------------------------------------


def test_task_timer_stop_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_timer_stop(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/stop-timer"


def test_task_timer_stop_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_timer_stop(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/stop-timer"


# ---------------------------------------------------------------------------
# otask_task_intervals tests
# ---------------------------------------------------------------------------


def test_task_intervals_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_intervals(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/intervals/get"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/intervals/get"


def test_task_intervals_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_intervals(task_slug="abc-1", ws_slug="team-x")

    assert result["endpoint"] == "/api/v1/ws/team-x/tasks/abc-1/intervals/get"


# ---------------------------------------------------------------------------
# otask_task_files_list tests
# ---------------------------------------------------------------------------


def test_task_files_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_files_list(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/files/get"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/files/get"


def test_task_files_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_files_list(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/files/get"


# ---------------------------------------------------------------------------
# otask_task_calendar tests
# ---------------------------------------------------------------------------


def test_task_calendar_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_calendar(date_from="2025-01-01", date_to="2025-01-07")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/calendar"
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/calendar"
    assert req["params"] == {"date_from": "2025-01-01", "date_to": "2025-01-07"}


def test_task_calendar_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_calendar(ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/calendar"


def test_task_calendar_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_calendar()

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["params"] is None


# ---------------------------------------------------------------------------
# task timer / intervals / files / calendar — missing ws_slug
# ---------------------------------------------------------------------------


def test_task_operation_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_task_timer_start, {"task_slug": "abc-1"}),
        (server.otask_task_timer_stop, {"task_slug": "abc-1"}),
        (server.otask_task_intervals, {"task_slug": "abc-1"}),
        (server.otask_task_files_list, {"task_slug": "abc-1"}),
        (server.otask_task_calendar, {}),
    ]

    for tool, args in cases:
        result = tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# otask_project_statistics / otask_project_tasks / otask_project_summary
# otask_board_tasks — read tools
# ---------------------------------------------------------------------------


def test_project_statistics_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_statistics("proj-1")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/statistics"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/statistics",
        "params": None,
    }


def test_project_statistics_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_statistics("proj-1", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/projects/proj-1/statistics"


def test_project_tasks_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_tasks("proj-1", page=2, per_page=10)

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/tasks"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/tasks",
        "params": {"page": 2, "per_page": 10},
    }


def test_project_tasks_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_tasks("proj-1")

    assert result["ok"] is True
    assert last_request(fake_setup)["params"] == {}


def test_project_tasks_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_tasks("proj-1", ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/tasks"


def test_project_summary_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_summary("proj-1")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/summary"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/summary",
        "params": None,
    }


def test_project_summary_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_project_summary("proj-1", ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/summary"


def test_board_tasks_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_board_tasks("proj-1", "kanban")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban",
        "params": None,
    }


def test_board_tasks_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_board_tasks("proj-1", "kanban", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/projects/proj-1/boards/kanban"


def test_project_and_board_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_project_statistics, {"project_slug": "proj-1"}),
        (server.otask_project_tasks, {"project_slug": "proj-1"}),
        (server.otask_project_summary, {"project_slug": "proj-1"}),
        (server.otask_board_tasks, {"project_slug": "proj-1", "board_slug": "kanban"}),
    ]

    for tool, args in cases:
        result = tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# otask_task_duplicate tests
# ---------------------------------------------------------------------------


def test_task_duplicate_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_duplicate(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/duplicate"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/duplicate"


def test_task_duplicate_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_duplicate(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/tasks/abc-1/duplicate"


def test_task_duplicate_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=404, method="POST", path="/t", message="Not found")
    result = server.otask_task_duplicate(task_slug="abc-1")

    assert result["ok"] is False
    assert "Not found" in result["error"]


# ---------------------------------------------------------------------------
# otask_task_archive tests
# ---------------------------------------------------------------------------


def test_task_archive_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_archive(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/in-archive"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/in-archive"


def test_task_archive_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_archive(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/in-archive"


# ---------------------------------------------------------------------------
# otask_task_remove_reminder tests
# ---------------------------------------------------------------------------


def test_task_remove_reminder_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_remove_reminder(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/reminder"
    req = last_request(fake_setup)
    assert req["method"] == "DELETE"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/reminder"


def test_task_remove_reminder_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_remove_reminder(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/tasks/abc-1/reminder"


# ---------------------------------------------------------------------------
# otask_task_month_calendar tests
# ---------------------------------------------------------------------------


def test_task_month_calendar_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_month_calendar(month="2025-06")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/month-calendar"
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/month-calendar"
    assert req["params"] == {"month": "2025-06"}


def test_task_month_calendar_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_month_calendar(month="2025-01", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/month-calendar"


# ---------------------------------------------------------------------------
# otask_kanban_list tests
# ---------------------------------------------------------------------------


def test_kanban_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_kanban_list()

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/kanbans"
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/kanbans"


def test_kanban_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_kanban_list(ws_slug="team-x")

    assert result["endpoint"] == "/api/v1/ws/team-x/kanbans"


# ---------------------------------------------------------------------------
# Task meta-operation read tools: missing ws_slug guard
# ---------------------------------------------------------------------------


def test_task_meta_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_task_duplicate, {"task_slug": "abc-1"}),
        (server.otask_task_archive, {"task_slug": "abc-1"}),
        (server.otask_task_remove_reminder, {"task_slug": "abc-1"}),
        (server.otask_task_month_calendar, {"month": "2025-06"}),
        (server.otask_kanban_list, {}),
    ]

    for tool, args in cases:
        result = tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Article tools: name→title API field mapping
# ---------------------------------------------------------------------------


def test_article_create_sends_title_in_body_not_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_create(name="My Article", content="Some text", parent_id=5)

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"title": "My Article", "parent_id": 5}
    assert "name" not in req["json"]


def test_article_create_sends_title_only_when_name_provided(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_create(name="Solo Title")

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"title": "Solo Title"}
    assert "name" not in req["json"]


def test_article_update_sends_title_in_body_not_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_update(article_slug="art-1", name="Updated Title", content="Updated text")

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"title": "Updated Title", "content": "Updated text"}
    assert "name" not in req["json"]


def test_article_update_sends_title_only(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_update(article_slug="art-2", name="New Title")

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"title": "New Title"}
    assert "name" not in req["json"]


# ---------------------------------------------------------------------------
# Task set_parent: resolves parent_slug to parent_id
# ---------------------------------------------------------------------------


def test_task_set_parent_with_parent_id_sends_int(fake_setup: dict[str, Any]) -> None:
    """When parent_id is provided directly, body should contain {"parent_id": <int>}."""
    result = server.otask_task_set_parent(task_slug="child-1", parent_id=42)

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"parent_id": 42}


def test_task_set_parent_with_parent_slug_resolves_to_id(fake_setup: dict[str, Any]) -> None:
    """When parent_slug is given, tool should GET the parent task to resolve its id."""
    # The response is returned for both the GET (resolve) and POST (set parent) calls.
    fake_setup["response"] = {"id": 99, "name": "Parent task"}

    result = server.otask_task_set_parent(task_slug="child-1", parent_slug="parent-slug")

    assert result["ok"] is True
    # Two clients are created: one for GET (resolve slug), one for POST (set parent)
    clients = fake_setup["clients"]
    assert len(clients) >= 2
    get_client = clients[-2]
    post_client = clients[-1]
    assert len(get_client.requests) == 1
    assert get_client.requests[0]["method"] == "GET"
    assert "parent-slug" in get_client.requests[0]["path"]
    assert len(post_client.requests) == 1
    assert post_client.requests[0]["method"] == "POST"
    assert post_client.requests[0]["json"] == {"parent_id": 99}


def test_task_set_parent_with_digit_slug_uses_as_id(fake_setup: dict[str, Any]) -> None:
    """A digit-only parent_slug should be treated as an id without a GET lookup."""
    result = server.otask_task_set_parent(task_slug="child-1", parent_slug="55")

    assert result["ok"] is True
    client = fake_setup["clients"][-1]
    # Only one request — no lookup needed
    assert len(client.requests) == 1
    assert client.requests[0]["json"] == {"parent_id": 55}


def test_task_set_parent_with_neither_returns_error(fake_setup: dict[str, Any]) -> None:
    """When neither parent_slug nor parent_id is provided, return a validation error."""
    result = server.otask_task_set_parent(task_slug="child-1")

    assert result["ok"] is False
    assert "required" in result["error"]


# ---------------------------------------------------------------------------
# otask_task_patch tests
# ---------------------------------------------------------------------------


def test_task_patch_merge_true_gets_then_posts_merged_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    """merge=True: GET current task, merge provided fields, POST complete body."""
    responses = [
        # 1st request: GET current task
        {
            "data": {
                "id": 7,
                "slug": "task-7",
                "name": "Old name",
                "description": "Old desc",
                "end_at": "2026-05-20T12:00:00Z",
                "priority": {"id": 2, "name": "Medium"},
                "performers": [{"id": 10117, "full_name": "Alice"}, {"id": 42, "full_name": "Bob"}],
                "project": {"id": 3, "name": "Project X"},
                "board_id": 10,
                "board_column": {"id": 5, "name": "In Progress"},
            }
        },
        # 2nd request: POST update with merged body
        {"data": {"id": 7, "slug": "task-7", "name": "New name"}, "success": True},
    ]

    class SequenceClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.calls: list[dict[str, Any]] = []

        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.calls.append({"method": method, "path": path, "params": params, **kwargs})
            return responses[len(self.calls) - 1]

        def close(self) -> None:
            return None

    created: list[SequenceClient] = []
    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")

    def config_factory() -> OtaskConfig:
        return config

    def client_factory(cfg: OtaskConfig | None = None) -> SequenceClient:
        client = SequenceClient(cfg)
        created.append(client)
        return client

    server._reset_shared_client()
    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", client_factory)

    task_patch = server.otask_task_patch
    result = task_patch(
        task_slug="task-7",
        name="New name",
        priority_id=3,
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-7/update"

    # Should have made two requests: GET then POST
    assert len(created[0].calls) == 2

    # First call: GET current task
    get_call = created[0].calls[0]
    assert get_call["method"] == "GET"
    assert get_call["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-7"

    # Second call: POST update with merged body
    post_call = created[0].calls[1]
    assert post_call["method"] == "POST"
    assert post_call["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-7/update"
    post_body = post_call["json"]

    # Overridden fields
    assert post_body["name"] == "New name"
    assert post_body["priority_id"] == 3

    # Preserved from current task
    assert post_body["description"] == "Old desc"
    assert post_body["end_at"] == "2026-05-20T12:00:00Z"
    assert post_body["performers"] == [10117, 42]
    assert post_body["board_column_id"] == 5
    assert post_body["project_id"] == 3
    assert post_body["board_id"] == 10

    # _meta checks
    assert result["_meta"]["merge"] is True
    assert sorted(result["_meta"]["changed_fields"]) == ["name", "priority_id"]
    assert result["_meta"]["previous_values"]["name"] == "Old name"
    assert result["_meta"]["previous_values"]["priority_id"] == 2

    server._reset_shared_client()


def test_task_patch_merge_false_posts_only_provided_fields(fake_setup: dict[str, Any]) -> None:
    """merge=False: POST only the provided fields, no GET."""
    task_patch = server.otask_task_patch
    result = task_patch(
        task_slug="abc-1",
        name="Updated name",
        description="New desc",
        merge=False,
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/update"

    # Only one POST request (no GET)
    client = fake_setup["clients"][-1]
    assert len(client.requests) == 1
    assert client.requests[0]["method"] == "POST"
    assert client.requests[0]["json"] == {"name": "Updated name", "description": "New desc"}

    # _meta checks
    assert result["_meta"]["merge"] is False
    assert sorted(result["_meta"]["changed_fields"]) == ["description", "name"]
    assert "previous_values" not in result["_meta"]


def test_task_patch_no_fields_returns_validation_error(fake_setup: dict[str, Any]) -> None:
    """No updatable fields provided → validation error."""
    task_patch = server.otask_task_patch
    result = task_patch(task_slug="abc-1")

    assert result["ok"] is False
    assert "At least one field" in result["error"]
    assert result["method"] == "POST"

    # No client should have been created (validation fails before _get_client)
    assert len(fake_setup["clients"]) == 0


def test_task_patch_merge_true_includes_changed_fields_and_previous_values(fake_setup: dict[str, Any]) -> None:
    """merge=True returns _meta with changed_fields and previous_values."""
    # First request (GET) returns current task
    # Second request (POST) returns updated task
    fake_setup["response"] = {
        "data": {
            "id": 5,
            "slug": "task-5",
            "name": "Original",
            "description": "Old description",
            "end_at": "2026-06-01T00:00:00Z",
            "priority": {"id": 1, "name": "Low"},
            "performers": [{"id": 10, "full_name": "User A"}],
        }
    }

    task_patch = server.otask_task_patch
    result = task_patch(
        task_slug="task-5",
        end_at="2026-06-15T00:00:00Z",
        performers=[10, 20],
    )

    assert result["ok"] is True
    meta = result["_meta"]
    assert meta["merge"] is True
    assert sorted(meta["changed_fields"]) == ["end_at", "performers"]
    assert meta["previous_values"]["end_at"] == "2026-06-01T00:00:00Z"
    assert meta["previous_values"]["performers"] == [{"id": 10, "full_name": "User A"}]


def test_task_patch_missing_ws_returns_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing workspace slug → _missing_ws_error."""
    config = OtaskConfig(user="user", password="pw", base_url="https://api.test")
    monkeypatch.setattr(server, "_config_factory", lambda: config)

    task_patch = server.otask_task_patch
    result = task_patch(task_slug="abc-1", name="test")

    assert result["ok"] is False
    assert "ws_slug is required" in result["error"]


# ── otask_help tests ─────────────────────────────────────────────────────────


def test_help_exact_topic() -> None:
    result = server.otask_help(topic="payments")

    assert result["topic"] == "payments"
    assert result["guide"]["summary"] == "List, create, and analyze payments."
    assert "otask_payments_list" in result["guide"]["tools"]
    assert len(result["guide"]["tips"]) >= 1
    assert "payments" in result["available_topics"]


def test_help_exact_topic_normalizes_whitespace() -> None:
    result = server.otask_help(topic="  Create Subtask  ")

    assert result["topic"] == "create-subtask"
    assert result["guide"]["summary"] == "Create a subtask and link it to a parent task."


def test_help_all_topics() -> None:
    result = server.otask_help(topic="all")

    assert result["topic"] == "all"
    assert len(result["guide"]) >= 10
    # Each entry has summary and tools
    for name, entry in result["guide"].items():
        assert "summary" in entry
        assert "tools" in entry
    assert result["available_topics"] == list(result["guide"].keys())


def test_help_fuzzy_match() -> None:
    result = server.otask_help(topic="board")

    # "board" is a substring of "boards"
    assert result["topic"] == "boards"
    assert result["guide"]["summary"] == "Work with kanban boards and columns."
    assert "otask_board_snapshot" in result["guide"]["tools"]


def test_help_fuzzy_match_reverse() -> None:
    # A longer input that contains a topic key as substring
    result = server.otask_help(topic="crm-deal-flow")

    assert result["topic"] == "crm-deal"
    assert result["guide"] is not None


def test_help_unknown_returns_available() -> None:
    result = server.otask_help(topic="nonexistent-xyz")

    assert result["topic"] == "nonexistent-xyz"
    assert result["guide"] is None
    assert len(result["available_topics"]) >= 10
    assert "payments" in result["available_topics"]
    assert "boards" in result["available_topics"]


# ---------------------------------------------------------------------------
# otask_workspace_resolve tests
# ---------------------------------------------------------------------------

_WORKSPACE_FIXTURES = {
    "data": [
        {"slug": "097dae87-aaaa-bbbb-cccc-111111111111", "name": "My Workspace"},
        {"slug": "097dae87-aaaa-bbbb-cccc-222222222222", "name": "My Other Space"},
        {"slug": "097dae87-aaaa-bbbb-cccc-333333333333", "name": "Production"},
    ]
}


def test_workspace_resolve_exact(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = server.otask_workspace_resolve(query="My Workspace")

    assert result["ok"] is True
    assert result["resolved"]["slug"] == "097dae87-aaaa-bbbb-cccc-111111111111"
    assert result["resolved"]["name"] == "My Workspace"
    assert result["resolved"]["matched_by"] == "exact"
    assert result["ambiguous"] is False


def test_workspace_resolve_prefix(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = server.otask_workspace_resolve(query="my work")

    assert result["ok"] is True
    assert result["resolved"]["slug"] == "097dae87-aaaa-bbbb-cccc-111111111111"
    assert result["resolved"]["matched_by"] == "prefix"


def test_workspace_resolve_contains(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = server.otask_workspace_resolve(query="other")

    assert result["ok"] is True
    assert result["resolved"]["slug"] == "097dae87-aaaa-bbbb-cccc-222222222222"
    assert result["resolved"]["matched_by"] == "contains"


def test_workspace_resolve_no_match(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = server.otask_workspace_resolve(query="nonexistent")

    assert result["ok"] is False
    assert "No workspace matching" in result["error"]
    assert len(result["available"]) == 3


def test_workspace_resolve_ambiguous(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = server.otask_workspace_resolve(query="my")

    assert result["ok"] is True
    assert result["ambiguous"] is True
    assert len(result["matches"]) == 2
    # "My Workspace" starts with "my" (prefix), "My Other Space" contains "my" → prefix first
    assert result["matches"][0]["matched_by"] == "prefix"


# ---------------------------------------------------------------------------
# otask_payments_summary & enriched otask_payments_list tests
# ---------------------------------------------------------------------------


def _setup_payments_response(
    state: dict[str, Any],
    payments: list[dict[str, Any]] | dict[str, Any],
    categories: list[dict[str, Any]] | None = None,
) -> None:
    """Configure fake_setup state to return specific payment/category data.

    Each call to _get_client creates a new FakeClient.  We assign a sequence
    of responses via a factory so the first client gets payments data and
    the second gets categories data.
    """
    call_index = {"n": 0}
    responses = [payments]
    if categories is not None:
        responses.append(categories)

    class _MultiResponseClient(FakeClient):
        def request(self, method: str, path: str, **kwargs: Any) -> Any:
            idx = call_index["n"]
            call_index["n"] += 1
            if idx < len(responses):
                return responses[idx]
            return responses[-1]

    original_client_factory = state.get("_original_client_factory")

    def _factory(config: Any = None) -> _MultiResponseClient:
        return _MultiResponseClient()

    # Store so we only overwrite once
    if original_client_factory is None:
        state["_original_client_factory"] = True
    import otask_mcp.server as srv

    srv._client_factory = _factory


def test_payments_summary_basic(fake_setup: dict[str, Any]) -> None:
    _setup_payments_response(
        fake_setup,
        payments=[
            {"id": 1, "amount": 1000, "type": 100, "category_id": None},
            {"id": 2, "amount": 500, "type": 200, "category_id": None},
            {"id": 3, "amount": 300, "type": 200, "category_id": None},
        ],
        categories=[],
    )

    result = server.otask_payments_summary()

    assert result["ok"] is True
    assert result["total_income"] == 1000.0
    assert result["total_expense"] == 800.0
    assert result["net"] == 200.0
    assert result["burn_rate"] is None
    assert result["by_category"] == []
    assert result["_meta"]["payments_fetched"] == 3
    assert result["_meta"]["categories_fetched"] == 0


def test_payments_summary_with_categories(fake_setup: dict[str, Any]) -> None:
    _setup_payments_response(
        fake_setup,
        payments=[
            {"id": 1, "amount": 5000, "type": 100, "category_id": 1},
            {"id": 2, "amount": 2000, "type": 200, "category_id": 2},
            {"id": 3, "amount": 1000, "type": 200, "category_id": 2},
            {"id": 4, "amount": 500, "type": 200, "category_id": 3},
        ],
        categories=[
            {"id": 1, "name": "Revenue", "type": "income"},
            {"id": 2, "name": "Salary", "type": "expense"},
            {"id": 3, "name": "Office", "type": "expense"},
        ],
    )

    result = server.otask_payments_summary(
        date_from="2026-01-01",
        date_to="2026-01-31",
    )

    assert result["ok"] is True
    assert result["total_income"] == 5000.0
    assert result["total_expense"] == 3500.0
    assert result["net"] == 1500.0
    assert result["period"] == {"date_from": "2026-01-01", "date_to": "2026-01-31"}
    assert result["burn_rate"] is not None
    assert result["burn_rate"] == round(3500.0 / 30, 2)

    by_cat = {c["id"]: c for c in result["by_category"]}
    assert by_cat[2]["name"] == "Salary"
    assert by_cat[2]["amount"] == 3000.0
    assert by_cat[2]["count"] == 2
    assert by_cat[3]["name"] == "Office"
    assert by_cat[3]["amount"] == 500.0
    assert by_cat[3]["count"] == 1

    assert result["_meta"]["payments_fetched"] == 4
    assert result["_meta"]["categories_fetched"] == 3


def test_payments_list_with_category_name(fake_setup: dict[str, Any]) -> None:
    _setup_payments_response(
        fake_setup,
        payments={
            "data": [
                {"id": 1, "amount": 100, "type": 200, "category_id": 5},
                {"id": 2, "amount": 200, "type": 100, "category_id": 10},
            ],
        },
        categories=[
            {"id": 5, "name": "Hardware", "type": "expense"},
            {"id": 10, "name": "Consulting", "type": "income"},
        ],
    )

    result = server.otask_payments_list(include_category_name=True)

    assert result["ok"] is True
    assert result["_meta"]["category_names_resolved"] is True

    items = result["data"]["data"]
    assert items[0]["category_name"] == "Hardware"
    assert items[1]["category_name"] == "Consulting"


def test_payments_list_max_items(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": [
            {"id": 1, "amount": 100},
            {"id": 2, "amount": 200},
            {"id": 3, "amount": 300},
            {"id": 4, "amount": 400},
            {"id": 5, "amount": 500},
        ]
    }

    result = server.otask_payments_list(max_items=3)

    assert result["ok"] is True
    items = result["data"]["data"]
    assert len(items) == 3
    assert items[0]["id"] == 1
    assert result["_meta"]["max_items_applied"] == 3

