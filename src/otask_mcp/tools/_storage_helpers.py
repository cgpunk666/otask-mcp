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


def normalize_optional_storage_slug(value: str | None) -> str | None:
    """Return a stripped storage slug or ``None`` when empty/whitespace."""

    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def build_storage_upload_file_variants(*, filename: str, file_bytes: bytes) -> list[dict[str, tuple[str, bytes]]]:
    """Return multipart field-name variants accepted by different oTask builds."""

    file_tuple = (filename, file_bytes)
    return [
        {"file": file_tuple},
        {"media": file_tuple},
        {"files[]": file_tuple},
    ]
