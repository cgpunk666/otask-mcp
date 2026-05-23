"""Tests for output compaction infrastructure (Phase 4)."""

from __future__ import annotations

from otask_mcp.tools.compact_output import (
    apply_compact_output,
    validate_compact_params,
    _format_compact,
    _format_summary,
    _project_fields,
)


# ---------------------------------------------------------------------------
# Helpers for building test fixtures
# ---------------------------------------------------------------------------


def _make_result(items, data_is_list=False):
    """Build a normalized tool result envelope."""
    if data_is_list:
        data = items
    else:
        data = {"items": items, "count": len(items), "meta": {"total": len(items)}}
    return {
        "ok": True,
        "method": "GET",
        "endpoint": "/api/v1/ws/test/tasks",
        "data": data,
    }


SAMPLE_TASKS = [
    {
        "id": 1,
        "slug": "task-1",
        "title": "Fix login bug",
        "status": {"id": 10, "name": "In Progress"},
        "project": {"id": 100, "name": "Backend"},
        "priority": {"id": 3, "name": "High"},
        "performers": [{"id": 5, "name": "Alice"}],
    },
    {
        "id": 2,
        "slug": "task-2",
        "title": "Update docs",
        "status": {"id": 11, "name": "Done"},
        "project": {"id": 100, "name": "Backend"},
        "priority": {"id": 1, "name": "Low"},
        "performers": [{"id": 6, "name": "Bob"}],
    },
    {
        "id": 3,
        "slug": "task-3",
        "title": "Design new UI",
        "status": {"id": 10, "name": "In Progress"},
        "project": {"id": 200, "name": "Frontend"},
        "priority": {"id": 2, "name": "Medium"},
        "performers": [{"id": 5, "name": "Alice"}, {"id": 7, "name": "Carol"}],
    },
]


# ---------------------------------------------------------------------------
# format="json" (default) — backward compatibility
# ---------------------------------------------------------------------------


def test_default_json_is_pass_through():
    """When format='json' with no fields/max_items, result is returned unchanged."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="json")
    assert out is result  # same object — no copy needed


def test_json_with_fields_modifies_data():
    """format='json' with fields still applies projection."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="json", fields=["slug", "title"])
    items = out["data"]["items"]
    assert len(items) == 3
    assert items[0] == {"slug": "task-1", "title": "Fix login bug"}
    assert items[1] == {"slug": "task-2", "title": "Update docs"}


def test_json_with_max_items_caps():
    """format='json' with max_items caps the list."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="json", max_items=2)
    items = out["data"]["items"]
    assert len(items) == 2
    assert out["data"]["truncated"] is True


# ---------------------------------------------------------------------------
# format="compact"
# ---------------------------------------------------------------------------


def test_compact_format_structure():
    """Compact format returns {format, fields, rows, count}."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="compact")
    data = out["data"]
    assert data["format"] == "compact"
    assert "fields" in data
    assert "rows" in data
    assert data["count"] == 3
    assert len(data["rows"]) == 3


def test_compact_rows_match_fields():
    """Each row in compact format is a list of values matching the fields."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="compact", fields=["slug", "title"])
    data = out["data"]
    assert data["fields"] == ["slug", "title"]
    assert data["rows"][0] == ["task-1", "Fix login bug"]
    assert data["rows"][1] == ["task-2", "Update docs"]
    assert data["rows"][2] == ["task-3", "Design new UI"]


def test_compact_with_max_items_shows_truncation():
    """Compact format with max_items marks truncated."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="compact", max_items=2)
    data = out["data"]
    assert data["truncated"] is True
    assert data["original_count"] == 3
    assert len(data["rows"]) == 2


def test_compact_empty_items():
    """Compact format with no items returns empty fields/rows."""
    result = _make_result([])
    out = apply_compact_output(result, format="compact")
    data = out["data"]
    assert data["fields"] == []
    assert data["rows"] == []
    assert data["count"] == 0


# ---------------------------------------------------------------------------
# format="summary"
# ---------------------------------------------------------------------------


def test_summary_format_structure():
    """Summary format returns aggregation with by_status and by_project."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="summary")
    data = out["data"]
    assert data["format"] == "summary"
    assert data["total_count"] == 3
    assert "by_status" in data
    assert "by_project" in data


def test_summary_by_status_counts():
    """Summary correctly groups tasks by status."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="summary")
    by_status = {item["status"]: item["count"] for item in out["data"]["by_status"]}
    assert by_status.get("In Progress") == 2
    assert by_status.get("Done") == 1


def test_summary_by_project_counts():
    """Summary correctly groups tasks by project."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="summary")
    by_project = {item["project"]: item["count"] for item in out["data"]["by_project"]}
    assert by_project.get("Backend") == 2
    assert by_project.get("Frontend") == 1


def test_summary_with_truncation():
    """Summary with max_items shows truncation."""
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="summary", max_items=2)
    data = out["data"]
    assert data["truncated"] is True
    assert data["original_count"] == 3
    assert data["total_count"] == 2


def test_summary_empty_items():
    """Summary with no items."""
    result = _make_result([])
    out = apply_compact_output(result, format="summary")
    data = out["data"]
    assert data["total_count"] == 0
    assert data.get("by_status") is None
    assert data.get("by_project") is None


# ---------------------------------------------------------------------------
# Field projection (_project_fields)
# ---------------------------------------------------------------------------


def test_project_fields_subset():
    items = [{"a": 1, "b": 2, "c": 3}]
    projected = _project_fields(items, ["a", "c"])
    assert projected == [{"a": 1, "c": 3}]


def test_project_fields_missing_preserves_none():
    items = [{"a": 1}]
    projected = _project_fields(items, ["a", "z"])
    assert projected == [{"a": 1, "z": None}]


def test_project_fields_empty_list():
    assert _project_fields([{"a": 1}], []) == [{"a": 1}]


# ---------------------------------------------------------------------------
# validate_compact_params
# ---------------------------------------------------------------------------


def test_validate_all_valid_returns_none():
    assert validate_compact_params(format=None, fields=None, max_items=None, max_pages=None) is None
    assert validate_compact_params(format="compact", fields=["a"], max_items=10, max_pages=3) is None


def test_validate_bad_format():
    err = validate_compact_params(format="invalid", fields=None, max_items=None, max_pages=None)
    assert err is not None
    assert err["ok"] is False
    assert "format" in err.get("error", "")
    assert err["field"] == "format"


def test_validate_bad_fields():
    err = validate_compact_params(format=None, fields="not-a-list", max_items=None, max_pages=None)
    assert err is not None
    assert err["field"] == "fields"

    err2 = validate_compact_params(format=None, fields=[1, 2, 3], max_items=None, max_pages=None)
    assert err2 is not None
    assert err2["field"] == "fields"


def test_validate_bad_max_items():
    err = validate_compact_params(format=None, fields=None, max_items=0, max_pages=None)
    assert err is not None
    assert err["field"] == "max_items"

    err2 = validate_compact_params(format=None, fields=None, max_items=-5, max_pages=None)
    assert err2 is not None


def test_validate_bad_max_pages():
    err = validate_compact_params(format=None, fields=None, max_items=None, max_pages=0)
    assert err is not None
    assert err["field"] == "max_pages"


# ---------------------------------------------------------------------------
# data-as-list handling
# ---------------------------------------------------------------------------


def test_data_is_plain_list():
    """apply_compact_output handles data as a plain list (not dict)."""
    items = [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}]
    result = _make_result(items, data_is_list=True)
    out = apply_compact_output(result, format="compact", fields=["id", "name"])
    data = out["data"]
    assert data["fields"] == ["id", "name"]
    assert data["rows"] == [[1, "A"], [2, "B"]]


# ---------------------------------------------------------------------------
# Not-a-dict items handling
# ---------------------------------------------------------------------------


def test_compact_handles_non_dict_data():
    """When data is neither dict nor list, empty result is returned."""
    result = {
        "ok": True,
        "method": "GET",
        "endpoint": "/test",
        "data": "just a string",
    }
    out = apply_compact_output(result, format="compact")
    assert out["data"]["fields"] == []
    assert out["data"]["rows"] == []
    assert out["data"]["count"] == 0


# ---------------------------------------------------------------------------
# _format_compact direct tests
# ---------------------------------------------------------------------------


def test_format_compact_infers_fields_from_first_item():
    items = [{"a": 1, "b": 2}, {"a": 3, "b": 4}]
    out = _format_compact(items)
    assert out["fields"] == ["a", "b"]
    assert out["rows"] == [[1, 2], [3, 4]]
    assert out["count"] == 2


# ---------------------------------------------------------------------------
# summary_group_by parameter
# ---------------------------------------------------------------------------


def test_summary_custom_group_by():
    result = _make_result(SAMPLE_TASKS)
    out = apply_compact_output(result, format="summary", summary_group_by=["priority"])
    data = out["data"]
    assert "by_priority" in data
    assert "by_status" not in data
    assert "by_project" not in data
    by_priority = {item["priority"]: item["count"] for item in data["by_priority"]}
    assert by_priority.get("High") == 1
    assert by_priority.get("Medium") == 1
    assert by_priority.get("Low") == 1
