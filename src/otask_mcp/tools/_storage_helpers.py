"""Shared storage request body helpers."""

from __future__ import annotations

from typing import Any


def extract_storage_root_folder_slug(data: Any) -> str | None:
    """Extract workspace root storage folder slug from browse response."""

    if not isinstance(data, dict):
        return None

    candidates: list[Any] = [data]
    nested = data.get("data")
    if isinstance(nested, dict):
        candidates.append(nested)

    for payload in candidates:
        meta = payload.get("meta")
        if isinstance(meta, dict):
            folder = meta.get("folder")
            if isinstance(folder, dict):
                slug = folder.get("slug")
                if isinstance(slug, str) and slug.strip():
                    return slug.strip()

        folder = payload.get("folder")
        if isinstance(folder, dict):
            slug = folder.get("slug")
            if isinstance(slug, str) and slug.strip():
                return slug.strip()

    return None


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


def split_media_identifiers(
    media_ids: list[int] | list[str],
) -> tuple[list[str], list[str]]:
    """Split media identifiers into (slugs, numeric_ids) as strings."""

    slugs: list[str] = []
    numeric_ids: list[str] = []
    for raw in media_ids:
        text = str(raw).strip()
        if not text:
            continue
        if text.isdigit():
            numeric_ids.append(text)
        else:
            slugs.append(text)
    return slugs, numeric_ids


def build_media_id_slug_map(payload: Any) -> dict[str, str]:
    """Map numeric media id (str) → slug from storage browse payloads."""

    mapping: dict[str, str] = {}

    def _walk(node: Any, depth: int = 0) -> None:
        if depth > 6:
            return
        if isinstance(node, dict):
            node_id = node.get("id")
            slug = node.get("slug")
            if node_id is not None and isinstance(slug, str) and slug.strip():
                mapping.setdefault(str(node_id), slug.strip())
            for value in node.values():
                if isinstance(value, (dict, list)):
                    _walk(value, depth + 1)
        elif isinstance(node, list):
            for item in node:
                _walk(item, depth + 1)

    _walk(payload)
    return mapping
