from __future__ import annotations

import json
import logging
import re
from typing import Any, cast

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from otask_mcp.structured_logging import ensure_correlation_id


class _OkClient:
    def request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        return {"method": method, "path": path, "kwargs": kwargs}


class _ErrClient:
    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        raise OtaskAPIError(
            status_code=404,
            method=method,
            path=path,
            body={"message": "Not Found", "authorization": "Bearer SECRET", "password": "pw"},
        )


def _config() -> OtaskConfig:
    return OtaskConfig(
        user="user@example.com",
        password="super-secret",
        base_url="https://api.test",
        default_ws_slug="workspace-main",
        timeout=15,
    )


def test_correlation_id_generated_when_missing() -> None:
    cid = ensure_correlation_id(None, {}, {"foo": "bar"})
    assert re.fullmatch(r"[0-9a-f\-]{36}", cid)


def test_correlation_id_preserved_when_provided() -> None:
    provided = "corr-fixed-123"
    cid = ensure_correlation_id({"correlation_id": provided})
    assert cid == provided


def test_do_request_logs_structured_success(caplog: Any) -> None:
    caplog.set_level(logging.INFO, logger="otask_mcp")

    data, err = server._do_request(
        cast(Any, _OkClient()),
        _config(),
        "GET",
        "/api/v1/ws/workspace-main/projects/all",
        params={"correlation_id": "cid-abc"},
        ws_slug="workspace-main",
    )

    assert err is None
    assert data is not None

    record = next(r for r in caplog.records if "otask.api.request" in r.getMessage())
    payload = json.loads(record.getMessage())
    assert payload["timestamp"]
    assert payload["level"] == "INFO"
    assert payload["event"] == "otask.api.request"
    assert payload["path"] == "/api/v1/ws/workspace-main/projects/all"
    assert payload["ws_slug"] == "wo***in"
    assert payload["correlation_id"] == "cid-abc"
    assert payload["status"] == "ok"
    assert payload["duration_ms"] >= 0
    assert payload["error_code"] is None


def test_do_request_logs_structured_error_without_secret_leakage(caplog: Any) -> None:
    caplog.set_level(logging.INFO, logger="otask_mcp")

    _data, err = server._do_request(
        cast(Any, _ErrClient()),
        _config(),
        "GET",
        "/api/v1/ws/workspace-main/projects/missing",
        ws_slug="workspace-main",
        correlation_id="corr-keep",
    )

    assert err is not None

    record = next(r for r in caplog.records if "otask.api.request" in r.getMessage())
    payload = json.loads(record.getMessage())
    assert payload["level"] == "ERROR"
    assert payload["event"] == "otask.api.request"
    assert payload["correlation_id"] == "corr-keep"
    assert payload["status"] == "error"
    assert payload["error_code"] == "not_found"

    combined = "\n".join(r.getMessage() for r in caplog.records).lower()
    assert "bearer secret" not in combined
    assert "super-secret" not in combined
    assert "password" not in combined
