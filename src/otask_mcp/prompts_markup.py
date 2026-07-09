"""MCP prompt bodies for KB and task-description markup rules.

Shared between FastMCP ``@prompt`` handlers and ``otask_list_prompts``.
"""

from __future__ import annotations

from .tools._article_markup import (
    ARTICLE_CHECKBOX_FORMAT_DOC,
    ARTICLE_CONTENT_FORMAT_DOC,
    ARTICLE_LINK_FORMAT_DOC,
)
from .tools._task_description_markup import (
    TASK_DESCRIPTION_FORMAT_DOC,
    TASK_DESCRIPTION_LINK_FORMAT_DOC,
)

PROMPT_KB_MARKUP = "kb-markup"
PROMPT_TASK_DESCRIPTION = "task-description-markup"
PROMPT_KB_LINKS = "kb-links"

MARKUP_PROMPT_NAMES: tuple[str, ...] = (
    PROMPT_KB_MARKUP,
    PROMPT_TASK_DESCRIPTION,
    PROMPT_KB_LINKS,
)


def kb_markup_prompt_text(*, ws_slug: str = "{ws_slug}") -> str:
    """Full KB article content rules for agents about to create or update articles."""

    slug = ws_slug or "{ws_slug}"
    return (
        "O!task KB articles — content format rules (CKEditor HTML, not Markdown).\n\n"
        f"{ARTICLE_CONTENT_FORMAT_DOC}\n\n"
        f"{ARTICLE_LINK_FORMAT_DOC}\n\n"
        f"{ARTICLE_CHECKBOX_FORMAT_DOC}\n\n"
        "Before otask_article_create or otask_article_update:\n"
        "- Call otask_help(topic='articles') for examples and MD→HTML conversion.\n\n"
        "Internal link examples (replace ws_slug and slugs):\n"
        f'- KB: <a href="/ws/{slug}/document/{{article_slug}}">Title</a>\n'
        f'- Task: <a href="/ws/{slug}/tasks/{{task_slug}}">#123 Title</a>\n\n'
        "Forbidden:\n"
        "- api.otask.ru, otask.ru/.../articles/, path /articles/ instead of /document/\n"
        "- Markdown (# headings, **bold**, [text](url))\n"
        "- Plain URL text without <a href> (not clickable in UI)\n"
        "- Unicode checkboxes ☐/☑ in table cells — use todo-list widget instead\n\n"
        "Write tools attach _meta.content_*_warning when format looks wrong."
    )


def task_description_markup_prompt_text(*, ws_slug: str = "{ws_slug}") -> str:
    """Full task description rules — same HTML editor as KB articles."""

    slug = ws_slug or "{ws_slug}"
    return (
        "O!task task descriptions — content format rules (CKEditor HTML, not Markdown).\n\n"
        f"{TASK_DESCRIPTION_FORMAT_DOC}\n\n"
        f"{TASK_DESCRIPTION_LINK_FORMAT_DOC}\n\n"
        "Before otask_task_create or otask_task_patch with description:\n"
        "- Call otask_help(topic='task-description') for examples.\n\n"
        "Internal link examples:\n"
        f'- KB: <a href="/ws/{slug}/document/{{article_slug}}">Title</a>\n'
        f'- Task: <a href="/ws/{slug}/tasks/{{task_slug}}">#123 Title</a>\n\n'
        "Forbidden:\n"
        "- api.otask.ru, otask.ru/.../articles/, /articles/ paths\n"
        "- Markdown or bare URLs in text (wrap in <a href>)\n"
        "- Raw URL as link text — use human-readable titles\n"
        "- Unicode ☐/☑ for checklists — use otask_task_checklist_change_status instead (add items via UI; no MCP add tool)\n\n"
        "Write tools attach _meta.description_*_warning when format looks wrong."
    )


def kb_links_prompt_text(*, ws_slug: str = "{ws_slug}") -> str:
    """Compact internal link reference for KB articles and task descriptions."""

    slug = ws_slug or "{ws_slug}"
    return (
        "O!task internal links — panel SPA routes only (relative paths in <a href>).\n\n"
        f"Workspace slug placeholder: {slug}\n\n"
        f'- KB article: <a href="/ws/{slug}/document/{{article_slug}}">Title</a>\n'
        f'- Task: <a href="/ws/{slug}/tasks/{{task_slug}}">#N Title</a>\n\n'
        "Never use:\n"
        "- api.otask.ru or https://otask.ru/.../articles/\n"
        "- Path /articles/ — use /document/ for KB\n"
        "- Markdown [text](url) or plain URL text\n\n"
        "Full rules: otask_help(topic='articles') or otask_help(topic='task-description').\n"
        "Or invoke MCP prompt kb-markup / task-description-markup before writing."
    )


def markup_prompt_text(name: str, *, ws_slug: str = "{ws_slug}") -> str | None:
    """Return prompt body for a known markup prompt name."""

    builders = {
        PROMPT_KB_MARKUP: kb_markup_prompt_text,
        PROMPT_TASK_DESCRIPTION: task_description_markup_prompt_text,
        PROMPT_KB_LINKS: kb_links_prompt_text,
    }
    builder = builders.get(name)
    if builder is None:
        return None
    return builder(ws_slug=ws_slug)
