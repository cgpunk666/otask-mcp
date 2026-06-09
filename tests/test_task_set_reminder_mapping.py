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
from otask_mcp.client import OtaskAPIError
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


async def test_task_set_reminder_maps_remind_at_to_date(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"ok": True}

    result = await server.otask_task_set_reminder(
        task_slug="abc-1",
        remind_at="2026-06-01T10:00:00",
    )

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req.get("json") is None
    assert req["data"] == {"date": "01.06.2026", "time": "10:00"}


async def test_task_set_reminder_accepts_date_alias(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"ok": True}

    result = await server.otask_task_set_reminder(task_slug="abc-1", date="2026-06-02")

    assert result["ok"] is True
    assert last_request(fake_setup)["data"] == {"date": "02.06.2026"}


async def test_task_set_reminder_upstream_422_includes_meta(fake_setup: dict[str, Any]) -> None:
    reminder_error = OtaskAPIError(
        status_code=422,
        method="POST",
        path="/api/v1/ws/test/tasks/abc-1/reminder",
        body={
            "message": "Дата обязательна для заполнения",
            "errors": {"date": ["Дата обязательна для заполнения"]},
        },
        message="validation failed",
    )
    fake_setup["error"] = reminder_error

    result = await server.otask_task_set_reminder(
        task_slug="abc-1",
        remind_at="2026-06-01T10:00:00",
    )

    assert result["ok"] is False
    assert result["_meta"]["upstream_bug"] is True
    assert result["_meta"]["ui_only_until_upstream_fix"] is True
    assert "UI only" in result["_meta"]["note"] or "UI-only" in result["_meta"]["note"]
    assert len(result["_meta"]["attempts"]) == 4
    assert "ui" in result["hint"].casefold()
    assert result.get("alternative_tool") is None
    assert len(fake_setup["clients"][0].requests) == 4
