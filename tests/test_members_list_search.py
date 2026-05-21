"""Tests for members list search filtering (#34)."""

from __future__ import annotations

from otask_mcp.tools._member_resolver import apply_members_list_search, extract_member_items


MEMBERS_PAYLOAD = {
    "success": True,
    "data": {
        "list": [
            {
                "id": 10977,
                "user_id": 10977,
                "first_name": "Andrey",
                "last_name": "Obukhov",
                "full_name": "Andrey Obukhov",
                "email": "a.obukhov@argument.design",
            },
            {
                "id": 10117,
                "user_id": 10117,
                "first_name": "Игорь",
                "last_name": "Кулешов",
                "full_name": "Игорь Кулешов",
                "email": "i.kuleshov@argument.design",
            },
        ],
        "meta": {"total": 2, "current_page": 1, "last_page": 1},
    },
}


def test_apply_members_list_search_filters_client_side():
    filtered, was_filtered = apply_members_list_search(MEMBERS_PAYLOAD, "Obukhov")
    assert was_filtered is True
    items = extract_member_items(filtered)
    assert len(items) == 1
    assert items[0]["user_id"] == 10977
    assert filtered["data"]["meta"]["total"] == 1


def test_apply_members_list_search_noop_without_search():
    unchanged, was_filtered = apply_members_list_search(MEMBERS_PAYLOAD, None)
    assert was_filtered is False
    assert unchanged == MEMBERS_PAYLOAD
