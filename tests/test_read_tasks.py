from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request


async def test_tasks_list_uses_expected_filters(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tasks_list(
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


async def test_tasks_list_accepts_limit_and_page_aliases(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tasks_list(limit=5, page=2)

    assert result["ok"] is True
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks",
        "params": {"page": 2, "per_page": 5},
    }


async def test_tasks_compact_list_accepts_limit_and_page_aliases(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tasks_compact_list(limit=5, page=2)

    assert result["ok"] is True
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks",
        "params": {"page": 2, "per_page": 5},
    }


async def test_tasks_compact_list_extracts_nested_tasks_and_preserves_cyrillic(fake_setup: dict[str, Any]) -> None:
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

    result = await server.otask_tasks_compact_list(performer=10117, date_from="2026-05-20", date_to="2026-05-20", per_page=25)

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
            "board_column_id": None,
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
    assert result["_meta"]["pagination"] == {"page": 1, "total": 1, "fetched_pages": 1}
    assert "????" not in repr(result)
    assert "raw" not in result["data"]
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks",
        "params": {"per_page": 25, "performer": 10117, "end_at_from": "2026-05-20", "end_at_to": "2026-05-20"},
    }


async def test_tasks_compact_list_can_include_raw_response(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"data": [{"id": 1, "title": "Raw task"}], "links": {"next": None}}

    result = await server.otask_tasks_compact_list(include_raw=True)

    assert result["data"]["count"] == 1
    assert result["data"]["items"][0]["title"] == "Raw task"
    assert result["data"]["items"][0]["column_name"] is None
    assert result["data"]["items"][0]["status_name"] is None
    assert result["data"]["raw"] == fake_setup["response"]
    assert result["_meta"]["meta"]["links"] == {"next": None}
    assert result["_meta"]["pagination"] == {"has_more": False, "fetched_pages": 1}


async def test_tasks_compact_list_strict_performer_filters_out_non_assignee(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "Mine", "performers": [{"id": 10977, "full_name": "Andrey"}]},
                {"id": 2, "slug": "b", "name": "Not mine", "performers": [{"id": 101, "full_name": "Other"}]},
            ]
        }
    }

    result = await server.otask_tasks_compact_list(performer=10977, strict_performer=True)

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert [x["slug"] for x in result["data"]["items"]] == ["a"]


async def test_tasks_for_member_resolves_string_performer_and_returns_compact_items(monkeypatch: pytest.MonkeyPatch) -> None:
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

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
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

    tasks_for_member = getattr(server, "otask_tasks_for_member")
    result = await tasks_for_member(performer="alice@example.com", open_only=True, max_items=5)

    assert result["ok"] is True
    assert result["filters"]["performer"] == 10117
    assert result["member_resolution"]["email"] == "alice@example.com"
    assert result["data"]["count"] == 1
    assert result["data"]["aggregates"] == {"by_project": {"Argument": 1}, "by_column": {"In progress": 1}}
    assert created[0].calls[0]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members"
    assert created[0].calls[1]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks"
    assert created[0].calls[1]["params"]["status_id"] == "active"
    server._reset_shared_client()


async def test_tasks_for_member_strict_performer_filters_tasks(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "a", "name": "Mine", "performers": [{"id": 10977, "full_name": "Andrey"}]},
                {"id": 2, "slug": "b", "name": "Not mine", "performers": [{"id": 101, "full_name": "Other"}]},
            ]
        }
    }

    tasks_for_member = getattr(server, "otask_tasks_for_member")
    result = await tasks_for_member(performer=10977)

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert [x["slug"] for x in result["data"]["items"]] == ["a"]


async def test_tasks_for_member_prefers_project_board_scoping(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 5, "slug": "board-task", "name": "Board task", "performers": [{"id": 42, "full_name": "M"}]}
            ]
        }
    }

    tasks_for_member = getattr(server, "otask_tasks_for_member")
    result = await tasks_for_member(performer=42, project="proj-1", board="kanban", include_subtasks=True, open_only=True)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/kanban"
    assert last_request(fake_setup)["params"] == {"performer": 42, "separate_subtasks": True, "status_id": "active"}


async def test_tasks_for_member_validates_and_caps_max_items(fake_setup: dict[str, Any]) -> None:
    tasks_for_member = getattr(server, "otask_tasks_for_member")
    bad = await tasks_for_member(performer=1, max_items=0)
    assert bad["ok"] is False
    assert bad["field"] == "max_items"

    fake_setup["response"] = {"data": {"tasks": []}}
    capped = await tasks_for_member(performer=1, max_items=999)
    assert capped["ok"] is True
    assert capped["filters"]["max_items"] == 500


async def test_tasks_compact_list_auto_paginates_with_max_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    server._reset_shared_client()
    pages = {
        1: {"data": {"tasks": [{"id": 1, "slug": "p1"}, {"id": 2, "slug": "p1-2"}]}},
        2: {"data": {"tasks": [{"id": 3, "slug": "p2"}]}},
    }

    class PagingClient:
        def __init__(self, *args, **kwargs):
            self.calls = []

        async def request(self, method: str, path: str, params=None, json=None):
            self.calls.append({"method": method, "path": path, "params": params, "json": json})
            page = int((params or {}).get("page", 1))
            return pages.get(page, {"data": {"tasks": []}})

        def close(self) -> None:
            return None

    created: list[PagingClient] = []

    def client_factory(config: OtaskConfig | None = None) -> PagingClient:
        client = PagingClient(config)
        created.append(client)
        return client

    monkeypatch.setattr(server, "OtaskClient", PagingClient)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", client_factory)
    monkeypatch.setenv("OTASK_DEFAULT_WS_SLUG", "00000000-0000-0000-0000-000000000001")

    result = await server.otask_tasks_compact_list(page=1, per_page=2, max_pages=3)

    assert result["ok"] is True
    assert [x["slug"] for x in result["data"]["items"]] == ["p1", "p1-2", "p2"]
    assert result["_meta"]["pagination"] == {"fetched_pages": 2}


async def test_tasks_compact_list_enriches_column_and_status_from_alternate_fields(fake_setup: dict[str, Any]) -> None:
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

    result = await server.otask_tasks_compact_list()

    item = result["data"]["items"][0]
    assert item["status"] == {"id": 9, "name": "В работе"}
    assert item["column"] == {"id": None, "name": "Review"}
    assert item["status_name"] == "В работе"
    assert item["column_name"] == "Review"


async def test_tasks_compact_list_enriches_from_state_and_task_column_shapes(fake_setup: dict[str, Any]) -> None:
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

    result = await server.otask_tasks_compact_list()

    item = result["data"]["items"][0]
    assert item["status"] == {"id": 11, "name": "Ready"}
    assert item["column"] == {"id": 12, "name": "Backlog"}
    assert item["status_name"] == "Ready"
    assert item["column_name"] == "Backlog"


async def test_tasks_compact_list_pagination_normalizes_meta_and_pagination_shapes(fake_setup: dict[str, Any]) -> None:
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

    result = await server.otask_tasks_compact_list(page=3, per_page=50)

    assert result["_meta"]["pagination"] == {
        "page": 3,
        "per_page": 50,
        "total": 120,
        "last_page": 5,
        "has_more": True,
        "fetched_pages": 1,
    }


async def test_tasks_compact_list_validates_max_pages(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tasks_compact_list(max_pages=0)

    assert result["ok"] is False
    assert result["error"] == "max_pages must be >= 1."
    assert result["field"] == "max_pages"


async def test_tasks_digest_sections_present_and_bounded(fake_setup: dict[str, Any]) -> None:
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

    result = await getattr(server, "otask_tasks_digest")(limit_per_section=2)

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


async def test_tasks_digest_validates_limit(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tasks_digest(limit_per_section=0)

    assert result["ok"] is False
    assert result["error"] == "limit_per_section must be >= 1"
    assert result["field"] == "limit_per_section"


async def test_workspace_overview_shape_counts_and_samples(monkeypatch: pytest.MonkeyPatch) -> None:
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

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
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

    result = await server.otask_workspace_overview(sample_limit=2)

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


async def test_workspace_overview_validates_sample_limit(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_workspace_overview(sample_limit=0)

    assert result["ok"] is False
    assert result["error"] == "sample_limit must be >= 1"
    assert result["field"] == "sample_limit"


