"""Destructive confirmation flow for otask_call (meta-safe deletes)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server

WS = "00000000-0000-0000-0000-000000000001"
TASK_SLUG = "task-preview-slug"


@pytest.fixture(autouse=True)
def _full_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Expose full tool registry like production after main()."""
    monkeypatch.setattr(
        server,
        "_FULL_TOOL_REGISTRY",
        dict(server.mcp._tool_manager._tools),
        raising=False,
    )


def _mock_task_get(**_kwargs: Any) -> dict[str, Any]:
    return {
        "ok": True,
        "method": "GET",
        "endpoint": f"/api/v1/ws/{WS}/tasks/{TASK_SLUG}",
        "data": {
            "slug": TASK_SLUG,
            "name": "Preview Task",
            "project": {"id": 9, "name": "Demo"},
            "performers": [{"id": 1, "name": "Alex"}],
        },
    }


def _mock_task_delete(**_kwargs: Any) -> dict[str, Any]:
    return {
        "ok": True,
        "method": "DELETE",
        "endpoint": f"/api/v1/ws/{WS}/tasks/{TASK_SLUG}/destroy",
        "data": {"deleted": True},
    }


async def test_task_delete_without_confirm_returns_preview(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Delete without confirm → confirmation_required + entities from get preview."""
    monkeypatch.setenv("OTASK_REQUIRE_CONFIRM_DESTRUCTIVE", "1")
    delete_called = False

    def _delete(**kwargs: Any) -> dict[str, Any]:
        nonlocal delete_called
        delete_called = True
        return _mock_task_delete(**kwargs)

    tools = server.mcp._tool_manager._tools
    get_obj = tools["otask_task_get"]
    delete_obj = tools["otask_task_delete"]
    monkeypatch.setattr(get_obj, "fn", _mock_task_get)
    monkeypatch.setattr(delete_obj, "fn", _delete)
    monkeypatch.setattr(
        server,
        "_FULL_TOOL_REGISTRY",
        dict(server.mcp._tool_manager._tools),
        raising=False,
    )

    result = await server.otask_call(
        tool_name="otask_task_delete",
        args={"task_slug": TASK_SLUG, "ws_slug": WS},
        confirm_destructive=False,
    )

    assert delete_called is False
    assert result["ok"] is False
    assert result["error_code"] == "confirmation_required"
    assert result["operation"] == "delete"
    assert result["retry"] == {
        "tool_name": "otask_task_delete",
        "args": {"task_slug": TASK_SLUG, "ws_slug": WS},
        "confirm_destructive": True,
        "compact": True,
    }
    assert len(result["entities"]) >= 1
    entity = result["entities"][0]
    assert entity["type"] == "task"
    assert entity.get("slug") == TASK_SLUG
    assert entity.get("title") == "Preview Task"
    assert "impact" in result and len(result["impact"]) >= 1


async def test_task_delete_with_confirm_invokes_delete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """confirm_destructive=True runs the delete tool."""
    monkeypatch.setenv("OTASK_REQUIRE_CONFIRM_DESTRUCTIVE", "1")
    delete_called = False

    def _delete(**kwargs: Any) -> dict[str, Any]:
        nonlocal delete_called
        delete_called = True
        out = _mock_task_delete(**kwargs)
        return out

    tools = server.mcp._tool_manager._tools
    monkeypatch.setattr(tools["otask_task_get"], "fn", _mock_task_get)
    monkeypatch.setattr(tools["otask_task_delete"], "fn", _delete)
    monkeypatch.setattr(
        server,
        "_FULL_TOOL_REGISTRY",
        dict(server.mcp._tool_manager._tools),
        raising=False,
    )

    result = await server.otask_call(
        tool_name="otask_task_delete",
        args={"task_slug": TASK_SLUG, "ws_slug": WS},
        confirm_destructive=True,
    )

    assert delete_called is True
    assert result.get("ok") is True
    assert result.get("_called_via") == "otask_call"
    assert result.get("_called_tool") == "otask_task_delete"


async def test_consolidated_article_delete_without_confirm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Consolidated action=delete uses same confirmation envelope."""
    monkeypatch.setenv("OTASK_REQUIRE_CONFIRM_DESTRUCTIVE", "1")
    article_slug = "art-1"
    delete_called = False

    def _article(**kwargs: Any) -> dict[str, Any]:
        nonlocal delete_called
        action = kwargs.get("action")
        if action == "get":
            return {
                "ok": True,
                "data": {"slug": article_slug, "title": "KB Article"},
            }
        if action == "delete":
            delete_called = True
            return {"ok": True, "data": {}}
        return {"ok": False, "error": f"unexpected action {action}"}

    tools = server.mcp._tool_manager._tools
    article_obj = tools["otask_article"]
    monkeypatch.setattr(article_obj, "fn", _article)
    monkeypatch.setattr(
        server,
        "_FULL_TOOL_REGISTRY",
        dict(server.mcp._tool_manager._tools),
        raising=False,
    )

    result = await server.otask_call(
        tool_name="otask_article",
        args={"action": "delete", "article_slug": article_slug, "ws_slug": WS},
    )

    assert delete_called is False
    assert result["error_code"] == "confirmation_required"
    assert result["entities"][0].get("slug") == article_slug


async def test_raw_request_still_blocked_with_confirm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """otask_raw_request stays permanently blocked."""
    monkeypatch.setenv("OTASK_REQUIRE_CONFIRM_DESTRUCTIVE", "1")
    result = await server.otask_call(
        tool_name="otask_raw_request",
        args={"method": "DELETE", "path": "/api/v1/ws/x/tasks/y"},
        confirm_destructive=True,
    )

    assert result["ok"] is False
    assert "otask_raw_request" in result["error"].lower()
    assert result.get("error_code") != "confirmation_required"


async def test_batch_destructive_item_gets_confirmation_required(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Batch returns per-item confirmation_required without executing delete."""
    monkeypatch.setenv("OTASK_REQUIRE_CONFIRM_DESTRUCTIVE", "1")
    delete_called = False

    def _delete(**kwargs: Any) -> dict[str, Any]:
        nonlocal delete_called
        delete_called = True
        return _mock_task_delete(**kwargs)

    tools = server.mcp._tool_manager._tools
    monkeypatch.setattr(tools["otask_task_get"], "fn", _mock_task_get)
    monkeypatch.setattr(tools["otask_task_delete"], "fn", _delete)
    monkeypatch.setattr(
        server,
        "_FULL_TOOL_REGISTRY",
        dict(server.mcp._tool_manager._tools),
        raising=False,
    )

    batch = await server.otask_call_batch(
        calls=[
            {"tool_name": "otask_health", "args": {}},
            {
                "tool_name": "otask_task_delete",
                "args": {"task_slug": TASK_SLUG, "ws_slug": WS},
            },
        ],
        confirm_destructive=False,
    )

    assert delete_called is False
    assert batch["errors"] == 1
    del_result = batch["results"][1]["result"]
    assert del_result["error_code"] == "confirmation_required"
    assert batch["results"][0]["ok"] is True
