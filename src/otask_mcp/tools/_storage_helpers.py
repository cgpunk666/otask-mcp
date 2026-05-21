"""Shared storage request body helpers."""

from __future__ import annotations

from typing import Any


def build_storage_create_folder_body(
    *,
    name: str,
    parent_slug: str | None = None,
) -> dict[str, Any]:
    """Map MCP folder params to oTask API body keys."""

    body: dict[str, Any] = {"folderNew": name}
    if parent_slug is not None:
        body["currentFolder"] = parent_slug
    return body
