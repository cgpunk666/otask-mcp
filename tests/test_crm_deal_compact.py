"""Tests for CRM deal compact projection (#36)."""

from otask_mcp.tools._crm_helpers import build_deal_list_lookups, compact_crm_deal


def _pick_name(value):
    if not isinstance(value, dict):
        return value
    return {"id": value.get("id"), "name": value.get("name")}


def _first_present(mapping, keys):
    for key in keys:
        if key in mapping:
            return mapping[key]
    return None


def _compact_people(value):
    return []


def test_compact_hydrates_status_and_funnel_ids():
    deal = {
        "id": 64997,
        "name": "Deal",
        "funnel_id": 6301,
        "status_id": 29520,
        "companies": [],
        "contacts": [],
    }
    compact = compact_crm_deal(
        deal,
        pick_name=_pick_name,
        first_present=_first_present,
        compact_people=_compact_people,
        funnel_name="Sales",
    )
    assert compact["status"] == {"id": 29520, "name": None}
    assert compact["funnel"] == {"id": 6301, "name": "Sales"}


def test_compact_uses_filter_lookup_for_company_name():
    deal = {
        "id": 1,
        "name": "Deal",
        "funnel_id": 1,
        "status_id": 2,
        "companies": [{"id": 31483, "name": "Acme"}],
    }
    lookups = build_deal_list_lookups(
        {
            "data": {
                "deals": [deal],
                "filters": {
                    "companies": [{"id": 999, "name": "Ignored"}],
                    "contacts": [{"id": 58691, "name": "Ivan"}],
                },
            }
        }
    )
    compact = compact_crm_deal(
        deal,
        pick_name=_pick_name,
        first_present=_first_present,
        compact_people=_compact_people,
        lookups=lookups,
    )
    assert compact["company"] == {"id": 31483, "name": "Acme"}
