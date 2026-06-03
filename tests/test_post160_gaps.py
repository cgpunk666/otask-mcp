"""Tests for post-1.6.0 catalog gap closure tools."""

from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from tests.conftest_tools import last_request

WS = "00000000-0000-0000-0000-000000000001"


async def test_task_custom_field_attach_posts_value(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_custom_field_attach(
        task_slug="t1",
        field_id=5,
        value="hello",
        ws_slug=WS,
    )
    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert "/tasks/t1/custom-fields/5" in req["path"]
    assert req["json"] == {"value": "hello"}


async def test_task_parent_search_uses_catalog_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_parent_search(task_slug="t1", query="parent", ws_slug=WS)
    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"].endswith("/tasks/t1/search")
    assert req["params"] == {"query": "parent"}


async def test_custom_field_option_update_patch(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_field_option_update(
        field_id=1,
        option_id=2,
        value="B",
        ws_slug=WS,
    )
    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["method"] == "PATCH"
    assert "/custom-fields/1/options/2" in req["path"]


async def test_projects_grouped_by_manager_get(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_projects_grouped_by_manager(ws_slug=WS)
    assert result["ok"] is True
    assert "grouped-by-manager" in last_request(fake_setup)["path"]


async def test_article_children_get(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_children(article_slug="art-1", ws_slug=WS)
    assert result["ok"] is True
    assert last_request(fake_setup)["path"].endswith("/articles/art-1/children")


async def test_team_requests_list_no_ws_slug(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_team_requests_list()
    assert result["ok"] is True
    assert last_request(fake_setup)["path"] == "/api/v1/teams/requests"


async def test_workspace_destroy_delete(
    fake_setup: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = await server.otask_workspace_destroy(ws_slug=WS)
    assert result["ok"] is True
    assert last_request(fake_setup)["method"] == "DELETE"
    assert f"/ws/{WS}/destroy" in last_request(fake_setup)["path"]
