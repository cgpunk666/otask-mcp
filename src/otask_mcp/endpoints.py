"""Local oTask endpoint catalog helpers."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
import json
from pathlib import Path
from typing import Any

CATALOG_FILENAME = "otask_endpoints.json"
REPO_CATALOG_PATH = Path(__file__).resolve().parents[2] / CATALOG_FILENAME


def _clamp_limit(limit: int | None) -> int:
    """Clamp endpoint-search result limits to a small, safe range."""

    if limit is None:
        return 20
    try:
        value = int(limit)
    except (TypeError, ValueError):
        value = 20
    return max(1, min(50, value))


def _load_catalog_text() -> str:
    """Load endpoint catalog from package data, with source-checkout fallback."""

    package_catalog = resources.files("otask_mcp").joinpath(CATALOG_FILENAME)
    if package_catalog.is_file():
        return package_catalog.read_text(encoding="utf-8")
    return REPO_CATALOG_PATH.read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def load_endpoint_catalog() -> list[dict[str, Any]]:
    """Load the extracted endpoint catalog locally.

    This is intentionally local-only: it does not read credentials and never
    contacts the oTask API.
    """

    data = json.loads(_load_catalog_text())
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict)]


def search_endpoints(query: str, section: str | None = None, limit: int | None = 20) -> list[dict[str, Any]]:
    """Search local endpoint metadata by title, path, or section."""

    query_text = (query or "").strip().casefold()
    section_text = section.strip().casefold() if isinstance(section, str) and section.strip() else None
    max_results = _clamp_limit(limit)
    results: list[dict[str, Any]] = []

    for item in load_endpoint_catalog():
        item_section = str(item.get("section") or "")
        if section_text and section_text not in item_section.casefold():
            continue

        searchable = " ".join(str(item.get(key) or "") for key in ("title", "path", "section")).casefold()
        if query_text and query_text not in searchable:
            continue

        result = {
            "title": item.get("title"),
            "method": item.get("method"),
            "path": item.get("path"),
            "section": item.get("section"),
        }
        for optional_key in ("id", "slug"):
            if optional_key in item:
                result[optional_key] = item[optional_key]
        results.append(result)
        if len(results) >= max_results:
            break

    return results
