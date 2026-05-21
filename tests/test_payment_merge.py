"""Tests for partial payment update merge (#11)."""

from otask_mcp.tools._envelopes import merge_payment_update_body


def test_merge_preserves_required_fields_on_amount_only_update():
    current = {
        "payment_date": "2026-05-21",
        "type_id": 200,
        "amount": 10,
        "description": "existing label",
    }
    overrides = {"amount": 8, "description": "updated note"}

    body = merge_payment_update_body(current, overrides)

    assert body["payment_date"] == "2026-05-21"
    assert body["type_id"] == 200
    assert body["amount"] == 8
    assert body["description"] == "updated note"


def test_merge_maps_name_override_to_description():
    current = {
        "payment_date": "2026-05-20",
        "type_id": 100,
        "amount": 5,
        "description": "old",
    }
    overrides = {"name": "new label"}

    body = merge_payment_update_body(current, overrides)

    assert body["description"] == "new label"
    assert body["payment_date"] == "2026-05-20"
    assert body["type_id"] == 100
