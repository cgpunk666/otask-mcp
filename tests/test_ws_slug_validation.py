"""Local ws_slug UUID validation — no oTask HTTP for human-readable names."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from otask_mcp.server_core import validate_ws_slug


def test_validate_ws_slug_rejects_human_name() -> None:
    err = validate_ws_slug("test workspace")
    assert err is not None
    assert "UUID" in err


def test_validate_ws_slug_accepts_uuid() -> None:
    assert validate_ws_slug("866076a5-0711-4045-8b42-00d5b1e6f70c") is None


async def test_articles_list_invalid_ws_slug_no_api_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """Human workspace name → invalid_ws_slug locally; client.request never runs."""

    config = OtaskConfig(user="user", password="pw", base_url="https://api.test")
    requests_log: list[dict[str, object]] = []

    class TrackingClient:
        def __enter__(self) -> TrackingClient:
            return self

        def __exit__(self, *exc: object) -> None:
            pass

        async def login(self) -> dict[str, str]:
            return {"token": "t", "refresh_token": "r", "status_join_team": True}

        async def request(self, method: str, path: str, **kwargs: object) -> dict[str, object]:
            requests_log.append({"method": method, "path": path, **kwargs})
            return {"data": []}

        def close(self) -> None:
            pass

    monkeypatch.setattr(server, "_config_factory", lambda: config)
    monkeypatch.setattr(server, "_client_factory", lambda _c=None: TrackingClient())
    monkeypatch.setattr(server, "_get_client", lambda _c=None: TrackingClient())

    result = await server.otask_articles_list(ws_slug="test workspace")

    assert result["ok"] is False
    assert result.get("error_code") == "invalid_ws_slug"
    assert "UUID" in result["error"]
    assert result.get("alternative_tool") == "otask_teams_list"
    assert requests_log == []
