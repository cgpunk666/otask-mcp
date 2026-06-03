"""Tests for member resolver helpers (#5)."""

from __future__ import annotations

from otask_mcp.tools._member_resolver import (
    compact_member_candidate,
    extract_member_items,
    resolve_member,
    score_candidate,
)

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
                "hash": "member-hash-10977",
            },
            {
                "id": 10117,
                "user_id": 10117,
                "first_name": "?????",
                "last_name": "???????",
                "full_name": "????? ???????",
                "email": "i.kuleshov@argument.design",
            },
        ],
        "meta": {"total": 2},
    },
}


def test_extract_member_items_reads_data_list():
    items = extract_member_items(MEMBERS_PAYLOAD)
    assert len(items) == 2
    assert items[0]["user_id"] == 10977


def test_compact_member_candidate_uses_first_and_last_name():
    candidate = compact_member_candidate(MEMBERS_PAYLOAD["data"]["list"][0])
    assert candidate["user_id"] == 10977
    assert candidate["name"] == "Andrey Obukhov"
    assert candidate["email"] == "a.obukhov@argument.design"


def test_score_candidate_matches_email_and_surname():
    candidate = compact_member_candidate(MEMBERS_PAYLOAD["data"]["list"][0])
    assert score_candidate(candidate, "a.obukhov@argument.design")[0] == 0
    assert score_candidate(candidate, "obukhov")[0] == 2


async def test_resolve_member_by_email_and_numeric_id(monkeypatch):
    async def fake_fetch(*, config, ws_slug, query=None):
        del config, ws_slug, query
        return [compact_member_candidate(member) for member in MEMBERS_PAYLOAD["data"]["list"]], None

    monkeypatch.setattr("otask_mcp.tools._member_resolver._fetch_member_candidates", fake_fetch)
    monkeypatch.setattr(
        "otask_mcp.tools._member_resolver._get_helpers",
        lambda: (
            lambda: object(),
            None,
            None,
            None,
            None,
            lambda _cfg, slug: slug or "ws-slug",
        ),
    )

    email_result = await resolve_member("a.obukhov@argument.design", "ws-slug", config=object())
    assert email_result["resolved"]["user_id"] == 10977
    assert email_result["resolved"]["email"] == "a.obukhov@argument.design"
    assert len(email_result["matches"]) == 1

    name_result = await resolve_member("Obukhov", "ws-slug", config=object())
    assert name_result["resolved"]["user_id"] == 10977
    assert name_result["resolved"]["name"] == "Andrey Obukhov"

    id_result = await resolve_member("10977", "ws-slug", config=object())
    assert id_result["resolved"]["user_id"] == 10977
    assert id_result["resolved"]["name"] == "Andrey Obukhov"
    assert id_result["resolved"]["email"] == "a.obukhov@argument.design"
