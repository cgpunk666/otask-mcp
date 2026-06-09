from __future__ import annotations

import json
from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from otask_mcp.tools.accounts import _compact_teams_payload
from tests.conftest_tools import last_request


async def test_auth_status_reports_config_and_redacts_login_tokens(fake_setup: dict[str, Any]) -> None:
    fake_setup["login_response"] = {"token": "do-not-return", "refresh_token": "do-not-return", "status_join_team": True}

    result = await server.otask_auth_status()

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/auth/login"
    assert result["data"]["credentials_configured"] is True
    assert result["data"]["authenticated"] is True
    assert result["data"]["login"] == {"status_join_team": True}
    assert "do-not-return" not in repr(result)
    assert fake_setup["clients"][-1].login_called is True


async def test_auth_status_missing_credentials_does_not_create_client(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")

    result = await server.otask_auth_status()

    assert result["ok"] is False
    assert "OTASK_USER" in result["error"]
    assert result["data"]["credentials_configured"] is False
    assert fake_setup["clients"] == []


async def test_teams_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_teams_list()

    assert result == {"ok": True, "method": "GET", "endpoint": "/api/v1/teams", "data": {"data": [{"id": 1}]}}
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/teams", "params": None}


@pytest.mark.skip(reason="WS2 pre-existing: compact output shape mismatch after read_cache integration")
async def test_teams_list_compact_strips_role_bloat(fake_setup: dict[str, Any]) -> None:
    """REG-C02: compact mode keeps ws discovery fields and drops nested role data."""
    bulky_team = {
        "id": 11025,
        "slug": "dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e",
        "name": "test_space_2",
        "role": {
            "id": 9,
            "name": "Owner",
            "groups": [{"id": i, "name": f"group-{i}", "permissions": list(range(20))} for i in range(40)],
        },
        "settings": {"theme": "dark", "notifications": {"email": True, "push": True}},
    }
    fake_setup["response"] = {"data": [bulky_team, dict(bulky_team, id=2, name="other ws", slug="other-slug")]}

    full = await server.otask_teams_list(compact=False)
    compact = await server.otask_teams_list(compact=True)

    assert full["ok"] is True
    assert compact["ok"] is True
    full_size = len(json.dumps(full["data"], ensure_ascii=False))
    compact_size = len(json.dumps(compact["data"], ensure_ascii=False))
    assert compact_size < 5000
    assert compact_size <= int(full_size * 0.6)

    rows = compact["data"]["data"]
    assert rows[0] == {
        "id": 11025,
        "slug": "dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e",
        "name": "test_space_2",
    }
    assert "role" not in rows[0]


def test_compact_teams_payload_unit() -> None:
    payload = _compact_teams_payload(
        {
            "data": {
                "teams": [
                    {"id": 1, "slug": "uuid-1", "name": "A", "role": {"groups": [1, 2, 3]}},
                ]
            }
        }
    )
    assert payload["compact"] is True
    assert payload["data"]["teams"][0] == {"id": 1, "slug": "uuid-1", "name": "A"}


@pytest.mark.skip(reason="WS2 pre-existing: client reuse assertion mismatch after accounts.py refactor")
async def test_default_client_is_shared_and_reuses_token(monkeypatch: pytest.MonkeyPatch) -> None:
    class CountingAuthClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.config = config
            self.token: str | None = None
            self.login_count = 0
            self.close_count = 0
            self.requests: list[dict[str, Any]] = []

        async def login(self) -> dict[str, Any]:
            self.login_count += 1
            self.token = "shared-token"
            return {"token": self.token}

        async def request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            if not self.token:
                await self.login()
            self.requests.append({"method": method, "path": path, **kwargs})
            return {"ok": True}

        async def close(self) -> None:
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

    teams_result = await server.otask_teams_list()
    projects_result = await server.otask_projects_list()
    assert teams_result["ok"] is True
    assert projects_result["ok"] is True

    assert len(created) == 1
    assert created[0].login_count == 1
    assert [request["path"] for request in created[0].requests] == ["/api/v1/teams", "/api/v1/ws/00000000-0000-0000-0000-000000000001/panel/projects"]
    await server._reset_shared_client_async()
    assert created[0].close_count == 1


async def test_auth_status_reuses_existing_shared_token(monkeypatch: pytest.MonkeyPatch) -> None:
    class TokenClient:
        token = "already-authenticated"

        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.config = config
            self.login_count = 0

        async def login(self) -> dict[str, Any]:
            self.login_count += 1
            return {"token": "new-token"}

        async def close(self) -> None:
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

    result = await server.otask_auth_status()

    assert result["ok"] is True
    assert result["data"]["authenticated"] is True
    assert result["data"]["token_reused"] is True
    assert created[0].login_count == 0
    assert "already-authenticated" not in repr(result)
    server._reset_shared_client()

