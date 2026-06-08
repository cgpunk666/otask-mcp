"""Helpers for KB article content format (CKEditor HTML, not Markdown)."""

from __future__ import annotations

import re

_HEADING_RE = re.compile(r"^#{1,6}\s", re.MULTILINE)
_BOLD_RE = re.compile(r"(?:\*\*.+?\*\*|__.+?__)")
_HR_RE = re.compile(r"^---\s*$", re.MULTILINE)
_LINK_RE = re.compile(r"\[[^\]]+\]\([^)]+\)")
_TABLE_RE = re.compile(r"\|.+\|")
_API_HREF_RE = re.compile(r'href=["\']https?://api\.otask\.ru[^"\']*["\']', re.I)
_ARTICLES_PATH_RE = re.compile(
    r'href=["\'](?:https?://[^"\']+)?(?:/ws/[^"\']+/articles/|/[^"\']+/articles/)',
    re.I,
)
_OTASK_PUBLIC_HREF_RE = re.compile(
    r'href=["\']https?://(?:otask\.ru|api\.otask\.ru)/',
    re.I,
)
_UNICODE_CHECKBOX_RE = re.compile(r"[☐☑☒□■]")

ARTICLE_CONTENT_FORMAT_DOC = (
    "Article ``content`` must be CKEditor 5 HTML, not Markdown. "
    "Use <h2>/<h3>, <p>, <strong>, <ul>/<li>, <a href=\"...\">, "
    "<table><tbody><tr><td>. Markdown (# headings, **bold**, [text](url)) "
    "renders broken in the O!task UI. Help: otask_help(topic='articles')."
)

ARTICLE_LINK_FORMAT_DOC = (
    "Internal links must use panel SPA routes (relative paths), not api.otask.ru: "
    "task → ``/ws/{ws_slug}/tasks/{task_slug}``, "
    "KB article → ``/ws/{ws_slug}/document/{article_slug}`` (not ``/articles/``)."
)

ARTICLE_CHECKBOX_FORMAT_DOC = (
    "Checkboxes must use the CKEditor todo-list widget "
    "(``<ul class=\"todo-list\">`` with ``<input type=\"checkbox\" disabled>``), "
    "not unicode ☐/☑ characters in table cells."
)

SERVER_INSTRUCTIONS_KB_MARKUP = (
    "KB articles: content must be CKEditor HTML, not Markdown. "
    "Internal links: /ws/{ws_slug}/tasks/{slug} or /document/{slug} (never api.otask.ru). "
    "Checkboxes: use todo-list widget, not ☐/☑. "
    "Before write: otask_help(topic='articles') or otask_list_prompts(name='kb-markup')."
)


def content_looks_like_markdown(content: str | None) -> bool:
    """True when content appears to use Markdown instead of CKEditor HTML."""
    if not content or not str(content).strip():
        return False
    text = str(content)
    if text.lstrip().startswith("<"):
        return False
    return bool(
        _HEADING_RE.search(text)
        or _BOLD_RE.search(text)
        or _HR_RE.search(text)
        or _LINK_RE.search(text)
        or _TABLE_RE.search(text)
    )


def content_has_bad_otask_links(content: str | None) -> bool:
    """True when content uses api.otask.ru hrefs or /articles/ instead of /document/."""
    if not content or not str(content).strip():
        return False
    text = str(content)
    return bool(
        _API_HREF_RE.search(text)
        or _ARTICLES_PATH_RE.search(text)
        or _OTASK_PUBLIC_HREF_RE.search(text)
    )


def content_has_unicode_checkboxes(content: str | None) -> bool:
    """True when content uses unicode checkbox characters instead of todo-list markup."""
    if not content or not str(content).strip():
        return False
    return bool(_UNICODE_CHECKBOX_RE.search(str(content)))


def markdown_content_warning() -> str:
    """Warning string for ``_meta`` when Markdown content is detected."""
    return (
        "Article content looks like Markdown. O!task KB uses CKEditor HTML — "
        "Markdown displays broken in the UI. Convert to HTML "
        "(e.g. # title → <h2>, **bold** → <strong>, [text](url) → <a href=\"url\">). "
        "See otask_help(topic='articles')."
    )


def bad_links_content_warning() -> str:
    """Warning string for ``_meta`` when internal link paths are wrong."""
    return (
        "Article content has invalid internal links. Use panel SPA routes, not api.otask.ru: "
        "tasks → /ws/{ws_slug}/tasks/{task_slug}, "
        "articles → /ws/{ws_slug}/document/{article_slug}. "
        "See otask_help(topic='articles')."
    )


def unicode_checkbox_content_warning() -> str:
    """Warning string for ``_meta`` when unicode checkboxes are detected."""
    return (
        "Article content uses unicode checkbox characters (☐/☑). "
        "Use CKEditor todo-list widget: "
        '<ul class="todo-list"><li><label class="todo-list__label">'
        '<input type="checkbox" disabled>'
        '<span class="todo-list__label__description">&nbsp;</span></label></li></ul>. '
        "See otask_help(topic='articles')."
    )


def attach_content_format_warning(result: dict, content: str | None) -> None:
    """Add content warnings to ``result['_meta']`` when format issues are detected."""
    if content is None or not str(content).strip():
        return
    meta = result.setdefault("_meta", {})
    has_issue = False
    if content_looks_like_markdown(content):
        meta["content_format_warning"] = markdown_content_warning()
        has_issue = True
    if content_has_bad_otask_links(content):
        meta["content_link_warning"] = bad_links_content_warning()
        has_issue = True
    if content_has_unicode_checkboxes(content):
        meta["content_checkbox_warning"] = unicode_checkbox_content_warning()
        has_issue = True
    if has_issue:
        meta["help_topic"] = "articles"
