from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.client import OtaskAPIError, OtaskClient
from otask_mcp.config import OtaskConfig


def make_client(handler: httpx.MockTransport) -> OtaskClient:
    return OtaskClient(
        OtaskConfig(user="user@example.test", password="secret", base_url="https://api.test", timeout=5),
        transport=handler,
    )


def request_json(request: httpx.Request) -> Any:
    return json.loads(request.content.decode())


def test_config_from_env_reads_values_without_repr_leaking_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OTASK_USER", "person@example.test")
    monkeypatch.setenv("OTASK_PASSWORD", "super-secret")
    monkeypatch.setenv("OTASK_BASE_URL", "https://example.test/")
    monkeypatch.setenv("OTASK_DEFAULT_WS_SLUG", "main-ws")
    monkeypatch.setenv("OTASK_TIMEOUT", "12.5")

    config = OtaskConfig.from_env()

    assert config.user == "person@example.test"
    assert config.password == "super-secret"
    assert config.base_url == "https://example.test"
    assert config.default_ws_slug == "main-ws"
    assert config.timeout == 12.5
    assert config.has_credentials is True
    assert "person@example.test" not in repr(config)
    assert "super-secret" not in repr(config)


def test_config_from_env_defaults_and_missing_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "OTASK_USER",
        "OTASK_PASSWORD",
        "OTASK_BASE_URL",
        "OTASK_DEFAULT_WS_SLUG",
        "OTASK_TIMEOUT",
    ):
        monkeypatch.delenv(name, raising=False)

    config = OtaskConfig.from_env()

    assert config.user is None
    assert config.password is None
    assert config.base_url == "https://api.otask.ru"
    assert config.default_ws_slug is None
    assert config.timeout == 30.0
    assert config.has_credentials is False


def test_login_posts_credentials_and_stores_token_in_memory() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.method == "POST"
        assert request.url.path == "/api/v1/auth/login"
        assert request_json(request) == {"email": "user@example.test", "password": "secret"}
        return httpx.Response(200, json={"token": "abc123", "refresh_token": "refresh"})

    with make_client(httpx.MockTransport(handler)) as client:
        body = client.login()

    assert body["token"] == "abc123"
    assert len(seen) == 1
    assert client.token == "abc123"


def test_request_lazily_logs_in_and_injects_bearer_auth() -> None:
    calls: list[tuple[str, str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path, request.headers.get("Authorization")))
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"token": "token-one"})
        assert request.url.path == "/api/v1/teams"
        assert request.headers["Authorization"] == "Bearer token-one"
        return httpx.Response(200, json={"data": [{"id": 1, "name": "Team"}]})

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.request("GET", "/api/v1/teams")

    assert result == {"data": [{"id": 1, "name": "Team"}]}
    assert calls == [
        ("POST", "/api/v1/auth/login", None),
        ("GET", "/api/v1/teams", "Bearer token-one"),
    ]


def test_request_relogs_in_once_after_401_and_retries_original_request() -> None:
    login_count = 0
    data_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal login_count, data_count
        if request.url.path == "/api/v1/auth/login":
            login_count += 1
            return httpx.Response(200, json={"token": f"token-{login_count}"})
        if request.url.path == "/api/v1/ws/main/tasks":
            data_count += 1
            if data_count == 1:
                assert request.headers["Authorization"] == "Bearer token-1"
                return httpx.Response(401, json={"message": "expired"})
            assert request.headers["Authorization"] == "Bearer token-2"
            return httpx.Response(200, json={"data": ["ok"]})
        raise AssertionError(f"unexpected path {request.url.path}")

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.request("GET", "/api/v1/ws/main/tasks")

    assert result == {"data": ["ok"]}
    assert login_count == 2
    assert data_count == 2
    assert client.token == "token-2"


def test_api_error_includes_normalized_status_method_path_and_body_summary() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"token": "token"})
        return httpx.Response(422, json={"message": "invalid", "field": "name"})

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(OtaskAPIError) as exc_info:
            client.request("POST", "/api/v1/ws/main/tasks/create", json={"name": ""})

    assert exc_info.value.to_dict() == {
        "ok": False,
        "error": "oTask API request failed",
        "status_code": 422,
        "method": "POST",
        "path": "/api/v1/ws/main/tasks/create",
        "body": {"message": "invalid", "field": "name"},
    }


def test_api_error_redacts_sensitive_response_body_keys() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"token": "token"})
        return httpx.Response(
            500,
            json={
                "message": "boom",
                "token": "leaked-token",
                "refresh_token": "leaked-refresh",
                "nested": {"password": "leaked-password", "safe": "value"},
            },
        )

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(OtaskAPIError) as exc_info:
            client.request("GET", "/api/v1/me")

    assert exc_info.value.to_dict()["body"] == {
        "message": "boom",
        "token": "[REDACTED]",
        "refresh_token": "[REDACTED]",
        "nested": {"password": "[REDACTED]", "safe": "value"},
    }


def test_missing_credentials_fail_before_network_call() -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    client = OtaskClient(OtaskConfig(base_url="https://api.test"), transport=httpx.MockTransport(handler))
    with pytest.raises(OtaskAPIError) as exc_info:
        client.request("GET", "/api/v1/teams")

    assert called is False
    assert exc_info.value.status_code is None
    assert "OTASK_USER" in exc_info.value.message
