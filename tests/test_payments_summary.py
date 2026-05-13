"""Tests for payments summary type_id aggregation (#6)."""

from otask_mcp.tools._envelopes import payment_type_id


def test_payment_type_id_from_scalar():
    assert payment_type_id({"type_id": 200}) == 200
    assert payment_type_id({"type_id": "100"}) == 100


def test_payment_type_id_from_nested_type():
    assert payment_type_id({"type": {"id": 200, "name": "expense"}}) == 200


def test_summary_totals_use_type_id():
    payments = [
        {"amount": 100, "type_id": 200, "category_id": 1},
        {"amount": 25, "type": {"id": 100}, "category_id": 2},
        {"amount": 999, "type": 200, "category_id": 3},
    ]

    total_income = 0.0
    total_expense = 0.0
    for payment in payments:
        amount = float(payment.get("amount") or 0)
        ptype = payment_type_id(payment)
        if ptype == 100:
            total_income += amount
        elif ptype == 200:
            total_expense += amount

    assert total_income == 25.0
    assert total_expense == 1099.0
