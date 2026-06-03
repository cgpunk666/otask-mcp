from __future__ import annotations

from typing import Any

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Team/Workspace read tools
# ---------------------------------------------------------------------------


async def test_members_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_members_list(page=2, per_page=10, search="alice")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/members",
        "params": {"page": 2, "per_page": 10, "search": "alice"},
    }


async def test_members_list_defaults_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_members_list()

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members"
    assert last_request(fake_setup)["params"] == {}


async def test_members_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_members_list(ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/members"


async def test_member_get_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_get(42)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/42/info"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/42/info", "params": None}


async def test_member_get_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_get(7, ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/members/7/info"


async def test_member_resolve_exact_match_returns_resolved(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "members": [
                {"id": 1, "name": "Alice Jones", "email": "alice@example.com", "slug": "alice"},
                {"id": 2, "name": "Alicia", "email": "alicia@example.com", "slug": "alicia"},
            ]
        }
    }

    result = await server.otask_member_resolve(query="alice@example.com")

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


async def test_member_resolve_ambiguous_match_sets_ambiguous_true(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "members": [
                {"id": 10, "name": "Alice Jones", "email": "alice.j@example.com", "slug": "alice-jones"},
                {"id": 11, "name": "Alice Smith", "email": "alice.s@example.com", "slug": "alice-smith"},
            ]
        }
    }

    result = await server.otask_member_resolve(query="alice")

    assert result["ok"] is True
    assert result["data"]["resolved"] is None
    assert result["data"]["ambiguous"] is True
    assert len(result["data"]["matches"]) == 2


async def test_member_resolve_not_found_returns_empty_matches(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"data": {"members": []}}

    result = await server.otask_member_resolve(query="nobody")

    assert result["ok"] is True
    assert result["data"] == {"resolved": None, "matches": [], "ambiguous": False}


async def test_member_resolve_validates_query(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_resolve(query="   ")

    assert result["ok"] is False
    assert result["error"] == "query must not be empty"
    assert result["field"] == "query"
    assert fake_setup["clients"] == []


async def test_roles_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_roles_list()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/roles"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/roles", "params": None}


async def test_roles_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_roles_list(ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/roles"


async def test_workspace_statistics_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_workspace_statistics()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/statistics"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/statistics", "params": None}


async def test_workspace_statistics_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_workspace_statistics(ws_slug="00000000-0000-0000-0000-000000000017")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000017/statistics"


async def test_team_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_members_list, {}),
        (server.otask_member_get, {"member_id": 1}),
        (server.otask_roles_list, {}),
        (server.otask_workspace_statistics, {}),
    ]

    for tool, args in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert result["method"] == "GET"

    assert fake_setup["clients"] == []


