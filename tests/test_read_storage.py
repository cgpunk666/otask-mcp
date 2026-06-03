from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Storage read tools
# ---------------------------------------------------------------------------


async def test_storage_browse_root_uses_storages_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_browse()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages",
        "params": None,
    }


async def test_storage_browse_folder_uses_folder_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_browse(folder_slug="folder-42")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/folder-42"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/folder-42",
        "params": None,
    }


async def test_storage_browse_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_browse(ws_slug="00000000-0000-0000-0000-000000000004")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/storages"


async def test_storage_browse_folder_with_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_browse(ws_slug="00000000-0000-0000-0000-000000000004", folder_slug="f1")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/storages/f1"


async def test_storage_download_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_download(media_slug="media-7")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/media-7/download"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/media-7/download",
        "params": None,
    }


async def test_storage_download_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_download(media_slug="m1", ws_slug="00000000-0000-0000-0000-000000000011")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000011/storages/media/m1/download"


@pytest.mark.parametrize("media_slug", [None, "", "   "])
async def test_storage_download_validates_media_slug_required(fake_setup: dict[str, Any], media_slug: str | None) -> None:
    result = await server.otask_storage_download(media_slug=media_slug)

    assert result["ok"] is False
    assert "media_slug" in result["error"]
    assert result["missing_fields"] == ["media_slug"]


async def test_storage_browse_returns_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")
    result = await server.otask_storage_browse()

    assert result["ok"] is False
    assert "ws_slug is required" in result["error"]
    assert result["method"] == "GET"


async def test_storage_download_returns_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")
    result = await server.otask_storage_download(media_slug="x")

    assert result["ok"] is False
    assert "ws_slug is required" in result["error"]
    assert result["method"] == "GET"


async def test_finance_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_payments_list, {}),
        (server.otask_payment_categories_list, {}),
        (server.otask_payment_analytics, {}),
    ]

    for tool, args in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert result["method"] == "GET"

    assert fake_setup["clients"] == []


