"""Tests for user update name mapping (#35)."""

from __future__ import annotations

from otask_mcp.tools._member_resolver import build_user_profile_update_body, split_display_name


def test_split_display_name():
    assert split_display_name("Andrey Obukhov") == ("Andrey", "Obukhov")
    assert split_display_name("Madonna") == ("Madonna", None)


def test_build_user_profile_update_body_maps_name_to_first_and_last_name():
    body = build_user_profile_update_body(name="Andrey Obukhov", email="a.obukhov@argument.design")
    assert body == {
        "email": "a.obukhov@argument.design",
        "first_name": "Andrey",
        "last_name": "Obukhov",
    }
    assert "name" not in body


def test_build_user_profile_update_body_single_name():
    body = build_user_profile_update_body(name="Andrey")
    assert body == {"first_name": "Andrey"}
