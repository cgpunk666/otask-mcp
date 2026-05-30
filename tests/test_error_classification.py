"""Tests for clients feature_unavailable and storage upstream_error (#9, #30, #14)."""

from otask_mcp.client import OtaskAPIError
from otask_mcp.server_core import _error_code_for_endpoint, _normalize_error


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
