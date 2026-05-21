"""Tests for _normalize_error hint and alternative_tool enrichment."""

from otask_mcp.client import OtaskAPIError
from otask_mcp import server


def _normalize(status_code: int, endpoint: str, body: object = None) -> dict:
    err = OtaskAPIError(
        status_code=status_code,
        method="GET",
        path=endpoint,
        body=body,
    )
    return server._normalize_error(err, method="GET", endpoint=endpoint)


# ── 403 ──────────────────────────────────────────────────────────────────

def test_403_includes_hint_and_alternative() -> None:
    res = _normalize(403, "/api/v1/ws/x/members/list")
    assert res["hint"] == (
        "This endpoint may require owner/admin role. "
        "Try otask_workspace_overview for accessible summary."
    )
    assert res["alternative_tool"] == "otask_workspace_overview"


# ── 404 with /ws/ ────────────────────────────────────────────────────────

def test_404_ws_endpoint_includes_workspace_hint() -> None:
    res = _normalize(404, "/api/v1/ws/my-ws/projects/abc")
    assert "Workspace not found" in res["hint"]
    assert res["alternative_tool"] == "otask_teams_list"


def test_404_non_ws_endpoint_no_hint() -> None:
    """404 on a non-ws path should NOT produce a workspace hint."""
    res = _normalize(404, "/api/v1/projects/abc")
    assert "hint" not in res
    assert "alternative_tool" not in res


# ── 422 ──────────────────────────────────────────────────────────────────

def test_422_with_required_field_includes_task_patch_hint() -> None:
    res = _normalize(
        422,
        "/api/v1/ws/x/tasks/create",
        body={"message": "Field 'name' is required"},
    )
    assert "task_patch" in res["hint"]
    assert res["alternative_tool"] == "otask_task_patch"


def test_422_with_russian_required_includes_task_patch_hint() -> None:
    res = _normalize(
        422,
        "/api/v1/ws/x/tasks/create",
        body={"message": "Поле обязательно для заполнения"},
    )
    assert res["alternative_tool"] == "otask_task_patch"


def test_422_without_required_field_no_hint() -> None:
    """422 that does NOT mention required fields should NOT produce a hint."""
    res = _normalize(
        422,
        "/api/v1/ws/x/tasks/create",
        body={"message": "Invalid format"},
    )
    assert "hint" not in res
    assert "alternative_tool" not in res


# ── Other errors — no false positives ────────────────────────────────────

def test_500_no_hint() -> None:
    res = _normalize(500, "/api/v1/ws/x/tasks/list")
    assert "hint" not in res
    assert "alternative_tool" not in res


def test_401_no_hint() -> None:
    res = _normalize(401, "/api/v1/ws/x/tasks/list")
    assert "hint" not in res
    assert "alternative_tool" not in res


def test_429_no_hint() -> None:
    res = _normalize(429, "/api/v1/ws/x/tasks/list")
    assert "hint" not in res
    assert "alternative_tool" not in res


# ── Existing behaviour preserved ─────────────────────────────────────────

def test_error_code_and_ok_false_still_present() -> None:
    res = _normalize(403, "/api/v1/ws/x/members/list")
    assert res["ok"] is False
    assert res["error_code"] == "forbidden"
    assert res["status_code"] == 403
    assert "detail" in res
