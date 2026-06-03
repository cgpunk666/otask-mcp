"""Tests for payment list envelope parsing (#2, #19)."""

from otask_mcp.tools._envelopes import extract_payment_items, unwrap_list
from otask_mcp.tools._pagination import paginate_all

NESTED_PAYMENTS_RESPONSE = {
    "success": True,
    "data": {
        "payments": [
            {"id": 1, "amount": 100, "type_id": 200},
            {"id": 2, "amount": 50, "type_id": 100},
        ],
        "meta": {"total": 2, "last_page": 1},
    },
}


def test_unwrap_list_nested_payments_dict():
    items = unwrap_list(NESTED_PAYMENTS_RESPONSE, keys=("data", "payments", "items"))
    assert len(items) == 2
    assert items[0]["id"] == 1


def test_extract_payment_items_from_nested_envelope():
    items = extract_payment_items(NESTED_PAYMENTS_RESPONSE)
    assert len(items) == 2
    assert items[1]["type_id"] == 100


async def test_paginate_all_extracts_nested_page_items():
    calls: list[int] = []

    async def fake_do_request(client, config, method, endpoint, **kwargs):
        calls.append(kwargs.get("params", {}).get("page", 0))
        return NESTED_PAYMENTS_RESPONSE, None

    result, err = await paginate_all(
        fake_do_request,
        client=None,
        config=None,
        method="GET",
        endpoint="/api/v1/ws/test/payments",
        data_key="data",
    )

    assert err is None
    assert result is not None
    assert len(result["items"]) == 2
    assert result["pages_fetched"] == 1
