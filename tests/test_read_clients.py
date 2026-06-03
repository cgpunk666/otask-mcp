from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Clients read tools
# ---------------------------------------------------------------------------


async def test_clients_list_uses_expected_endpoint_and_filters(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_clients_list(page=2, per_page=10, search="Acme")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients",
        "params": {"page": 2, "per_page": 10, "search": "Acme"},
    }


async def test_clients_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_clients_list(ws_slug="00000000-0000-0000-0000-000000000004")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/clients"


async def test_clients_list_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_clients_list()

    assert result["ok"] is True
    assert last_request(fake_setup)["params"] == {}


async def test_clients_list_falls_back_to_all_on_404(monkeypatch: pytest.MonkeyPatch) -> None:
    class ClientsFallbackClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.requests: list[dict[str, Any]] = []

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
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

    result = await server.otask_clients_list(search="Acme")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients/all"
    assert result.get("fallback") is True
    assert result.get("fallback_from") == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients"
    assert any(req["path"].endswith("/clients") for req in client.requests)
    assert any(req["path"].endswith("/clients/all") for req in client.requests)


