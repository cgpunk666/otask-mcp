from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request


async def test_projects_list_defaults_workspace_and_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_projects_list(query="roadmap", page=2, per_page=None, tag_ids=[1, 2], is_regular=False)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/panel/projects"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/panel/projects",
        "params": {"query": "roadmap", "is_regular": False, "tag_ids": [1, 2], "page": 2},
    }


async def test_projects_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_projects_list(ws_slug="00000000-0000-0000-0000-000000000002", sort_field="created_at", sort_type="desc")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/panel/projects"
    assert last_request(fake_setup)["params"] == {"sort_field": "created_at", "sort_type": "desc"}


async def test_project_get_uses_summary_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_get("proj-1")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/summary"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/summary", "params": None}


async def test_project_boards_list_uses_catalog_endpoint(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "boards": [{"id": 10, "slug": "kanban", "name": "Kanban", "position": 1, "columns": []}],
        },
    }
    result = await server.otask_project_boards_list("proj-1")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards", "params": None}


async def test_project_boards_compact_list_extracts_embedded_columns(fake_setup: dict[str, Any]) -> None:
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

    result = await server.otask_project_boards_compact_list("proj-1", include_raw=True)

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


async def test_project_board_tasks_list_uses_catalog_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_board_tasks_list("proj-1", "kanban")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban", "params": None}


async def test_project_board_tasks_list_can_return_compact_filtered_items(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "A", "performers": [{"id": 10977, "full_name": "Andrey"}]},
                {"id": 2, "slug": "b", "name": "B", "performers": [{"id": 55, "full_name": "Other"}]},
            ]
        }
    }

    result = await server.otask_project_board_tasks_list("proj-1", "kanban", performer=10977, strict_performer=True)

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert [x["slug"] for x in result["data"]["items"]] == ["a"]
    assert result["filters"] == {"performer": 10977, "strict_performer": True}


async def test_board_snapshot_baseline_returns_bounded_items(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 3, "slug": "c", "name": "Task C", "column_name": "Review"},
                {"id": 1, "slug": "a", "name": "Task A", "column_name": "Backlog"},
                {"id": 2, "slug": "b", "name": "Task B", "column_name": "Backlog"},
            ]
        }
    }

    result = await server.otask_board_snapshot("proj-1", "kanban", group_by_column=False, max_items=2)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban"
    assert result["data"]["count"] == 2
    assert result["data"]["total_before_limit"] == 3
    assert result["data"]["truncated"] is True
    assert [item["slug"] for item in result["data"]["items"]] == ["a", "b"]


async def test_board_snapshot_groups_items_by_column(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "Task A", "column_name": "Backlog"},
                {"id": 2, "slug": "b", "name": "Task B", "column_name": "Review"},
                {"id": 3, "slug": "c", "name": "Task C", "column_name": "Backlog"},
            ]
        }
    }

    result = await server.otask_board_snapshot("proj-1", "kanban")

    assert result["ok"] is True
    assert [bucket["column_key"] for bucket in result["data"]["columns"]] == ["name:Backlog", "name:Review"]
    assert [bucket["count"] for bucket in result["data"]["columns"]] == [2, 1]
    assert [[item["slug"] for item in bucket["items"]] for bucket in result["data"]["columns"]] == [["a", "c"], ["b"]]


async def test_board_snapshot_strict_performer_filters_items(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "Mine", "performers": [{"id": 10977, "full_name": "Andrey"}]},
                {"id": 2, "slug": "b", "name": "Other", "performers": [{"id": 55, "full_name": "Other"}]},
            ]
        }
    }

    result = await server.otask_board_snapshot("proj-1", "kanban", performer=10977, strict_performer=True, group_by_column=False)

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert [item["slug"] for item in result["data"]["items"]] == ["a"]
    assert result["data"]["filters"] == {"performer": 10977, "strict_performer": True, "group_by_column": False}

class FakeClient404Boards:
    """Client that returns 404 for /boards endpoint and a project summary for /summary."""

    def __init__(self, summary_response: dict[str, Any]) -> None:
        self.summary_response = summary_response
        self.requests: list[dict[str, Any]] = []
        self.login_called = False

    def __enter__(self) -> "FakeClient404Boards":
        return self

    def __exit__(self, *exc_info: object) -> None:
        pass

    async def login(self) -> dict[str, Any]:
        self.login_called = True
        return {"token": "fake"}

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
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


async def test_project_boards_list_falls_back_to_project_summary_on_404(monkeypatch: pytest.MonkeyPatch) -> None:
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

    result = await server.otask_project_boards_list("proj-1")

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


async def test_project_boards_list_returns_error_when_not_404(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=500, method="GET", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards", body={"message": "boom"})

    result = await server.otask_project_boards_list("proj-1")

    assert result["ok"] is False
    assert result["status_code"] == 500
    assert "fallback" not in result


async def test_project_boards_list_fallback_returns_error_when_summary_also_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")

    def config_factory() -> OtaskConfig:
        return config

    class DoubleFailClient:
        def __enter__(self) -> "DoubleFailClient":
            return self

        def __exit__(self, *exc_info: object) -> None:
            pass

        async def login(self) -> dict[str, Any]:
            return {"token": "fake"}

        async def request(self, method: str, path: str, **kwargs: Any) -> Any:
            if "/boards" in path and "/summary" not in path:
                raise OtaskAPIError(status_code=404, method=method, path=path, body={"message": "Неизвестный тип"})
            raise OtaskAPIError(status_code=500, method=method, path=path, body={"message": "also broken"})

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", lambda cfg: DoubleFailClient())

    result = await server.otask_project_boards_list("proj-1")

    # Returns the original 404 error when fallback also fails
    assert result["ok"] is False
    assert result["status_code"] == 404
    assert "fallback" not in result


async def test_project_boards_compact_list_falls_back_to_project_summary_on_404(monkeypatch: pytest.MonkeyPatch) -> None:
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

    result = await server.otask_project_boards_compact_list("proj-1")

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


async def test_project_boards_compact_list_fallback_can_include_raw(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = {
        "data": {
            "id": 1,
            "name": "My Project",
            "boards": [{"id": 10, "slug": "kanban", "name": "Kanban", "position": 1, "columns": []}],
        },
    }
    _patch_404_boards(monkeypatch, summary)

    result = await server.otask_project_boards_compact_list("proj-1", include_raw=True)

    assert result["ok"] is True
    assert result["fallback"] is True
    assert result["data"]["count"] == 1
    assert result["data"]["raw"]["boards"][0]["slug"] == "kanban"


# ---------------------------------------------------------------------------
# otask_project_statistics / otask_project_tasks / otask_project_summary
# otask_board_tasks — read tools
# ---------------------------------------------------------------------------


async def test_project_statistics_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_statistics("proj-1")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/statistics"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/statistics",
        "params": None,
    }


async def test_project_statistics_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_statistics("proj-1", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/projects/proj-1/statistics"


async def test_project_tasks_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_tasks("proj-1", page=2, per_page=10)

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/tasks"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/tasks",
        "params": {"page": 2, "per_page": 10},
    }


async def test_project_tasks_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_tasks("proj-1")

    assert result["ok"] is True
    assert last_request(fake_setup)["params"] == {}


async def test_project_tasks_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_tasks("proj-1", ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/tasks"


async def test_project_summary_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_summary("proj-1")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/summary"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/summary",
        "params": None,
    }


async def test_project_summary_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_summary("proj-1", ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/summary"


async def test_board_tasks_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_board_tasks("proj-1", "kanban")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban",
        "params": None,
    }


async def test_board_tasks_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_board_tasks("proj-1", "kanban", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/projects/proj-1/boards/kanban"


async def test_project_and_board_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_project_statistics, {"project_slug": "proj-1"}),
        (server.otask_project_tasks, {"project_slug": "proj-1"}),
        (server.otask_project_summary, {"project_slug": "proj-1"}),
        (server.otask_board_tasks, {"project_slug": "proj-1", "board_slug": "kanban"}),
    ]

    for tool, args in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert fake_setup["clients"] == []


