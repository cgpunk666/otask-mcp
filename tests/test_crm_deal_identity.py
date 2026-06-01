"""Tests for CRM deal identity extraction (#021)."""

from otask_mcp.tools._crm_helpers import extract_crm_deal_identity


def test_extract_crm_deal_identity_falls_back_slug_to_id():
    payload = {
        "success": True,
        "data": {
            "id": 66210,
            "slug": None,
            "name": "MCP-TS2-deal",
            "funnel_id": 9200,
        },
    }

    identity = extract_crm_deal_identity(payload)

    assert identity["deal_id"] == 66210
    assert identity["slug"] is None
    assert identity["deal_slug"] == "66210"


def test_extract_crm_deal_identity_keeps_uuid_slug():
    payload = {
        "data": {
            "id": 1,
            "slug": "abc-123",
            "name": "Deal",
        },
    }

    identity = extract_crm_deal_identity(payload)

    assert identity["deal_slug"] == "abc-123"
