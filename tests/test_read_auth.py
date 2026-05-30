from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig

from tests.conftest_tools import last_request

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

