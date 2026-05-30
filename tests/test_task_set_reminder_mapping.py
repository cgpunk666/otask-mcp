"""Tests for remind_at → date mapping in otask_task_set_reminder (FIX-A)."""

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
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import WRITE_DEFAULT_RESPONSE, FakeClient, last_request


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(
            user="user",
            password="pw",
            base_url="https://api.test",
            default_ws_slug="00000000-0000-0000-0000-000000000001",
        )
    }
    clients: list[FakeClient] = []

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> FakeClient:
        client = FakeClient(
            response=state.get("response"),
            error=state.get("error"),
            default_response=WRITE_DEFAULT_RESPONSE,
        )
        clients.append(client)
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    state["clients"] = clients
    return state


def test_task_set_reminder_maps_remind_at_to_date(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"ok": True}

    result = server.otask_task_set_reminder(
        task_slug="abc-1",
        remind_at="2026-06-01T10:00:00",
    )

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"date": "2026-06-01", "time": "10:00"}
    assert "remind_at" not in (req.get("json") or {})
    assert req.get("data") is None
