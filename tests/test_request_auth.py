"""Tests for HTTP pass-through bearer auth."""

from __future__ import annotations

import os

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from otask_mcp.config import OtaskConfig
from otask_mcp.request_auth import (
    OtaskBearerMiddleware,
    get_request_bearer_token,
    http_auth_mode,
    parse_bearer_header,
)


async def _echo(_request: Request) -> PlainTextResponse:
    token = get_request_bearer_token()
    return PlainTextResponse(token or "none")


@pytest.fixture
def auth_app(monkeypatch: pytest.MonkeyPatch) -> Starlette:
    monkeypatch.setenv("OTASK_HTTP_AUTH_MODE", "pass_through")
    app = Starlette(routes=[Route("/mcp", _echo)])
    return OtaskBearerMiddleware(app)


def test_parse_bearer_header() -> None:
    assert parse_bearer_header("Bearer abc123") == "abc123"
    assert parse_bearer_header("Basic x") is None
    assert parse_bearer_header(None) is None


def test_pass_through_requires_bearer(auth_app: Starlette) -> None:
    client = TestClient(auth_app)
    response = client.get("/mcp")
    assert response.status_code == 401
    assert response.json()["error"] == "missing_otask_bearer"


def test_pass_through_sets_context(auth_app: Starlette) -> None:
    client = TestClient(auth_app)
    response = client.get("/mcp", headers={"Authorization": "Bearer tok-xyz"})
    assert response.status_code == 200
    assert response.text == "tok-xyz"


def test_config_from_env_uses_request_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OTASK_HTTP_AUTH_MODE", "pass_through")
    monkeypatch.setenv("OTASK_USER", "user@example.com")
    monkeypatch.setenv("OTASK_PASSWORD", "secret")
    monkeypatch.setenv("OTASK_API_TOKEN", "env-token")

    from otask_mcp import request_auth

    token = request_auth._otask_bearer_token.set("request-token")
    try:
        config = OtaskConfig.from_env()
        assert config.api_token == "request-token"
        assert config.user is None
        assert config.password is None
    finally:
        request_auth._otask_bearer_token.reset(token)


def test_http_auth_mode_default_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OTASK_HTTP_AUTH_MODE", raising=False)
    assert http_auth_mode() == "env"
