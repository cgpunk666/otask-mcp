from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server
from otask_mcp.client import OtaskAPIError, OtaskClient
from otask_mcp.config import OtaskConfig


class MockAsyncTransport(httpx.AsyncBaseTransport):
    def __init__(self, handler: Any) -> None:
        self.handler = handler
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request, self.requests)


def _auth_header(request: httpx.Request) -> str | None:
    return request.headers.get("Authorization")


def test_config_has_credentials_with_api_token_only() -> None:
    config = OtaskConfig(api_token="secret-token", base_url="https://api.test")

    assert config.has_credentials is True
    assert config.uses_api_token is True
    assert "secret-token" not in repr(config)


async def test_client_uses_api_token_without_login() -> None:
    def handler(request: httpx.Request, _requests: list[httpx.Request]) -> httpx.Response:
        assert _auth_header(request) == "Bearer static-token"
        return httpx.Response(200, json={"teams": []})

    transport = MockAsyncTransport(handler)
    config = OtaskConfig(api_token="static-token", base_url="https://api.test")
    client = OtaskClient(config, transport=transport)

    assert client.token == "static-token"
    data = await client.request("GET", "/api/v1/teams")
    assert data == {"teams": []}
    assert all("/auth/login" not in req.url.path for req in transport.requests)


async def test_client_401_with_api_token_only_raises_clear_error() -> None:
    call_count = 0

    def handler(request: httpx.Request, _requests: list[httpx.Request]) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        assert _auth_header(request) == "Bearer expired-token"
        return httpx.Response(401, json={"message": "Unauthenticated."})

    transport = MockAsyncTransport(handler)
    config = OtaskConfig(api_token="expired-token", base_url="https://api.test")
    client = OtaskClient(config, transport=transport)

    with pytest.raises(OtaskAPIError) as exc_info:
        await client.request("GET", "/api/v1/teams")

    assert exc_info.value.status_code == 401
    assert "OTASK_API_TOKEN was rejected" in exc_info.value.message
    assert call_count == 1
    assert all("/auth/login" not in req.url.path for req in transport.requests)


async def test_client_401_with_api_token_and_password_retries_login() -> None:
    def handler(request: httpx.Request, requests: list[httpx.Request]) -> httpx.Response:
        if request.url.path.endswith("/auth/login"):
            assert request.method == "POST"
            return httpx.Response(200, json={"token": "fresh-token"})
        if len(requests) == 1:
            assert _auth_header(request) == "Bearer stale-token"
            return httpx.Response(401, json={"message": "Unauthenticated."})
        assert _auth_header(request) == "Bearer fresh-token"
        return httpx.Response(200, json={"ok": True})

    transport = MockAsyncTransport(handler)
    config = OtaskConfig(
        api_token="stale-token",
        user="user@example.com",
        password="pw",
        base_url="https://api.test",
    )
    client = OtaskClient(config, transport=transport)

    data = await client.request("GET", "/api/v1/teams")
    assert data == {"ok": True}
    assert any(req.url.path.endswith("/auth/login") for req in transport.requests)


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(api_token="configured-token", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    }
    clients: list[Any] = []

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> Any:
        client = OtaskClient(
            config or state["config"],
            transport=MockAsyncTransport(lambda *_: httpx.Response(200, json={})),
        )
        clients.append(client)
        state["last_config"] = config
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    state["clients"] = clients
    return state


async def test_auth_status_reports_api_token_mode_without_login(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_auth_status()

    assert result["ok"] is True
    assert result["method"] == "CONFIG"
    assert result["endpoint"] == "OTASK_API_TOKEN"
    assert result["data"]["auth_mode"] == "api_token"
    assert result["data"]["authenticated"] is True
    assert result["data"]["api_token_configured"] is True
    assert "configured-token" not in repr(result)
    assert fake_setup["clients"] == []


async def test_auth_status_missing_credentials_mentions_api_token(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(base_url="https://api.test")

    result = await server.otask_auth_status()

    assert result["ok"] is False
    assert "OTASK_API_TOKEN" in result["error"]
    assert result["data"]["credentials_configured"] is False
    assert fake_setup["clients"] == []
