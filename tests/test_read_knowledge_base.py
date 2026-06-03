from __future__ import annotations

from typing import Any

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Knowledge Base read tools
# ---------------------------------------------------------------------------


async def test_articles_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_articles_list()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles", "params": None}


async def test_articles_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_articles_list(ws_slug="00000000-0000-0000-0000-000000000013")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000013/articles"


# ---------------------------------------------------------------------------
# New read tools — ws_slug missing
# ---------------------------------------------------------------------------


async def test_new_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_crm_deal_get, {"deal_slug": "deal-1"}),
        (server.otask_clients_list, {}),
        (server.otask_articles_list, {}),
        (server.otask_article_get, {"article_slug": "art-1"}),
    ]

    for tool, args in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert result["method"] == "GET"

    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Article get read tools
# ---------------------------------------------------------------------------


async def test_article_get_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_get("art-42")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-42"
    assert last_request(fake_setup) == {"method": "GET", "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-42", "params": None}


async def test_article_get_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_get("art-7", ws_slug="00000000-0000-0000-0000-000000000013")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000013/articles/art-7"


async def test_article_get_defaults_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_get("art-1")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-1"


# Article tools: name→title API field mapping
# ---------------------------------------------------------------------------


async def test_article_create_sends_title_in_body_not_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_create(name="My Article", content="Some text", parent_id=5)

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"title": "My Article", "parent_id": 5}
    assert "name" not in req["json"]


async def test_article_create_sends_title_only_when_name_provided(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_create(name="Solo Title")

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"title": "Solo Title"}
    assert "name" not in req["json"]


async def test_article_update_sends_title_in_body_not_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_update(article_slug="art-1", name="Updated Title", content="Updated text")

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"title": "Updated Title", "content": "Updated text"}
    assert "name" not in req["json"]


async def test_article_update_sends_title_only(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_update(article_slug="art-2", name="New Title")

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"title": "New Title"}
    assert "name" not in req["json"]

