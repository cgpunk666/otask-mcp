from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Finance write tools
# ---------------------------------------------------------------------------


async def test_payment_create_posts_required_and_optional_fields_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payment_create(
        name="Office rent",
        amount=50000,
        type="expense",
        date="2026-05-20",
        project_id=3,
        member_id=10,
        category_id=2,
        description="Monthly rent payment",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/create"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/create",
        "params": None,
        "json": {
            "amount": 50000,
            "type_id": 200,
            "payment_date": "2026-05-20",
            "project_id": 3,
            "member_id": 10,
            "category_id": 2,
            "description": "Monthly rent payment",
        },
    }


async def test_payment_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payment_create(name="Simple payment", date="2026-05-20", type="expense")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {
        "description": "Simple payment",
        "payment_date": "2026-05-20",
        "type_id": 200,
    }


async def test_payment_create_validates_type_is_required(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payment_create(name="Simple payment", date="2026-05-20", type="")

    assert result["ok"] is False
    assert result["missing_fields"] == ["type"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": "", "date": "2026-05-20", "type": "expense"},
        {"name": "", "date": "2026-05-20", "type": "expense"},
        {"name": " ", "date": "2026-05-20", "type": "expense"},
    ],
)
async def test_payment_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_payment_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/create"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_payment_create_validates_date_is_required(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payment_create(name="Simple payment", date="", type="expense")

    assert result["ok"] is False
    assert result["missing_fields"] == ["date"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_payment_update_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "slug": "pay-42",
        "payment_date": "2026-01-01",
        "amount": 50000,
        "type_id": 200,
        "description": "Old description",
    }
    result = await server.otask_payment_update(
        "pay-42",
        name="Updated payment",
        amount=75000,
        description="Updated description",
    )

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/pay-42/update"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/pay-42/update",
        "params": None,
        "json": {
            "payment_date": "2026-01-01",
            "type_id": 200,
            "amount": 75000,
            "description": "Updated description",
        },
    }


async def test_payment_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payment_update("pay-42", ws_slug="00000000-0000-0000-0000-000000000010", name="New name")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments/pay-42/update"


@pytest.mark.parametrize("body_kwargs", [{}, {"name": None, "amount": None}])
async def test_payment_update_rejects_empty_body(fake_setup: dict[str, Any], body_kwargs: dict[str, Any]) -> None:
    result = await server.otask_payment_update("pay-42", **body_kwargs)

    assert result["ok"] is False
    assert result["error"] == "Payment update body must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/pay-42/update"
    assert fake_setup["clients"] == []


async def test_payments_delete_sends_ids_in_json_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payments_delete(payment_ids=[1, 2, 3])

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/destroy"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/destroy",
        "params": None,
        "json": {"lists": [1, 2, 3]},
    }


async def test_payments_delete_accepts_ids_alias(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payments_delete(ids=[9, 10])

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {"lists": [9, 10]}


async def test_payments_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payments_delete(payment_ids=[5], ws_slug="00000000-0000-0000-0000-000000000010")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000010/payments/destroy"


@pytest.mark.parametrize("payment_ids", [None, []])
async def test_payments_delete_rejects_empty_ids(fake_setup: dict[str, Any], payment_ids: list[int] | None) -> None:
    result = await server.otask_payments_delete(payment_ids=payment_ids)

    assert result["ok"] is False
    assert result["error"] == "payment_ids must not be empty"
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/destroy"
    assert fake_setup["clients"] == []


async def test_payment_category_create_posts_name_and_type(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payment_category_create(name="Rent", type="expense")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/categories"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/categories",
        "params": None,
        "json": {"name": "Rent", "type_id": 200},
    }


async def test_payment_category_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payment_category_create(name="Services")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Services"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_payment_category_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_payment_category_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/payments/categories"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Finance write tools — ws_slug missing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_payment_create, {"name": "Pay", "date": "2026-05-20", "type": "expense"}, "/api/v1/ws/{ws_slug}/payments/create"),
        (server.otask_payment_update, {"payment_slug": "pay-1", "name": "New"}, "/api/v1/ws/{ws_slug}/payments/{payment_slug}/update"),
        (server.otask_payments_delete, {"payment_ids": [1]}, "/api/v1/ws/{ws_slug}/payments/destroy"),
        (server.otask_payment_category_create, {"name": "Cat"}, "/api/v1/ws/{ws_slug}/payments/categories"),
    ],
)
async def test_finance_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = await tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] in ("POST", "DELETE")
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


