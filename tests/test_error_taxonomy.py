from otask_mcp.client import OtaskAPIError
from otask_mcp import server


def test_kanban_404_maps_to_feature_unavailable() -> None:
    err = OtaskAPIError(
        status_code=404,
        method="GET",
        path="/api/v1/ws/x/kanbans/tags",
        body={"message": "Not Found"},
    )
    res = server._normalize_error(err, method="GET", endpoint="/api/v1/ws/x/kanbans/tags")
    assert res["ok"] is False
    assert res["error_code"] == "feature_unavailable"
    assert res["status_code"] == 404


def test_non_kanban_404_maps_to_not_found() -> None:
    err = OtaskAPIError(
        status_code=404,
        method="GET",
        path="/api/v1/ws/x/projects/missing",
        body={"message": "Not Found"},
    )
    res = server._normalize_error(err, method="GET", endpoint="/api/v1/ws/x/projects/missing")
    assert res["error_code"] == "not_found"


def test_finance_404_maps_to_feature_unavailable() -> None:
    err = OtaskAPIError(
        status_code=404,
        method="GET",
        path="/api/v1/ws/x/payments/list",
        body={"message": "Not Found"},
    )
    res = server._normalize_error(err, method="GET", endpoint="/api/v1/ws/x/payments/list")
    assert res["error_code"] == "feature_unavailable"


def test_404_with_feature_hint_body_maps_to_feature_unavailable() -> None:
    err = OtaskAPIError(
        status_code=404,
        method="GET",
        path="/api/v1/ws/x/custom/endpoint",
        body={"message": "Module unavailable for your plan"},
    )
    res = server._normalize_error(err, method="GET", endpoint="/api/v1/ws/x/custom/endpoint")
    assert res["error_code"] == "feature_unavailable"
