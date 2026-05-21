"""Tests for storage create-folder body mapping (#12)."""

from otask_mcp.tools._storage_helpers import build_storage_create_folder_body


def test_folder_body_uses_api_keys_with_parent():
    body = build_storage_create_folder_body(
        name="[MCP-TEST] folder",
        parent_slug="2a30a9e3-0638-4939-a2e0-6f189dd4db63",
    )
    assert body == {
        "currentFolder": "2a30a9e3-0638-4939-a2e0-6f189dd4db63",
        "folderNew": "[MCP-TEST] folder",
    }


def test_folder_body_root_without_parent():
    body = build_storage_create_folder_body(name="root-folder")
    assert body == {"folderNew": "root-folder"}
    assert "currentFolder" not in body
