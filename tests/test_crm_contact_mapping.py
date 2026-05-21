"""Tests for CRM contact field mapping (#31)."""

from otask_mcp.tools._crm_helpers import build_crm_contact_api_body


def test_position_maps_to_post():
    body = build_crm_contact_api_body(position="QA Lead")
    assert body == {"post": "QA Lead"}
    assert "position" not in body


def test_company_id_maps_to_companies():
    body = build_crm_contact_api_body(company_id=31483)
    assert body == {"companies": [31483]}
    assert "company_id" not in body
    assert "company" not in body
