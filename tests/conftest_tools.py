"""Shared fixtures and helpers for otask tool read/write tests."""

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

WRITE_DEFAULT_RESPONSE: dict[str, Any] = {"ok": True, "id": 1}
READ_DEFAULT_RESPONSE: dict[str, Any] = {"data": [{"id": 1}]}
TEST_WS_SLUG = "00000000-0000-0000-0000-000000000001"


class FakeClient:
    def __init__(
        self,
        response: Any = None,
        error: OtaskAPIError | None = None,
        login_response: dict[str, Any] | None = None,
        *,
        default_response: dict[str, Any] | None = None,
    ) -> None:
        fallback = default_response if default_response is not None else READ_DEFAULT_RESPONSE
        self.response = response if response is not None else fallback
        self.error = error
        self.login_response = login_response or {
            "token": "secret-token",
            "refresh_token": "secret-refresh",
            "status_join_team": True,
        }
        self.requests: list[dict[str, Any]] = []
        self.login_called = False
        self.closed = False

    async def __aenter__(self) -> FakeClient:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        self.closed = True

    async def close(self) -> None:
        self.closed = True

    async def login(self) -> dict[str, Any]:
        self.login_called = True
        if self.error:
            raise self.error
        return self.login_response

    async def request(
        self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any
    ) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if self.error:
            raise self.error
        return self.response


def _default_response_for_module(module_name: str) -> dict[str, Any]:
    base = module_name.rsplit(".", 1)[-1]
    if base.startswith("test_write_"):
        return WRITE_DEFAULT_RESPONSE
    return READ_DEFAULT_RESPONSE


@pytest.fixture()
def fake_setup(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    default_response = _default_response_for_module(request.module.__name__)
    state: dict[str, Any] = {
        "config": OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001"),
        "default_response": default_response,
    }
    clients: list[FakeClient] = []

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> FakeClient:
        client = FakeClient(
            response=state.get("response"),
            error=state.get("error"),
            login_response=state.get("login_response"),
            default_response=state["default_response"],
        )
        clients.append(client)
        state["last_config"] = config
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    state["clients"] = clients
    return state


def last_request(state: dict[str, Any]) -> dict[str, Any]:
    return state["clients"][-1].requests[-1]
