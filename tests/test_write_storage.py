from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Storage write tools
# ---------------------------------------------------------------------------


async def test_storage_create_folder_posts_name_and_optional_parent(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_create_folder(name="Documents", parent_slug="parent-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/create-folder"
    # The implementation does POST create-folder first, then GET browse parent
    # to locate the newly created folder. Check the POST request specifically.
    all_requests = [req for client in fake_setup["clients"] for req in client.requests]
    create_req = next(req for req in all_requests if req["path"].endswith("/create-folder"))
    assert create_req == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/create-folder",
        "params": None,
        "json": {"folderNew": "Documents", "currentFolder": "parent-1"},
    }
    # Also verify that a follow-up GET browse request was made (to resolve new folder slug)
    browse_req = next(req for req in all_requests if "/storages/" in req["path"] and req["method"] == "GET")
    assert browse_req is not None


async def test_storage_create_folder_without_parent(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "meta": {"folder": {"slug": "root-folder-slug"}},
    }
    result = await server.otask_storage_create_folder(name="Root Folder")

    assert result["ok"] is True
    all_requests = [req for client in fake_setup["clients"] for req in client.requests]
    browse_req = next(req for req in all_requests if req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages")
    create_req = next(req for req in all_requests if req["path"].endswith("/create-folder"))
    assert browse_req["method"] == "GET"
    assert create_req["json"] == {
        "folderNew": "Root Folder",
        "currentFolder": "root-folder-slug",
    }


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_storage_create_folder_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_storage_create_folder(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/create-folder"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_storage_upload_uses_media_upload_endpoint(fake_setup: dict[str, Any], tmp_path: Any) -> None:
    test_file = tmp_path / "report.pdf"
    test_file.write_bytes(b"%PDF-1.4 test content")

    result = await server.otask_storage_upload(file_path=str(test_file))

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/upload"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/upload"
    # Verify files was passed
    assert req.get("files") is not None


async def test_storage_upload_uses_folder_endpoint_when_folder_slug_provided(fake_setup: dict[str, Any], tmp_path: Any) -> None:
    test_file = tmp_path / "doc.txt"
    test_file.write_text("hello")

    result = await server.otask_storage_upload(file_path=str(test_file), folder_slug="folder-5")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/folder-5/upload"
    req = last_request(fake_setup)
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/folder-5/upload"


@pytest.mark.parametrize("file_path", [None, "", "   "])
async def test_storage_upload_validates_file_path_required(fake_setup: dict[str, Any], file_path: str | None) -> None:
    result = await server.otask_storage_upload(file_path=file_path)

    assert result["ok"] is False
    assert "file_path" in result["error"]
    assert result["missing_fields"] == ["file_path"]


async def test_storage_upload_validates_file_exists(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_upload(file_path="/nonexistent/file.txt")

    assert result["ok"] is False
    assert "File not found" in result["error"]


async def test_storage_rename_posts_new_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_rename(media_slug="media-7", new_name="Updated Name")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/media-7/editname"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/media-7/editname",
        "params": None,
        "json": {"newName": "Updated Name"},
    }


async def test_storage_rename_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_rename(media_slug="m1", new_name="New", ws_slug="00000000-0000-0000-0000-000000000011")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000011/storages/media/m1/editname"


@pytest.mark.parametrize(
    "kwargs",
    [
        {},  # both missing
        {"media_slug": "m1"},  # new_name missing
        {"new_name": "New"},  # media_slug missing
        {"media_slug": "", "new_name": "New"},  # blank media_slug
        {"media_slug": "m1", "new_name": ""},  # blank new_name
    ],
)
async def test_storage_rename_validates_required_fields(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_storage_rename(**kwargs)

    assert result["ok"] is False
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_storage_delete_sends_ids_in_json_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_delete(media_ids=["slug-10", "slug-20", "slug-30"])

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/destroy"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/destroy",
        "params": None,
        "json": {"lists": ["slug-10", "slug-20", "slug-30"]},
    }


async def test_storage_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_storage_delete(media_ids=["slug-5"], ws_slug="00000000-0000-0000-0000-000000000011")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000011/storages/media/destroy"


@pytest.mark.parametrize("media_ids", [None, []])
async def test_storage_delete_rejects_empty_ids(fake_setup: dict[str, Any], media_ids: list[int] | None) -> None:
    result = await server.otask_storage_delete(media_ids=media_ids)

    assert result["ok"] is False
    assert result["error"] == "media_ids must not be empty"
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/destroy"
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Storage write tools — ws_slug missing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_storage_create_folder, {"name": "Folder"}, "/api/v1/ws/{ws_slug}/storages/media/create-folder"),
        (server.otask_storage_delete, {"media_ids": [1]}, "/api/v1/ws/{ws_slug}/storages/media/destroy"),
    ],
)
async def test_storage_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = await tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] in ("POST", "DELETE")
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


