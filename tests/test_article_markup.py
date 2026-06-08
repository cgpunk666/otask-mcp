"""Tests for KB article HTML markup requirements."""

from __future__ import annotations

from typing import Any

import pytest

import otask_mcp.server as server
from otask_mcp.tools._article_markup import (
    content_has_bad_otask_links,
    content_has_unicode_checkboxes,
    content_looks_like_markdown,
)


@pytest.mark.parametrize(
    "content",
    [
        "# H1 heading",
        "## H2 heading\n\nParagraph",
        "Plain text with **bold** emphasis",
        "Use __bold__ here",
        "See [link](https://example.com) for details",
        "Before\n---\nAfter",
        "| a | b |\n|---|---|\n| 1 | 2 |",
    ],
)
def test_content_looks_like_markdown_positive(content: str) -> None:
    assert content_looks_like_markdown(content) is True


@pytest.mark.parametrize(
    "content",
    [
        "<h2>Title</h2><p>text</p>",
        "<p><strong>Updated:</strong> summary</p><hr><h2>Section</h2>",
        "Plain text without markdown syntax",
        None,
        "",
        "   ",
    ],
)
def test_content_looks_like_markdown_not_html_or_empty(content: str | None) -> None:
    assert content_looks_like_markdown(content) is False


@pytest.mark.parametrize(
    "content",
    [
        '<a href="https://api.otask.ru/ws-uuid/tasks/task-uuid">task</a>',
        '<a href="https://api.otask.ru/ws-uuid/articles/art-uuid">article</a>',
        '<a href="/ws/ws-uuid/articles/art-uuid">article</a>',
        '<a href="https://otask.ru/ws-uuid/articles/art-uuid">article</a>',
        '<p>Link <a href="https://api.otask.ru/abc/document/x">here</a></p>',
    ],
)
def test_content_has_bad_otask_links_positive(content: str) -> None:
    assert content_has_bad_otask_links(content) is True


@pytest.mark.parametrize(
    "content",
    [
        '<a href="/ws/ws-uuid/tasks/task-uuid">task</a>',
        '<a href="/ws/ws-uuid/document/art-uuid">article</a>',
        '<a href="https://example.com">external</a>',
        "<h2>Title</h2><p>no links</p>",
        None,
        "",
    ],
)
def test_content_has_bad_otask_links_negative(content: str | None) -> None:
    assert content_has_bad_otask_links(content) is False


@pytest.mark.parametrize(
    "content",
    [
        "<td>☐</td>",
        "<td><strong>☑</strong></td>",
        "Plain text with ☐ checkbox",
        "<table><tr><td>☒</td></tr></table>",
    ],
)
def test_content_has_unicode_checkboxes_positive(content: str) -> None:
    assert content_has_unicode_checkboxes(content) is True


@pytest.mark.parametrize(
    "content",
    [
        '<ul class="todo-list"><li><label class="todo-list__label">'
        '<input type="checkbox" disabled>'
        '<span class="todo-list__label__description">&nbsp;</span></label></li></ul>',
        "<h2>Title</h2><p>no checkboxes</p>",
        None,
        "",
    ],
)
def test_content_has_unicode_checkboxes_negative(content: str | None) -> None:
    assert content_has_unicode_checkboxes(content) is False


async def test_help_articles_topic_no_markdown_support() -> None:
    result = await server.otask_help(topic="articles")
    assert result["topic"] == "articles"
    guide = result["guide"]
    tips_text = " ".join(guide["tips"]).lower()
    example = guide["example"].lower()
    assert "supports markdown" not in tips_text
    assert "<h2>" in example
    assert "ckeditor" in tips_text or "html" in tips_text
    assert "/ws/" in example and "/tasks/" in example
    assert "/document/" in example
    assert "api.otask.ru" in tips_text or "never api.otask.ru" in tips_text
    assert "todo-list" in tips_text
    assert "☐" in " ".join(guide["tips"])


async def test_article_create_warns_on_markdown_content(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_create(
        name="Guide",
        content="# Hello\nWorld with **bold**",
    )

    assert result["ok"] is True
    assert "content_format_warning" in result["_meta"]
    assert "Markdown" in result["_meta"]["content_format_warning"]
    assert result["_meta"]["help_topic"] == "articles"


async def test_article_create_no_warning_for_html_content(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_create(
        name="Guide",
        content="<h2>Guide</h2><p>Hello <strong>world</strong>.</p>",
    )

    assert result["ok"] is True
    assert "content_format_warning" not in result.get("_meta", {})
    assert "content_link_warning" not in result.get("_meta", {})
    assert "content_checkbox_warning" not in result.get("_meta", {})


async def test_article_create_warns_on_bad_links(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_create(
        name="Guide",
        content=(
            '<h2>Guide</h2><p><a href="https://api.otask.ru/ws/tasks/t1">'
            "task</a></p>"
        ),
    )

    assert result["ok"] is True
    assert "content_link_warning" in result["_meta"]
    assert "api.otask.ru" in result["_meta"]["content_link_warning"]
    assert result["_meta"]["help_topic"] == "articles"
    assert "content_format_warning" not in result.get("_meta", {})


async def test_article_create_warns_on_unicode_checkboxes(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_create(
        name="Guide",
        content="<table><tbody><tr><td>☐</td><td>Done</td></tr></tbody></table>",
    )

    assert result["ok"] is True
    assert "content_checkbox_warning" in result["_meta"]
    assert "todo-list" in result["_meta"]["content_checkbox_warning"]
    assert result["_meta"]["help_topic"] == "articles"


async def test_article_update_warns_on_markdown_content(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_update(
        "art-42",
        content="## Section\n\n[docs](https://example.com)",
    )

    assert result["ok"] is True
    assert "content_format_warning" in result["_meta"]
    assert result["_meta"]["help_topic"] == "articles"


async def test_article_update_no_warning_for_html_content(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_update(
        "art-42",
        content=(
            '<h2>Section</h2><p><a href="/ws/ws-uuid/tasks/t1">task</a> '
            'and <a href="/ws/ws-uuid/document/a1">article</a></p>'
        ),
    )

    assert result["ok"] is True
    meta = result.get("_meta", {})
    assert "content_format_warning" not in meta
    assert "content_link_warning" not in meta
    assert "content_checkbox_warning" not in meta
