"""Unit tests for envelope parsing helpers."""

from otask_mcp.tools._envelopes import clamp_tasks_list_payload, payment_type_id, unwrap_list


def test_unwrap_list_from_top_level_list():
    payload = [{"id": 1}, {"id": 2}]
    assert unwrap_list(payload) == payload


def test_unwrap_list_from_nested_payments_envelope():
    payload = {"data": {"payments": [{"id": 1}], "meta": {"total": 1}}}
    assert unwrap_list(payload) == [{"id": 1}]


def test_unwrap_list_from_tasks_envelope():
    payload = {"data": {"tasks": [{"id": 10, "name": "Task A"}]}}
    assert unwrap_list(payload) == [{"id": 10, "name": "Task A"}]


def test_unwrap_list_returns_empty_for_unknown_shape():
    assert unwrap_list({"data": {"meta": {"total": 0}}}) == []
    assert unwrap_list(None) == []


def test_payment_type_id_numeric_values():
    assert payment_type_id(100) == 100
    assert payment_type_id(200) == 200
    assert payment_type_id("200") == 200


def test_payment_type_id_aliases():
    assert payment_type_id("expense") == 200
    assert payment_type_id("INCOME") == 100


def test_payment_type_id_nested_type_object():
    assert payment_type_id({"id": 200, "name": "Expense"}) == 200
    assert payment_type_id({"type_id": 100}) == 100


def test_payment_type_id_invalid_values():
    assert payment_type_id(None) is None
    assert payment_type_id("other") is None
    assert payment_type_id(999) is None


def test_clamp_tasks_list_payload_limits_items_and_meta():
    payload = {
        "success": True,
        "data": {
            "tasks": [{"id": i} for i in range(1, 21)],
            "meta": {"current_page": 1, "per_page": 20, "total": 38, "to": 20},
        },
    }

    clamped = clamp_tasks_list_payload(payload, page=1, per_page=3)

    assert len(clamped["data"]["tasks"]) == 3
    assert clamped["data"]["meta"]["per_page"] == 3
    assert clamped["data"]["meta"]["to"] == 3
