from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request


async def test_crm_funnels_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnels_list(ws_slug="00000000-0000-0000-0000-000000000012")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/funnels"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/funnels", "params": None}


async def test_crm_funnel_statuses_list_posts_compact_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_statuses_list(funnel_id=5, include_archive=False)

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/statuses"
    assert result["params"] == {"funnel_id": 5, "include_archive": False}
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/statuses",
        "params": None,
        "json": {"funnel_id": 5, "include_archive": False},
    }


async def test_crm_deals_list_posts_filters_to_funnel_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deals_list(funnel="7", page=2, per_page=25, query="лид", status_id="new")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/7/deals/list"
    assert result["params"] == {"page": 2, "per_page": 25, "query": "лид", "status_id": "new"}
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/7/deals/list",
        "params": None,
        "json": {"page": 2, "per_page": 25, "query": "лид", "status_id": "new"},
    }


async def test_crm_deals_compact_list_extracts_nested_deals_and_preserves_cyrillic(fake_setup: dict[str, Any]) -> None:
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

    result = await server.otask_crm_deals_compact_list(funnel=7, query="Ромашка", include_raw=True)

    assert result["ok"] is True
    assert result["params"] == {"query": "Ромашка"}
    assert result["data"]["count"] == 1
    assert result["_meta"] == {"meta": {"current_page": 1, "total": 1}}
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


async def test_crm_contacts_list_compacts_contacts_and_body(fake_setup: dict[str, Any]) -> None:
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

    result = await server.otask_crm_contacts_list(page=1, per_page=10, query="Елена")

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


async def test_crm_companies_list_compacts_companies_and_can_include_raw(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"companies": [{"id": 31, "title": "ООО Василёк", "phone": "+7000"}]}

    result = await server.otask_crm_companies_list(query="Василёк", include_raw=True)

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
            "website": None,
        }
    ]
    assert result["data"]["raw"] == fake_setup["response"]


async def test_task_get_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_get("task-1", ws_slug="00000000-0000-0000-0000-000000000003")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000003/tasks/task-1"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000003/tasks/task-1", "params": None}


async def test_task_list_get_children_uses_task_get_subtasks_source(monkeypatch: pytest.MonkeyPatch) -> None:
    server._shared_client = None
    server._shared_client_key = None

    class ChildFallbackClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.requests: list[dict[str, Any]] = []

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if method == "POST" and path.endswith("/tasks/list/get-children"):
                body = kwargs.get("json") or {}
                if body.get("task_slug") == "root":
                    return {
                        "data": {
                            "tasks": [
                                {"id": 2, "slug": "child-1", "name": "Child 1", "parent_id": 1},
                                {"id": 3, "slug": "child-2", "name": "Child 2", "parent_id": 1},
                            ]
                        }
                    }
            return {"data": {"tasks": []}}

    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    client = ChildFallbackClient(config)

    monkeypatch.setattr(server, "_config_factory", lambda: config)
    monkeypatch.setattr(server, "_client_factory", lambda _cfg=None: client)

    result = await server.otask_task_list_get_children(task_slug="root")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/list/get-children"
    assert "data" in result
    assert any(
        req["method"] == "POST" and req["path"].endswith("/tasks/list/get-children")
        and (req.get("json") or {}).get("task_slug") == "root"
        for req in client.requests
    )
    server._shared_client = None
    server._shared_client_key = None


async def test_task_tree_depth_limit_and_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    server._shared_client = None
    server._shared_client_key = None

    class TreeClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.requests: list[dict[str, Any]] = []

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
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

    result = await server.otask_task_tree(task_slug="root", depth=2)

    assert result["ok"] is True
    assert result["data"]["counters"] == {"total": 3, "open": 2, "done": 1}
    assert [child["slug"] for child in result["data"]["root"]["children"]] == ["child-done", "child-open"]
    assert not any((req.get("json") or {}).get("task_slug") == "child-open" for req in client.requests)
    server._shared_client = None
    server._shared_client_key = None


async def test_task_tree_include_done_false_filters_done_nodes(monkeypatch: pytest.MonkeyPatch) -> None:
    server._shared_client = None
    server._shared_client_key = None

    class TreeClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.requests: list[dict[str, Any]] = []

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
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

    result = await server.otask_task_tree(task_slug="root", depth=3, include_done=False)

    assert result["ok"] is True
    assert [child["slug"] for child in result["data"]["root"]["children"]] == ["child-open"]
    assert [child["slug"] for child in result["data"]["root"]["children"][0]["children"]] == ["grand-open"]
    assert result["data"]["counters"] == {"total": 3, "open": 3, "done": 0}
    server._shared_client = None
    server._shared_client_key = None


async def test_task_tree_validates_depth(fake_setup: dict[str, Any]) -> None:
    low = await server.otask_task_tree(task_slug="root", depth=0)
    high = await server.otask_task_tree(task_slug="root", depth=7)

    assert low["ok"] is False
    assert low["error"] == "depth must be >= 1"
    assert low["field"] == "depth"
    assert high["ok"] is False
    assert high["error"] == "depth must be <= 6"
    assert high["field"] == "depth"


async def test_global_search_requires_query_param_and_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_global_search("needle")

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
async def test_workspace_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any], tool: Any, args: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = await tool(**args)

    assert result["ok"] is False
    assert "ws_slug is required" in result["error"]
    assert result["method"] == "GET"
    assert fake_setup["clients"] == []


async def test_crm_workspace_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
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
        result = await tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert result["method"] == method

    assert fake_setup["clients"] == []


async def test_api_error_is_returned_with_endpoint_metadata(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=500, method="GET", path="/api/v1/teams", body={"message": "boom"})

    result = await server.otask_teams_list()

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

# ---------------------------------------------------------------------------
# CRM deal get (read)
# ---------------------------------------------------------------------------


async def test_crm_deal_get_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_get("deal-42", ws_slug="00000000-0000-0000-0000-000000000012")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/deals/deal-42"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/deals/deal-42", "params": None}


async def test_crm_deal_get_defaults_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_get("deal-7")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals/deal-7"


