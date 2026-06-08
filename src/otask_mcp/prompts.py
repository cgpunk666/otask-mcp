"""Register MCP protocol prompts for oTask markup and guardrails."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .prompts_markup import (
    PROMPT_KB_LINKS,
    PROMPT_KB_MARKUP,
    PROMPT_TASK_DESCRIPTION,
    kb_links_prompt_text,
    kb_markup_prompt_text,
    task_description_markup_prompt_text,
)


def _user_message(text: str) -> list[dict[str, str]]:
    return [{"role": "user", "content": text}]


def register_mcp_prompts(mcp_server: FastMCP) -> None:
    """Register markup-rule prompts exposed via MCP prompts/list and prompts/get."""

    @mcp_server.prompt(
        name=PROMPT_KB_MARKUP,
        title="KB article HTML rules",
        description=(
            "CKEditor HTML, internal /document/ and /tasks/ links, todo-list checkboxes. "
            "Use before otask_article_create or otask_article_update."
        ),
    )
    def kb_markup(ws_slug: str = "{ws_slug}") -> list[dict[str, str]]:
        return _user_message(kb_markup_prompt_text(ws_slug=ws_slug))

    @mcp_server.prompt(
        name=PROMPT_TASK_DESCRIPTION,
        title="Task description HTML rules",
        description=(
            "CKEditor HTML and internal links for task descriptions. "
            "Use before otask_task_create or otask_task_patch(description=...)."
        ),
    )
    def task_description_markup(ws_slug: str = "{ws_slug}") -> list[dict[str, str]]:
        return _user_message(task_description_markup_prompt_text(ws_slug=ws_slug))

    @mcp_server.prompt(
        name=PROMPT_KB_LINKS,
        title="Internal link format",
        description="Compact reference for KB and task internal links (/document/, /tasks/).",
    )
    def kb_links(ws_slug: str = "{ws_slug}") -> list[dict[str, str]]:
        return _user_message(kb_links_prompt_text(ws_slug=ws_slug))
