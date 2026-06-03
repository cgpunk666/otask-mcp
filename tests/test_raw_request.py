"""Unit tests for otask_raw_request guardrails (issue coverage gaps §2, WP8)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from tests.conftest_tools import last_request


def _enable_raw_request(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = replace(fake_setup["config"], enable_raw_request=True)


async def test_raw_request_disabled_by_default(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_raw_request(
        method="GET",
        path="/api/v1/ws/main/projects",
    )

    assert result["ok"] is False
    assert "OTASK_ENABLE_RAW_REQUEST=1" in result["error"]
    assert fake_setup["clients"] == []


async def test_raw_request_sends_allowed_get_when_enabled(fake_setup: dict[str, Any]) -> None:
    _enable_raw_request(fake_setup)
    fake_setup["response"] = {"data": []}

    result = await server.otask_raw_request(
        method="get",
        path="/api/v1/ws/main/projects",
        params={"page": 1},
    )

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"] == "/api/v1/ws/main/projects"
    assert req["params"] == {"page": 1}


async def test_raw_request_posts_json_body_when_enabled(fake_setup: dict[str, Any]) -> None:
    _enable_raw_request(fake_setup)

    result = await server.otask_raw_request(
        method="POST",
        path="/api/v1/ws/main/tasks/create",
        json_body={"name": "Probe"},
    )

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {"name": "Probe"}


@pytest.mark.parametrize(
    ("method", "path", "error_fragment"),
    [
        ("TRACE", "/api/v1/ws/main/projects", "Unsupported raw request method"),
        ("GET", "https://evil.test/api/v1/ws/main/projects", "relative /api/v1/ path"),
        ("GET", "/v1/ws/main/projects", "relative /api/v1/ path"),
        ("GET", "//evil.test/api/v1/ws/main/projects", "relative /api/v1/ path"),
    ],
)
async def test_raw_request_rejects_invalid_method_or_path(
    fake_setup: dict[str, Any],
    method: str,
    path: str,
    error_fragment: str,
) -> None:
    _enable_raw_request(fake_setup)

    result = await server.otask_raw_request(method=method, path=path)

    assert result["ok"] is False
    assert error_fragment in result["error"]
    assert fake_setup["clients"] == []


async def test_raw_request_propagates_api_error(fake_setup: dict[str, Any]) -> None:
    _enable_raw_request(fake_setup)
    fake_setup["error"] = OtaskAPIError(
        status_code=403,
        method="GET",
        path="/api/v1/ws/main/statistics",
        message="forbidden",
    )

    result = await server.otask_raw_request(method="GET", path="/api/v1/ws/main/statistics")

    assert result["ok"] is False
    assert result["status_code"] == 403
