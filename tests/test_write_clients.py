from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Clients write tools
# ---------------------------------------------------------------------------


async def test_client_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_client_create(
        name="Acme Corp",
        email="info@acme.test",
        phone="+1234567890",
        company_name="Acme International",
        description="Big client",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients/create"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients/create",
        "params": None,
        "json": {
            "name": "Acme Corp",
            "email": "info@acme.test",
            "phone": "+1234567890",
            "company_name": "Acme International",
            "description": "Big client",
        },
    }


async def test_client_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_client_create(name="Simple Client")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple Client"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_client_create_validates_name_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_client_create(**kwargs)

    assert result["ok"] is False
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_client_update_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_client_update(
        "client-42",
        name="Updated Client",
        email="new@acme.test",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients/client-42/update"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients/client-42/update",
        "params": None,
        "json": {"name": "Updated Client", "email": "new@acme.test"},
    }


async def test_client_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_client_update("client-1", ws_slug="00000000-0000-0000-0000-000000000004", description="New desc")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/clients/client-1/update"


async def test_client_update_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_client_update("client-1")

    assert result["ok"] is False
    assert result["error"] == "Client update body must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients/client-1/update"
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Clients write tools — ws_slug missing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_client_create, {"name": "Test"}, "/api/v1/ws/{ws_slug}/clients/create"),
        (server.otask_client_update, {"client_slug": "cl-1", "name": "Test"}, "/api/v1/ws/{ws_slug}/clients/{client_slug}/update"),
    ],
)
async def test_clients_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = await tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] == "POST"
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


