"""Tests for clients feature_unavailable and storage upstream_error (#9, #30, #14)
and 403/404 capability classification.
"""

from otask_mcp.client import OtaskAPIError
from otask_mcp.server_core import _error_code_for_endpoint, _normalize_error

# ── Existing tests ──────────────────────────────────────────────────────

def test_clients_404_classified_as_feature_unavailable():
    endpoint = "/api/v1/ws/test/clients"
    code = _error_code_for_endpoint(404, endpoint)
    assert code == "feature_unavailable"


def test_storage_500_classified_as_upstream_error():
    endpoint = "/api/v1/ws/test/storages"
    code = _error_code_for_endpoint(500, endpoint)
    assert code == "upstream_error"


def test_clients_error_includes_crm_alternative():
    err = OtaskAPIError(
        status_code=404,
        method="GET",
        path="/api/v1/ws/test/clients",
        body="not found",
    )
    normalized = _normalize_error(
        err,
        method="GET",
        endpoint="/api/v1/ws/test/clients",
    )
    assert normalized["error_code"] == "feature_unavailable"
    assert normalized["alternative_tool"] == "otask_crm_company"
    assert "CRM companies" in normalized["hint"]


def test_storage_error_includes_upstream_hint():
    err = OtaskAPIError(
        status_code=500,
        method="GET",
        path="/api/v1/ws/test/storages",
        body="server error",
    )
    normalized = _normalize_error(
        err,
        method="GET",
        endpoint="/api/v1/ws/test/storages",
    )
    assert normalized["error_code"] == "upstream_error"
    assert "upstream" in normalized["error"].casefold()
    assert "troubleshooting" in normalized["hint"]


# ── NEW: 403 capability classification ─────────────────────────────────

def test_plan_body_403_classified_as_plan_restricted():
    """403 with plan/restriction body evidence → plan_restricted."""
    code = _error_code_for_endpoint(
        403,
        "/api/v1/ws/test/some-endpoint",
        body={"error": "not available for your plan"},
    )
    assert code == "plan_restricted"


def test_generic_403_classified_as_forbidden():
    """Generic 403 (no plan body evidence) → forbidden."""
    code = _error_code_for_endpoint(403, "/api/v1/ws/test/some-endpoint")
    assert code == "forbidden"


def test_plan_restricted_error_has_plan_hint_not_admin_hint():
    """Plan-restricted 403 gets plan-specific hint, NOT owner/admin hint."""
    err = OtaskAPIError(
        status_code=403,
        method="GET",
        path="/api/v1/ws/test/kanbans",
        body={"error": "not available for your plan"},
    )
    normalized = _normalize_error(
        err,
        method="GET",
        endpoint="/api/v1/ws/test/kanbans",
    )
    assert normalized["error_code"] == "plan_restricted"
    # MUST NOT claim owner/admin-only
    assert "owner" not in normalized.get("hint", "").casefold()
    assert "admin" not in normalized.get("hint", "").casefold()
    # MUST mention plan
    assert "plan" in normalized.get("hint", "").casefold()


# ── NEW: 404 capability classification ─────────────────────────────────

def test_crm_task_resource_404_with_ordinary_body_classified_as_not_found():
    """CRM task resource 404 with ordinary body → not_found."""
    code = _error_code_for_endpoint(
        404,
        "/api/v1/ws/test/crm/tasks/abc-123",
        body={"error": "not found"},
    )
    assert code == "not_found"


def test_known_collection_404_classified_as_feature_unavailable():
    """Known collection route 404 → feature_unavailable."""
    code = _error_code_for_endpoint(404, "/api/v1/ws/test/clients")
    assert code == "feature_unavailable"


def test_explicit_body_404_classified_as_feature_unavailable():
    """404 with explicit feature-unavailable body evidence → feature_unavailable."""
    code = _error_code_for_endpoint(
        404,
        "/api/v1/ws/test/some-endpoint",
        body={"error": "module unavailable"},
    )
    assert code == "feature_unavailable"


def test_crm_resource_404_has_crm_lookup_hint_not_feature_hint():
    """CRM resource 404 gets a CRM lookup hint, not generic task/plan guidance."""
    endpoint = "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/tasks/abc-123"
    err = OtaskAPIError(
        status_code=404,
        method="GET",
        path=endpoint,
        body={"error": "not found"},
    )
    normalized = _normalize_error(err, method="GET", endpoint=endpoint)

    assert normalized["error_code"] == "not_found"
    hint = normalized.get("hint", "")
    assert "CRM tasks" in hint
    assert "plan" not in hint.casefold()
    assert "feature" not in hint.casefold()
    assert normalized.get("alternative_tool") == "otask_crm_tasks_list"


def test_project_boards_collection_404_is_not_feature_unavailable():
    """A project-scoped boards collection 404 keeps project/board guidance."""
    endpoint = "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/p1/boards"
    err = OtaskAPIError(
        status_code=404,
        method="GET",
        path=endpoint,
        body={"error": "not found"},
    )
    normalized = _normalize_error(err, method="GET", endpoint=endpoint)

    assert normalized["error_code"] == "not_found"
    assert "Project board" in normalized.get("hint", "")


def test_project_boards_404_with_plan_body_remains_not_found():
    """Project-scoped boards do not become feature-unavailable from body text."""
    endpoint = "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/p1/boards"
    code = _error_code_for_endpoint(
        404,
        endpoint,
        body={"error": "not available for your plan"},
    )

    assert code == "not_found"
