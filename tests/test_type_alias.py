"""Tests for payment type alias mapping (#10, #23)."""

from otask_mcp.tools._envelopes import (
    build_category_create_body,
    build_payment_create_body,
    normalize_export_format,
    resolve_type_id,
)


def _compact_params(values: dict) -> dict:
    return {key: value for key, value in values.items() if value is not None}


def test_resolve_type_id_aliases():
    assert resolve_type_id("expense") == 200
    assert resolve_type_id("income") == 100
    assert resolve_type_id("200") == 200
    assert resolve_type_id(100) == 100


def test_payment_create_body_maps_type_and_name():
    body = build_payment_create_body(
        name="Test payment",
        amount=12,
        type="expense",
        date="2026-05-21",
        project_id=None,
        member_id=None,
        category_id=88142,
        description=None,
        compact_params=_compact_params,
    )

    assert body["type_id"] == 200
    assert body["description"] == "Test payment"
    assert "name" not in body


def test_category_create_body_maps_type_id():
    body = build_category_create_body(
        name="Ops",
        type="expense",
        compact_params=_compact_params,
    )

    assert body == {"name": "Ops", "type_id": 200}


def test_export_format_validation():
    normalized, error = normalize_export_format("csv")
    assert normalized == "csv"
    assert error is None

    normalized, error = normalize_export_format("pdf")
    assert normalized is None
    assert "pdf" in error
