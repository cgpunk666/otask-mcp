"""Tests for task description HTML markup requirements."""

from __future__ import annotations

from typing import Any

import pytest

import otask_mcp.server as server
from otask_mcp.config import OtaskConfig
from otask_mcp.tools._task_description_markup import (
    attach_description_format_warning,
    description_has_bad_links,
    description_has_plain_urls,
    description_looks_like_markdown,
)
from tests.conftest_tools import FakeClient


@pytest.mark.parametrize(
    "content",
    [
        "# H1 heading",
        "See [link](https://example.com) for details",
    ],
)
def test_description_looks_like_markdown_positive(content: str) -> None:
    assert description_looks_like_markdown(content) is True


@pytest.mark.parametrize(
    "content",
    [
        '<p><a href="/ws/ws-uuid/document/art-uuid">KB</a></p>',
        "<p>Plain text without markdown</p>",
        None,
        "",
    ],
)
def test_description_looks_like_markdown_negative(content: str | None) -> None:
    assert description_looks_like_markdown(content) is False


@pytest.mark.parametrize(
    "content",
    [
        '<a href="https://otask.ru/ws-uuid/articles/art-uuid">bad</a>',
        '<a href="https://api.otask.ru/ws/tasks/t1">task</a>',
        '<a href="/ws/ws-uuid/articles/art-uuid">article</a>',
    ],
)
def test_description_has_bad_links_positive(content: str) -> None:
    assert description_has_bad_links(content) is True


@pytest.mark.parametrize(
    "content",
    [
        '<a href="/ws/ws-uuid/document/art-uuid">article</a>',
        '<a href="/ws/ws-uuid/tasks/task-uuid">task</a>',
        '<a href="https://panel.otask.ru/ws/ws-uuid/document/art-uuid">panel ok</a>',
        "<p>no links</p>",
        None,
    ],
)
def test_description_has_bad_links_negative(content: str | None) -> None:
    assert description_has_bad_links(content) is False


@pytest.mark.parametrize(
    "content",
    [
        "<p>See https://example.com/docs for details</p>",
        "<p>KB: https://otask.ru/ws-uuid/articles/art-uuid</p>",
    ],
)
def test_description_has_plain_urls_positive(content: str) -> None:
    assert description_has_plain_urls(content) is True


@pytest.mark.parametrize(
    "content",
    [
        '<p><a href="/ws/ws-uuid/document/art-uuid">KB doc</a></p>',
        '<p>Contact us at hello@example.com</p>',
        None,
        "",
    ],
)
def test_description_has_plain_urls_negative(content: str | None) -> None:
    assert description_has_plain_urls(content) is False


def test_attach_description_format_warning_sets_help_topic() -> None:
    result: dict[str, Any] = {"ok": True}
    attach_description_format_warning(
        result,
        '<p>https://otask.ru/ws/articles/x</p>',
    )
    meta = result["_meta"]
    assert meta["help_topic"] == "task-description"
    assert "description_plain_url_warning" in meta


async def test_help_task_description_topic() -> None:
    result = await server.otask_help(topic="task-description")
    assert result["topic"] == "task-description"
    tips_text = " ".join(result["guide"]["tips"]).lower()
    assert "ckeditor" in tips_text or "html" in tips_text
    assert "/document/" in tips_text
    assert "/tasks/" in tips_text
    assert "plain url" in tips_text or "not clickable" in tips_text


async def test_task_patch_warns_on_bad_description_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    task_payload = {
        "id": 7,
        "slug": "task-1",
        "name": "Task",
        "description": "<p>old</p>",
        "priority_id": 2,
        "performers": [],
        "end_at": None,
        "board_column_id": 1,
    }

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            if method == "GET":
                return {"data": task_payload}
            return {"success": True, "data": {"task": task_payload}}

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(
        user="u",
        password="p",
        base_url="https://api.test",
        default_ws_slug="00000000-0000-0000-0000-000000000001",
    )
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = await server.otask_task_patch(
        task_slug="task-1",
        description=(
            '<p><a href="https://otask.ru/ws-uuid/articles/art-uuid">'
            "https://otask.ru/ws-uuid/articles/art-uuid</a></p>"
        ),
    )

    assert result["ok"] is True
    assert "description_link_warning" in result["_meta"]
    assert result["_meta"]["help_topic"] == "task-description"


async def test_task_create_warns_on_markdown_description(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_create(
        name="Task",
        description="See [KB](https://example.com)",
    )

    assert result["ok"] is True
    assert "description_format_warning" in result["_meta"]
    assert result["_meta"]["help_topic"] == "task-description"


async def test_task_patch_no_warning_for_good_description(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    task_payload = {
        "id": 7,
        "slug": "task-1",
        "name": "Task",
        "description": "<p>old</p>",
        "priority_id": 2,
        "performers": [],
        "end_at": None,
        "board_column_id": 1,
    }

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            if method == "GET":
                return {"data": task_payload}
            return {"success": True, "data": {"task": task_payload}}

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(
        user="u",
        password="p",
        base_url="https://api.test",
        default_ws_slug="00000000-0000-0000-0000-000000000001",
    )
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = await server.otask_task_patch(
        task_slug="task-1",
        description=(
            '<p><a href="/ws/ws-uuid/document/art-uuid">Сценарий и смета</a></p>'
        ),
    )

    assert result["ok"] is True
    meta = result.get("_meta", {})
    assert "description_format_warning" not in meta
    assert "description_link_warning" not in meta
    assert "description_plain_url_warning" not in meta
