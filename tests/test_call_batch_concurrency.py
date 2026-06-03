"""otask_call_batch concurrent execution."""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server
from otask_mcp.config import OtaskConfig


class SlowFakeClient:
    def __init__(self) -> None:
        self.active = 0
        self.max_active = 0
        self.requests: list[dict[str, Any]] = []

    async def close(self) -> None:
        return None

    async def login(self) -> dict[str, Any]:
        return {"token": "t"}

    async def request(self, method: str, path: str, **kwargs: Any) -> Any:
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        self.requests.append({"method": method, "path": path, **kwargs})
        await asyncio.sleep(0.05)
        self.active -= 1
        return {"path": path, "ok": True}


@pytest.fixture()
def batch_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    server._reset_shared_client()
    state: dict[str, Any] = {
        "config": OtaskConfig(
            api_token="tok",
            base_url="https://api.test",
            default_ws_slug="00000000-0000-0000-0000-000000000001",
        )
    }
    shared_client = SlowFakeClient()
    clients: list[SlowFakeClient] = [shared_client]

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(_config: OtaskConfig | None = None) -> SlowFakeClient:
        return shared_client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", client_factory)
    state["clients"] = clients
    state["client"] = shared_client
    return state


async def test_call_batch_runs_concurrently_and_preserves_order(batch_setup: dict[str, Any]) -> None:
    calls = [
        {
            "tool_name": "otask_global_search",
            "args": {"query": "a", "ws_slug": "00000000-0000-0000-0000-000000000001"},
        },
        {
            "tool_name": "otask_global_search",
            "args": {"query": "b", "ws_slug": "00000000-0000-0000-0000-000000000001"},
        },
        {
            "tool_name": "otask_global_search",
            "args": {"query": "c", "ws_slug": "00000000-0000-0000-0000-000000000001"},
        },
        {
            "tool_name": "otask_global_search",
            "args": {"query": "d", "ws_slug": "00000000-0000-0000-0000-000000000001"},
        },
        {
            "tool_name": "otask_global_search",
            "args": {"query": "e", "ws_slug": "00000000-0000-0000-0000-000000000001"},
        },
        {
            "tool_name": "otask_global_search",
            "args": {"query": "f", "ws_slug": "00000000-0000-0000-0000-000000000001"},
        },
    ]

    started = time.perf_counter()
    result = await server.otask_call_batch(calls=calls)
    elapsed = time.perf_counter() - started

    assert result["ok"] is True
    assert result["count"] == 6
    assert result["errors"] == 0
    assert [item["tool_name"] for item in result["results"]] == ["otask_global_search"] * 6

    client = batch_setup["client"]
    assert client.max_active >= 2
    # Sequential would be ~0.3s (6 * 0.05); concurrent should be noticeably less.
    assert elapsed < 0.25
