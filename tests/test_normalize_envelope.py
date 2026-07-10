"""Behavior tests for _normalize_envelope response normalization.

RED phase: tests that fail because the new variants aren't handled yet.
"""
from __future__ import annotations

from typing import Any

from otask_mcp.tools._destructive_preview import _normalize_envelope


def _call(result: dict[str, Any]) -> dict[str, Any]:
    """Convenience wrapper."""
    return _normalize_envelope(result)


# ── Existing Path 1: nested plural {data:{data:{<plural>:{data:[...]}}}} ─────


def test_existing_path1_projects_list() -> None:
    """Nested {data:{data:{projects:{data:[...]}}}} gets items + total."""
    result = _call({"data": {"data": {"projects": {"data": [{"id": 1}, {"id": 2}]}}}})
    assert result["items"] == [{"id": 1}, {"id": 2}]
    assert result["total"] == 2


def test_existing_path1_tasks_list() -> None:
    """Nested {data:{data:{tasks:{data:[...]}}}} gets items + total."""
    result = _call({"data": {"data": {"tasks": {"data": [{"id": 10}]}}}})
    assert result["items"] == [{"id": 10}]
    assert result["total"] == 1


def test_existing_path1_plural_as_list() -> None:
    """{data:{data:{projects:[...]}}} — plural key directly a list."""
    result = _call({"data": {"data": {"projects": [{"id": 1}, {"id": 2}, {"id": 3}]}}})
    assert result["items"] == [{"id": 1}, {"id": 2}, {"id": 3}]
    assert result["total"] == 3


# ── Existing Path 2: bootstrap {data:{tasks:[...], stats:{tasks_created:N}}} ─


def test_existing_path2_bootstrap() -> None:
    """Bootstrap shape {data:{tasks:[...], stats:{tasks_created:N}}} gets items + total from stats."""
    result = _call({
        "data": {
            "tasks": [{"id": 1}, {"id": 2}, {"id": 3}],
            "stats": {"tasks_created": 42},
        }
    })
    assert result["items"] == [{"id": 1}, {"id": 2}, {"id": 3}]
    assert result["total"] == 42  # from stats, not len(items)


# ── Existing Path 3: resolve {data:{candidates:[...]}} ──────────────────────


def test_existing_path3_resolve() -> None:
    """Resolve shape {data:{candidates:[...]}} gets items + total."""
    result = _call({"data": {"candidates": [{"id": "a"}, {"id": "b"}]}})
    assert result["items"] == [{"id": "a"}, {"id": "b"}]
    assert result["total"] == 2


# ── Existing Path 4: flat list {data:[...]} ──────────────────────────────────


def test_existing_path4_flat_list() -> None:
    """Flat list {data:[...]} gets items + total."""
    result = _call({"data": [{"id": 1}, {"id": 2}]})
    assert result["items"] == [{"id": 1}, {"id": 2}]
    assert result["total"] == 2


# ══════════════════════════════════════════════════════════════════════════════
# NEW: Variant A — {data:{success:true, data:[...]}}
# ══════════════════════════════════════════════════════════════════════════════


def test_new_variant_success_data_list() -> None:
    """Real otask_call tasks list with project filter returns
    {ok, data:{success:true, data:[task,...], message:'...'}}.
    Should yield top-level items and total=len(items).
    """
    result = _call({
        "ok": True,
        "data": {
            "success": True,
            "data": [{"id": 100, "title": "Task A"}, {"id": 101, "title": "Task B"}],
            "message": "ok",
        },
    })
    assert result["items"] == [{"id": 100, "title": "Task A"}, {"id": 101, "title": "Task B"}]
    assert result["total"] == 2


def test_new_variant_success_data_list_empty() -> None:
    """Empty success-data list yields items=[] and total=0."""
    result = _call({
        "ok": True,
        "data": {"success": True, "data": [], "message": "ok"},
    })
    assert result["items"] == []
    assert result["total"] == 0


# ══════════════════════════════════════════════════════════════════════════════
# NEW: Variant B — {data:{count:N, items:[...]}}
# ══════════════════════════════════════════════════════════════════════════════


def test_new_variant_count_items() -> None:
    """Board fallback shape {ok, data:{count:N, items:[...]}}
    should yield top-level items and total=N (not stale/incorrect).
    """
    result = _call({
        "ok": True,
        "data": {"count": 17, "items": [{"id": 1}, {"id": 2}, {"id": 3}]},
    })
    assert result["items"] == [{"id": 1}, {"id": 2}, {"id": 3}]
    assert result["total"] == 17  # count from payload, not len(items)=3


def test_new_variant_count_items_zero() -> None:
    """Empty items with count=0 yields items=[] and total=0."""
    result = _call({
        "ok": True,
        "data": {"count": 0, "items": []},
    })
    assert result["items"] == []
    assert result["total"] == 0


def test_new_variant_count_items_large() -> None:
    """Count larger than items[] length (paginated preview)."""
    result = _call({
        "ok": True,
        "data": {"count": 200, "items": [{"id": 1}, {"id": 2}]},
    })
    assert result["items"] == [{"id": 1}, {"id": 2}]
    assert result["total"] == 200


# ══════════════════════════════════════════════════════════════════════════════
# NEGATIVE: error / no-list — must NOT add items/total
# ══════════════════════════════════════════════════════════════════════════════


def test_negative_error_no_items() -> None:
    """Error response {data:{success:false, message:'...'}} — no items or total added."""
    result = _call({
        "ok": False,
        "data": {"success": False, "message": "Something went wrong"},
    })
    assert "items" not in result
    assert "total" not in result


def test_negative_error_data_list_does_not_become_items() -> None:
    """A failed response remains failed even if an upstream body contains a list."""
    result = _call({
        "ok": False,
        "data": {"success": False, "data": [{"id": 1}], "message": "Upstream error"},
    })
    assert "items" not in result
    assert "total" not in result


def test_negative_no_data_key() -> None:
    """Response with no 'data' key at all — unchanged."""
    result = _call({"ok": False, "error": "not found"})
    assert "items" not in result
    assert "total" not in result


def test_negative_data_is_not_dict() -> None:
    """data is None — unchanged."""
    result = _call({"ok": True, "data": None})
    assert "items" not in result
    assert "total" not in result
