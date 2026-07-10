"""Tests for MCP Resources — articles and storage metadata."""

from __future__ import annotations

import json
from contextlib import suppress
from typing import Any

import pytest

from otask_mcp import server as _server_mod
from otask_mcp.resources import (
    ARTICLE_URI,
    STORAGE_URI,
    _article_summary,
    _storage_metadata,
    register_resources,
)
from otask_mcp.server import mcp


@pytest.fixture(scope="session", autouse=True)
def _ensure_resources_registered() -> None:
    """Register MCP resources once per test session.

    Does NOT call ``bootstrap_mcp_server()`` — that would apply
    profile filtering and break other tests.  Instead, registers
    only the resource layer directly.
    """
    import sys as _sys

    from otask_mcp.context import build_tool_context

    ctx = build_tool_context(runtime_module=_sys.modules[_server_mod.__name__])
    with suppress(Exception):
        register_resources(mcp, ctx=ctx)


# ── Resource template registration ──────────────────────────────────────────


async def test_article_resource_template_is_registered() -> None:
    """The article URI template is visible via list_resource_templates."""
    templates = await mcp.list_resource_templates()
    uris = {(t.uriTemplate, t.name) for t in templates}
    assert (ARTICLE_URI, "oTask KB article") in uris


async def test_storage_resource_template_is_registered() -> None:
    """The storage metadata URI template is visible."""
    templates = await mcp.list_resource_templates()
    uris = {(t.uriTemplate, t.name) for t in templates}
    assert (STORAGE_URI, "oTask storage file metadata") in uris


async def test_article_resource_has_correct_mime_type() -> None:
    """Articles are served as markdown."""
    templates = await mcp.list_resource_templates()
    for t in templates:
        if t.uriTemplate == ARTICLE_URI:
            assert t.mimeType == "text/markdown"


async def test_storage_resource_has_correct_mime_type() -> None:
    """Storage metadata is JSON."""
    templates = await mcp.list_resource_templates()
    for t in templates:
        if t.uriTemplate == STORAGE_URI:
            assert t.mimeType == "application/json"


# ── Helper functions ────────────────────────────────────────────────────────


def test_article_summary_renders_markdown() -> None:
    """Article summary starts with a heading and includes the body."""
    data: dict[str, Any] = {
        "name": "Test Article",
        "content": "This is the body.\n\nSecond paragraph.",
    }
    result = _article_summary(data)
    assert result.startswith("# Test Article")
    assert "This is the body." in result
    assert "Second paragraph." in result


def test_article_summary_handles_missing_content() -> None:
    """Article without content still renders a heading."""
    result = _article_summary({"name": "No Body"})
    assert result == "# No Body\n\n"


def test_storage_metadata_returns_json_block() -> None:
    """Storage metadata is a JSON code block."""
    data: dict[str, Any] = {"id": 1, "slug": "abc", "name": "file.pdf", "size": 1024}
    result = _storage_metadata(data)
    assert result.startswith("```json\n")
    parsed = json.loads(result[8:-4])  # strip ```json\n and \n```
    assert parsed["id"] == 1
    assert parsed["slug"] == "abc"


def test_storage_metadata_filters_unknown_fields() -> None:
    """Only known safe fields make it into the output."""
    data: dict[str, Any] = {
        "name": "secret.pdf",
        "password": "must-not-leak",
        "raw_content": b"binary",
        "download_url": "https://example.com/s3-key",
    }
    result = _storage_metadata(data)
    assert "password" not in result
    assert "raw_content" not in result
    assert "download_url" not in result
    assert "name" in result
