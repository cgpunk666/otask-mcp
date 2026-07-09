"""Helpers for task description format (CKEditor HTML, same as KB articles)."""

from __future__ import annotations

import re

from ._article_markup import (
    content_has_bad_otask_links,
    content_has_unicode_checkboxes,
    content_looks_like_markdown,
)

_PLAIN_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
_OTASK_INTERNAL_URL_RE = re.compile(
    r"https?://(?:otask\.ru|panel\.otask\.ru|api\.otask\.ru)/[^\s<>\"']+",
    re.I,
)
_HREF_ATTR_RE = re.compile(r"""href\s*=\s*(["'])(.*?)\1""", re.I | re.S)

TASK_DESCRIPTION_FORMAT_DOC = (
    "Task ``description`` must be CKEditor 5 HTML, not Markdown. "
    "Use <p>, <strong>, <ul>/<li>, <a href=\"...\">. "
    "Help: otask_help(topic='task-description')."
)

TASK_DESCRIPTION_LINK_FORMAT_DOC = (
    "Internal links must use panel SPA routes (relative paths): "
    "KB article → ``/ws/{ws_slug}/document/{article_slug}``; "
    "task → ``/ws/{ws_slug}/tasks/{task_slug}``. "
    "Never api.otask.ru, otask.ru/.../articles/, or bare URLs in text."
)

SERVER_INSTRUCTIONS_TASK_DESCRIPTION = (
    "Task descriptions: CKEditor HTML like KB articles. "
    "Links: /ws/{ws_slug}/document/{slug} or /tasks/{slug} in <a href>. "
    "Before write: otask_help(topic='task-description') or "
    "otask_list_prompts(name='task-description-markup')."
)


def _strip_hrefs_and_anchors(text: str) -> str:
    """Remove href values and anchor elements so plain URL detection ignores linked URLs."""
    without_hrefs = _HREF_ATTR_RE.sub("", text)
    return re.sub(r"<a\b[^>]*>.*?</a>", "", without_hrefs, flags=re.I | re.S)


def description_has_plain_urls(content: str | None) -> bool:
    """True when bare http(s) URLs appear outside ``<a href>`` (not clickable in UI)."""
    if not content or not str(content).strip():
        return False
    stripped = _strip_hrefs_and_anchors(str(content))
    # External URLs (e.g. Google Drive) in plain text are also non-clickable in oTask.
    return bool(_PLAIN_URL_RE.search(stripped))


def description_has_bad_links(content: str | None) -> bool:
    """True when description uses wrong internal link paths or otask public/API URLs in href."""
    if not content or not str(content).strip():
        return False
    text = str(content)
    if content_has_bad_otask_links(text):
        return True
    for _quote, href in _HREF_ATTR_RE.findall(text):
        if _OTASK_INTERNAL_URL_RE.search(href) and "/document/" not in href and "/tasks/" not in href:
            return True
        if re.search(r"/articles/", href, re.I):
            return True
    return False


def description_looks_like_markdown(content: str | None) -> bool:
    """Alias for article markdown detection — task descriptions use the same editor."""
    return content_looks_like_markdown(content)


def markdown_description_warning() -> str:
    return (
        "Task description looks like Markdown. O!task uses CKEditor HTML — "
        "Markdown displays broken or without clickable links. Convert to HTML "
        "(e.g. [text](url) → <a href=\"/ws/.../document/slug\">text</a>). "
        "See otask_help(topic='task-description')."
    )


def bad_links_description_warning() -> str:
    return (
        "Task description has invalid internal links. Use panel SPA routes in <a href>: "
        "KB → /ws/{ws_slug}/document/{article_slug}, "
        "task → /ws/{ws_slug}/tasks/{task_slug}. "
        "Never otask.ru/.../articles/, api.otask.ru, or raw URL as link text. "
        "See otask_help(topic='task-description')."
    )


def plain_urls_description_warning() -> str:
    return (
        "Task description contains plain URL text without <a href>. "
        "URLs pasted as text are not clickable in the oTask UI — wrap them: "
        "<a href=\"/ws/{ws_slug}/document/{slug}\">Title</a>. "
        "See otask_help(topic='task-description')."
    )


def unicode_checkbox_description_warning() -> str:
    return (
        "Task description uses unicode checkbox characters (☐/☑). "
        "Use otask_task_checklist_change_status for checklist toggles (no MCP add tool; adding items is UI/upstream), not description text. "
        "See otask_help(topic='complete-task')."
    )


def attach_description_format_warning(result: dict, description: str | None) -> None:
    """Add description warnings to ``result['_meta']`` when format issues are detected."""
    if description is None or not str(description).strip():
        return
    warnings: dict[str, str] = {}
    if description_looks_like_markdown(description):
        warnings["description_format_warning"] = markdown_description_warning()
    if description_has_bad_links(description):
        warnings["description_link_warning"] = bad_links_description_warning()
    if description_has_plain_urls(description):
        warnings["description_plain_url_warning"] = plain_urls_description_warning()
    if content_has_unicode_checkboxes(description):
        warnings["description_checkbox_warning"] = unicode_checkbox_description_warning()
    if not warnings:
        return
    meta = result.setdefault("_meta", {})
    meta.update(warnings)
    meta["help_topic"] = "task-description"
