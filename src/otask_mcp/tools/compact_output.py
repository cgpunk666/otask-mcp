"""Unified output compaction infrastructure for oTask MCP tools.

Provides format transformation (json/compact/summary), field projection,
and item capping for list/search endpoints.
"""

from __future__ import annotations

from typing import Any


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def apply_compact_output(
    result: dict[str, Any],
    *,
    format: str = "json",
    fields: list[str] | None = None,
    max_items: int | None = None,
    summary_group_by: list[str] | None = None,
) -> dict[str, Any]:
    """Apply output compaction to a normalized tool result dict.

    ``result`` must be a dict returned by ``_normalize_success``, i.e.
    ``{"ok": True, "method": …, "endpoint": …, "data": …}`` where ``data``
    is either a list of items or a dict with an ``"items"`` key.

    Parameters
    ----------
    result:
        Normalized tool result to transform.
    format:
        - ``"json"`` (default): pass through unchanged, except for
          field projection and ``max_items`` capping.
        - ``"compact"``: return ``{"format": "compact", "fields": [...],
          "rows": [[...], ...]}`` — saves tokens by not repeating keys.
        - ``"summary"``: return server-side aggregation with counts by
          status / project / etc.
    fields:
        Optional list of field names for projection.  When omitted all
        fields from the underlying items are kept.
    max_items:
        Optional cap on the number of returned items (applied before
        format transformation).
    summary_group_by:
        Optional list of field names to group by in summary mode.  Defaults
        to ``["status", "project"]`` for task-like items.

    Returns
    -------
    dict
        A (possibly transformed) copy of *result*.  When no transformation
        is needed (format=json, no fields, no max_items) returns *result*
        unchanged.
    """
    if format not in ("json", "compact", "summary"):
        format = "json"

    # --- extract the item list from the normalized envelope -----------------
    data = result.get("data")
    if isinstance(data, dict):
        items_raw: list[dict[str, Any]] = data.get("items") or []
    elif isinstance(data, list):
        items_raw = [item for item in data if isinstance(item, dict)]
    else:
        items_raw = []

    original_count = len(items_raw)
    items: list[dict[str, Any]] = list(items_raw)

    # --- 1. field projection -------------------------------------------------
    if fields:
        items = _project_fields(items, fields)

    # --- 2. max_items capping -------------------------------------------------
    truncated = False
    if max_items is not None and isinstance(max_items, int) and max_items > 0:
        if len(items) > max_items:
            truncated = True
            items = items[:max_items]

    # --- 3. format transformation --------------------------------------------
    if format == "json":
        # Only transform if projection / capping actually changed something
        if fields is not None or truncated:
            result = dict(result)
            result["data"] = _rebuild_data(data, items, truncated=truncated)
        return result

    if format == "compact":
        new_data = _format_compact(items, fields=fields, truncated=truncated, original_count=original_count)
    elif format == "summary":
        new_data = _format_summary(
            items,
            fields=fields,
            truncated=truncated,
            original_count=original_count,
            group_by=summary_group_by,
        )
    else:
        new_data = data  # unreachable

    result = dict(result)
    result["data"] = new_data
    return result


def validate_compact_params(
    *,
    format: Any = None,
    fields: Any = None,
    max_items: Any = None,
    max_pages: Any = None,
) -> dict[str, Any] | None:
    """Validate common compaction parameters.

    Returns an error dict on failure or ``None`` when everything is valid.
    Callers can pass the result directly as the tool return value.
    """
    if format is not None and format not in ("json", "compact", "summary"):
        return {
            "ok": False,
            "error": f"Invalid format '{format}'. Must be 'json', 'compact', or 'summary'.",
            "field": "format",
        }
    if fields is not None:
        if not isinstance(fields, list) or not all(isinstance(f, str) for f in fields):
            return {
                "ok": False,
                "error": "fields must be a list of strings.",
                "field": "fields",
            }
    if max_items is not None and (not isinstance(max_items, int) or max_items < 1):
        return {
            "ok": False,
            "error": "max_items must be a positive integer.",
            "field": "max_items",
        }
    if max_pages is not None and (not isinstance(max_pages, int) or max_pages < 1):
        return {
            "ok": False,
            "error": "max_pages must be >= 1.",
            "field": "max_pages",
        }
    return None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _project_fields(
    items: list[dict[str, Any]],
    fields: list[str],
) -> list[dict[str, Any]]:
    """Project each item dict down to only the requested *fields*."""
    if not fields:
        return items
    return [{f: item.get(f) for f in fields} for item in items]


def _rebuild_data(
    data: Any,
    items: list[dict[str, Any]],
    *,
    truncated: bool = False,
) -> dict[str, Any]:
    """Reconstruct a ``data`` envelope carrying the transformed items."""
    if isinstance(data, dict):
        new_data = dict(data)
        new_data["items"] = items
        new_data["count"] = len(items)
        if truncated:
            new_data["truncated"] = True
        return new_data
    # data was a plain list
    if truncated:
        return {"items": items, "truncated": True, "count": len(items)}
    return items  # type: ignore[return-value]


def _format_compact(
    items: list[dict[str, Any]],
    *,
    fields: list[str] | None = None,
    truncated: bool = False,
    original_count: int = 0,
) -> dict[str, Any]:
    """Build the compact row format.

    Returns::

        {"format": "compact", "fields": [...], "rows": [[...], ...], "count": N}
    """
    # Determine field list
    if fields:
        field_list = list(fields)
    elif items:
        field_list = list(items[0].keys())
    else:
        field_list = []

    rows = [[item.get(f) for f in field_list] for item in items]

    result: dict[str, Any] = {
        "format": "compact",
        "fields": field_list,
        "rows": rows,
        "count": len(rows),
    }
    if truncated:
        result["truncated"] = True
        result["original_count"] = original_count
    return result


def _format_summary(
    items: list[dict[str, Any]],
    *,
    fields: list[str] | None = None,
    truncated: bool = False,
    original_count: int = 0,
    group_by: list[str] | None = None,
) -> dict[str, Any]:
    """Build server-side aggregation summary.

    Groups items by the specified fields (default: status, project).
    """
    group_fields = group_by or ["status", "project"]

    result: dict[str, Any] = {
        "format": "summary",
        "total_count": len(items),
    }

    if truncated:
        result["truncated"] = True
        result["original_count"] = original_count

    for group_field in group_fields:
        key = f"by_{group_field}"
        counts: dict[str, int] = {}
        for item in items:
            value = item.get(group_field)
            label = _resolve_group_label(value)
            counts[label] = counts.get(label, 0) + 1
        if counts:
            result[key] = [
                {group_field: name, "count": count}
                for name, count in sorted(counts.items(), key=lambda x: -x[1])
            ]

    return result


def _resolve_group_label(value: Any) -> str:
    """Resolve a group-able value to a stable string label."""
    if value is None:
        return "none"
    if isinstance(value, dict):
        name = value.get("name") or value.get("title") or value.get("slug")
        if name:
            return str(name)
        return "unknown"
    return str(value)
