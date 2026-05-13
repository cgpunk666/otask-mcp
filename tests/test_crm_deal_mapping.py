"""Tests for CRM deal field mapping (#32, #33)."""

from otask_mcp.tools._crm_helpers import build_crm_deal_api_body


def test_budget_maps_to_amount():
    body = build_crm_deal_api_body(budget=5000)
    assert body == {"amount": 5000}
    assert "budget" not in body


def test_update_includes_relation_arrays():
    body = build_crm_deal_api_body(company_id=31483, contact_id=58691)
    assert body == {"companies": [31483], "contacts": [58691]}


def test_create_body_includes_amount_and_relations():
    body = build_crm_deal_api_body(
        name="Test deal",
        funnel_id=6301,
        status_id=29069,
        budget=7500,
        company_id=31481,
        contact_id=58690,
    )
    assert body["name"] == "Test deal"
    assert body["amount"] == 7500
    assert body["companies"] == [31481]
    assert body["contacts"] == [58690]
    assert "budget" not in body
