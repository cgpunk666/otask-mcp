from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig

from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Finance read tools
# ---------------------------------------------------------------------------


def test_payments_list_uses_expected_endpoint_and_filters(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payments_list(
        project_id=5,
        member_id=10,
        category_id=2,
        date_from="2026-01-01",
        date_to="2026-05-20",
        page=1,
        per_page=25,
    )

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments"
    assert result["_meta"]["category_names_resolved"] is False
    assert result["_meta"]["max_items_applied"] is None
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments",
        "params": {
            "project_id": 5,
            "user_id": 10,
            "member_id": 10,
            "category_id": 2,
            "date_from": "2026-01-01",
            "date_to": "2026-05-20",
            "page": 1,
            "per_page": 25,
        },
    }


def test_payments_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payments_list(ws_slug="00000000-0000-0000-0000-000000000010")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments",
        "params": {},
    }


def test_payments_list_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payments_list()

    assert result["ok"] is True
    assert last_request(fake_setup)["params"] == {}


def test_payment_categories_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_categories_list()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/categories"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/categories",
        "params": None,
    }


def test_payment_categories_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_categories_list(ws_slug="00000000-0000-0000-0000-000000000010")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments/categories"


def test_payment_analytics_uses_expected_endpoint_and_filters(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_analytics(
        date_from="2026-01-01",
        date_to="2026-05-20",
        project_id=3,
    )

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/analytics"
    assert last_request(fake_setup) == {
        "method": "GET",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/analytics",
        "params": {
            "date_from": "2026-01-01",
            "date_to": "2026-05-20",
            "project_id": 3,
        },
    }


def test_payment_analytics_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_analytics(ws_slug="00000000-0000-0000-0000-000000000010")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments/analytics"
    assert last_request(fake_setup)["params"] == {}


