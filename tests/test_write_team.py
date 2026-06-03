from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Team/Workspace write tools
# ---------------------------------------------------------------------------


async def test_member_invite_posts_emails_and_role(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_invite(emails=["alice@example.com", "bob@example.com"], role_id=3)

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/invite"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/invite",
        "params": None,
        "json": {"emails": ["alice@example.com", "bob@example.com"], "role_id": 3},
    }


async def test_member_invite_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_invite(emails=["x@y.z"], ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/members/invite"


async def test_member_invite_omits_none_role_id(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_invite(emails=["x@y.z"])

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {"emails": ["x@y.z"]}


async def test_member_invite_rejects_empty_emails(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_invite(emails=[])

    assert result["ok"] is False
    assert result["error"] == "emails must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/invite"
    assert fake_setup["clients"] == []


async def test_member_change_role_posts_member_and_role(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_change_role(member_id=42, role_id=5)

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/change-role"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/change-role",
        "params": None,
        "json": {"member_id": 42, "role_id": 5},
    }


async def test_member_change_role_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_change_role(member_id=1, role_id=2, ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/members/change-role"


async def test_member_remove_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_remove(member_id=99)

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/99/destroy"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/members/99/destroy",
        "params": None,
    }


async def test_member_remove_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_member_remove(member_id=7, ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/members/7/destroy"


async def test_role_create_posts_name_and_permissions(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_role_create(name="Developer", permissions=["tasks.read", "tasks.write"])

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/roles/create"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/roles/create",
        "params": None,
        "json": {"name": "Developer", "permissions": ["tasks.read", "tasks.write"]},
    }


async def test_role_create_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_role_create(name="Admin", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/roles/create"


async def test_role_create_omits_none_permissions(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_role_create(name="Viewer")

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {"name": "Viewer"}


@pytest.mark.parametrize("kwargs", [{"name": ""}, {"name": " "}])
async def test_role_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_role_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/roles/create"
    assert result["missing_fields"] == ["name"]
    assert "name is required" in result["error"]
    assert fake_setup["clients"] == []


async def test_team_write_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_member_invite, {"emails": ["a@b.c"]}, "/api/v1/ws/{ws_slug}/members/invite"),
        (server.otask_member_change_role, {"member_id": 1, "role_id": 2}, "/api/v1/ws/{ws_slug}/members/change-role"),
        (server.otask_member_remove, {"member_id": 1}, "/api/v1/ws/{ws_slug}/members/{member_id}/destroy"),
        (server.otask_role_create, {"name": "Role"}, "/api/v1/ws/{ws_slug}/roles/create"),
    ]

    for tool, args, endpoint in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
        assert result["method"] in ("POST", "DELETE")
        assert result["endpoint"] == endpoint
        assert fake_setup["clients"] == []


