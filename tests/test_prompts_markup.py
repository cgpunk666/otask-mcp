"""Tests for MCP markup prompts and otask_list_prompts."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import otask_mcp.server as server
from otask_mcp.prompts_markup import (
    MARKUP_PROMPT_NAMES,
    PROMPT_KB_MARKUP,
    PROMPT_TASK_DESCRIPTION,
    kb_markup_prompt_text,
    task_description_markup_prompt_text,
)


async def test_mcp_list_prompts_includes_markup_prompts() -> None:
    """FastMCP registers kb-markup and task-description-markup prompts."""
    prompts = await server.mcp.list_prompts()
    names = {p.name for p in prompts}
    assert PROMPT_KB_MARKUP in names
    assert PROMPT_TASK_DESCRIPTION in names
    assert "kb-links" in names


async def test_mcp_get_prompt_kb_markup() -> None:
    """prompts/get returns CKEditor HTML guidance for kb-markup."""
    result = await server.mcp.get_prompt(PROMPT_KB_MARKUP, {"ws_slug": "test-ws-uuid"})
    assert result.description
    assert result.messages
    text = result.messages[0].content if hasattr(result.messages[0], "content") else result.messages[0]["content"]
    if hasattr(text, "text"):
        text = text.text
    assert "CKEditor HTML" in text
    assert "/ws/test-ws-uuid/document/" in text
    assert "todo-list" in text
    assert "api.otask.ru" in text


async def test_otask_list_prompts_catalog() -> None:
    """otask_list_prompts without name returns catalog including markup prompts."""
    result = await server.otask_list_prompts()
    assert result["ok"] is True
    assert result["count"] >= 3
    names = {p["name"] for p in result["prompts"]}
    assert PROMPT_KB_MARKUP in names
    assert set(result["markup_prompts"]) == set(MARKUP_PROMPT_NAMES)


async def test_otask_list_prompts_fetch_by_name() -> None:
    """otask_list_prompts(name=...) returns full markup rule text."""
    ws = "866076a5-0711-4045-8b42-00d5b1e6f70c"
    result = await server.otask_list_prompts(name=PROMPT_TASK_DESCRIPTION, ws_slug=ws)
    assert result["ok"] is True
    assert result["name"] == PROMPT_TASK_DESCRIPTION
    text = result["text"]
    assert "CKEditor HTML" in text
    assert f"/ws/{ws}/tasks/" in text
    assert "otask_help(topic='task-description')" in text
    assert "☐" in text or "unicode" in text.lower()


async def test_otask_list_prompts_unknown_name() -> None:
    """Unknown prompt name returns validation error."""
    result = await server.otask_list_prompts(name="nonexistent-prompt-xyz")
    assert result["ok"] is False
    assert "Unknown prompt" in result.get("error", "")


@pytest.mark.parametrize(
    "text,needle",
    [
        (kb_markup_prompt_text(), "Markdown"),
        (task_description_markup_prompt_text(), "checklist"),
    ],
)
def test_markup_prompt_bodies_cover_rules(text: str, needle: str) -> None:
    assert needle.lower() in text.lower()
