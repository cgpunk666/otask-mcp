"""Tests for CRM deal relation fields in outgoing JSON (#33)."""

from otask_mcp.tools._crm_helpers import build_crm_deal_api_body


def test_company_id_only_update_not_empty():
    body = build_crm_deal_api_body(company_id=31483)
    assert body == {"companies": [31483]}


def test_contact_id_only_update_not_empty():
    body = build_crm_deal_api_body(contact_id=58691)
    assert body == {"contacts": [58691]}


def test_both_relations_present():
    body = build_crm_deal_api_body(company_id=1, contact_id=2)
    assert body["companies"] == [1]
    assert body["contacts"] == [2]
