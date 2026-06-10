"""Async OtaskClient retry/login semantics."""

from __future__ import annotations

import asyncio
import random
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.client import OtaskClient
from otask_mcp.config import OtaskConfig


class MockAsyncTransport(httpx.AsyncBaseTransport):
    def __init__(self, handler: Any) -> None:
        self.handler = handler
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request, self.requests)


async def test_async_client_429_retries_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    # Pin random so sleep values are deterministic for the assertion
    monkeypatch.setattr(random, "random", lambda: 0.5)

    attempts = 0

    def handler(_request: httpx.Request, _requests: list[httpx.Request]) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(429, json={"message": "rate limited"})
        return httpx.Response(200, json={"ok": True})

    client = OtaskClient(
        OtaskConfig(api_token="tok", base_url="https://api.test"),
        transport=MockAsyncTransport(handler),
    )

    data = await client.request("GET", "/api/v1/teams")
    assert data == {"ok": True}
    assert attempts == 3
    # With jitter formula 1.0 * 2^n * (0.5 + random) and random() pinned to 0.5:
    # retry 0 → 1.0 * 1 * 1.0 = 1.0
    # retry 1 → 1.0 * 2 * 1.0 = 2.0
    assert sleeps == [1.0, 2.0]


async def test_async_client_5xx_get_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    attempts = 0

    def handler(_request: httpx.Request, _requests: list[httpx.Request]) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, json={"message": "busy"})
        return httpx.Response(200, json={"items": []})

    config = OtaskConfig(api_token="tok", base_url="https://api.test", max_retries=2)
    client = OtaskClient(config, transport=MockAsyncTransport(handler))

    data = await client.request("GET", "/api/v1/ws/ws/tasks")
    assert data == {"items": []}
    assert attempts == 2
    assert len(sleeps) == 1


async def test_async_client_login_required_when_no_token() -> None:
    def handler(request: httpx.Request, _requests: list[httpx.Request]) -> httpx.Response:
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(200, json={"token": "session-token"})
        assert request.headers.get("Authorization") == "Bearer session-token"
        return httpx.Response(200, json={"ok": True})

    config = OtaskConfig(user="u@example.com", password="pw", base_url="https://api.test")
    client = OtaskClient(config, transport=MockAsyncTransport(handler))

    data = await client.request("GET", "/api/v1/teams")
    assert data == {"ok": True}
    assert client.token == "session-token"
