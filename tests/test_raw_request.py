from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import endpoints, server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig


class FakeClient:
    def __init__(self, response: Any = None, error: OtaskAPIError | None = None) -> None:
        self.response = response if response is not None else {"data": {"id": 1}}
        self.error = error
        self.requests: list[dict[str, Any]] = []
        self.closed = False

    def __enter__(self) -> "FakeClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.closed = True

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if self.error:
            raise self.error
        return self.response


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(
            user="user",
            password="pw",
            base_url="https://api.test",
            default_ws_slug="main",
            enable_raw_request=False,
        )
    }
    clients: list[FakeClient] = []

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> FakeClient:
        client = FakeClient(response=state.get("response"), error=state.get("error"))
        clients.append(client)
        state["last_config"] = config
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    state["clients"] = clients
    return state


def last_request(state: dict[str, Any]) -> dict[str, Any]:
    return state["clients"][-1].requests[-1]


def enable_raw(state: dict[str, Any]) -> None:
    state["config"] = OtaskConfig(
        user="user",
        password="pw",
        base_url="https://api.test",
        default_ws_slug="main",
        enable_raw_request=True,
    )


def test_raw_request_disabled_by_default_does_not_create_client(fake_setup: dict[str, Any]) -> None:
    result = server.otask_raw_request("GET", "/api/v1/teams")

    assert result["ok"] is False
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/teams"
    assert "disabled" in result["error"]
    assert fake_setup["clients"] == []


def test_raw_request_can_be_enabled_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OTASK_ENABLE_RAW_REQUEST", "1")
    config = OtaskConfig.from_env()

    assert config.enable_raw_request is True


def test_raw_request_rejects_disallowed_method_before_client(fake_setup: dict[str, Any]) -> None:
    enable_raw(fake_setup)

    result = server.otask_raw_request("OPTIONS", "/api/v1/teams")

    assert result["ok"] is False
    assert result["method"] == "OPTIONS"
    assert "Unsupported" in result["error"]
    assert fake_setup["clients"] == []


@pytest.mark.parametrize("path", ["/api/v2/teams", "api/v1/teams", "http://evil.test/api/v1/teams", "https://evil.test/api/v1/teams", "//evil.test/api/v1/teams"])
def test_raw_request_rejects_invalid_paths_before_client(fake_setup: dict[str, Any], path: str) -> None:
    enable_raw(fake_setup)

    result = server.otask_raw_request("GET", path)

    assert result["ok"] is False
    assert result["method"] == "GET"
    assert result["endpoint"] == path
    assert "/api/v1/" in result["error"]
    assert fake_setup["clients"] == []


def test_raw_request_success_uses_auth_and_normalized_envelope(fake_setup: dict[str, Any]) -> None:
    enable_raw(fake_setup)
    fake_setup["response"] = {"ok": True, "items": [1]}

    result = server.otask_raw_request(
        "post",
        "/api/v1/ws/main/example",
        params={"page": 1, "omit": None},
        json_body={"name": "x"},
    )

    assert result == {
        "ok": True,
        "method": "POST",
        "endpoint": "/api/v1/ws/main/example",
        "data": {"ok": True, "items": [1]},
    }
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/example",
        "params": {"page": 1},
        "json": {"name": "x"},
        "auth": True,
    }


def test_raw_request_api_error_is_normalized(fake_setup: dict[str, Any]) -> None:
    enable_raw(fake_setup)
    fake_setup["error"] = OtaskAPIError(status_code=404, method="GET", path="/api/v1/missing", body={"message": "nope"})

    result = server.otask_raw_request("GET", "/api/v1/missing")

    assert result == {
        "ok": False,
        "error": "oTask API request failed",
        "status_code": 404,
        "method": "GET",
        "path": "/api/v1/missing",
        "body": {"message": "nope"},
        "endpoint": "/api/v1/missing",
        "error_code": "not_found",
        "detail": {
            "method": "GET",
            "endpoint": "/api/v1/missing",
            "path": "/api/v1/missing",
            "body": {"message": "nope"},
            "error_code": "not_found",
        },
    }


def test_raw_request_signature_does_not_accept_files(fake_setup: dict[str, Any]) -> None:
    enable_raw(fake_setup)

    with pytest.raises(TypeError):
        server.otask_raw_request("POST", "/api/v1/upload", files={"file": b"x"})  # type: ignore[call-arg]

    assert fake_setup["clients"] == []


def test_endpoint_search_query_returns_local_catalog_results() -> None:
    result = server.otask_endpoint_search("projects/all")

    assert result["ok"] is True
    assert result["method"] == "LOCAL"
    assert result["endpoint"] == "otask_endpoints.json"
    assert result["data"]
    assert result["data"][0] == {
        "title": "Получить список всех проектов #1",
        "method": "GET",
        "path": "/api/v1/ws/{ws_slug}/projects/all",
        "section": "Проекты",
    }


def test_endpoint_search_section_filter_and_limit_clamp() -> None:
    result = server.otask_endpoint_search("/api/v1/", section="Проекты", limit=500)

    assert result["ok"] is True
    assert len(result["data"]) == 50
    assert {item["section"] for item in result["data"]} == {"Проекты"}


def test_endpoint_search_limit_clamps_to_minimum() -> None:
    result = server.otask_endpoint_search("/api/v1/", limit=0)

    assert result["ok"] is True
    assert len(result["data"]) == 1


def test_endpoint_search_does_not_require_credentials_or_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_config_factory", lambda: (_ for _ in ()).throw(AssertionError("config not needed")))
    monkeypatch.setattr(server, "_client_factory", lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("network not allowed")))

    result = server.otask_endpoint_search("глобальный")

    assert result["ok"] is True


def test_endpoint_search_does_not_match_method_or_optional_id_slug(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        endpoints,
        "load_endpoint_catalog",
        lambda: [{"id": "needle", "slug": "needle", "section": "S", "title": "Title", "method": "GET", "path": "/api/v1/x"}],
    )

    assert endpoints.search_endpoints("GET") == []
    assert endpoints.search_endpoints("needle") == []


def test_endpoint_search_preserves_optional_id_slug(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        endpoints,
        "load_endpoint_catalog",
        lambda: [{"id": 7, "slug": "abc", "section": "S", "title": "Needle", "method": "GET", "path": "/api/v1/x"}],
    )

    result = endpoints.search_endpoints("needle")

    assert result == [{"title": "Needle", "method": "GET", "path": "/api/v1/x", "section": "S", "id": 7, "slug": "abc"}]
