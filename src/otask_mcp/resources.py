"""MCP Resources for oTask — articles and storage metadata.

Registers ``otask://`` URI resources with FastMCP so MCP clients can read
KB articles and storage file metadata directly without calling tools.

Safety boundary
---------------
- All resources are **read-only** — no create/update/delete operations.
- Storage resources expose only **file metadata** (name, size, mime type,
  timestamps), never raw file content.
- Every resource handler shares the same ``OtaskClient`` lifecycle and
  auth as regular tools via the injected ``ToolContext``.
"""

from __future__ import annotations

import textwrap
from typing import Any

from mcp.server.fastmcp import FastMCP

from .client import OtaskAPIError
from .context import ToolContext
from .server_core import _do_request, _resolve_ws_slug

# ── Resource URI templates ──────────────────────────────────────────────────

ARTICLE_URI = "otask://articles/{article_slug}"
STORAGE_URI = "otask://storage/{media_slug}"


def _article_summary(data: dict[str, Any]) -> str:
    """Render an article as markdown-safe plain text for MCP clients."""
    title = data.get("name") or data.get("title") or "(untitled)"
    body = data.get("content") or data.get("description") or ""
    # Wrap at 120 chars for readability; keep links intact.
    wrapped = "\n".join(
        textwrap.fill(line, width=120) if line else "" for line in body.splitlines()
    )
    return f"# {title}\n\n{wrapped}"


def _storage_metadata(data: dict[str, Any]) -> str:
    """Return storage file metadata as JSON-safe markdown code block."""
    import json as _json

    safe: dict[str, Any] = {}
    for field in (
        "id",
        "slug",
        "name",
        "filename",
        "file_name",
        "folderNew",
        "size",
        "mime_type",
        "mediaType",
        "created_at",
        "updated_at",
    ):
        if field in data:
            safe[field] = data[field]
    return "```json\n" + _json.dumps(safe, indent=2, ensure_ascii=False, default=str) + "\n```"


# ── Registration ────────────────────────────────────────────────────────────


def register_resources(mcp_server: FastMCP, *, ctx: ToolContext) -> None:
    """Register read-only oTask resources on the MCP server.

    Called once during server bootstrap, after tools are registered.
    Uses the same ``ToolContext`` as tools for config/client lifecycle.
    """

    @mcp_server.resource(
        uri=ARTICLE_URI,
        name="oTask KB article",
        title="oTask Knowledge Base Article",
        description="Read a knowledge base article by its slug identifier.",
        mime_type="text/markdown",
    )
    async def read_article(article_slug: str) -> str:
        """Return the article content as markdown."""
        config = ctx.config_factory()
        ws_slug = _resolve_ws_slug(config, None)
        if not ws_slug:
            return "Error: no workspace configured. Set OTASK_DEFAULT_WS_SLUG."

        client = ctx.get_client(config)
        endpoint = f"/api/v1/ws/{ws_slug}/articles/{article_slug}"
        try:
            data, err = await _do_request(client, config, "GET", endpoint)
        except OtaskAPIError as exc:
            return f"Error reading article: {exc.message} (HTTP {exc.status_code})"
        if err is not None:
            return f"Error reading article: {err.get('error', 'unknown')}"

        return _article_summary(data)

    @mcp_server.resource(
        uri=STORAGE_URI,
        name="oTask storage file metadata",
        title="oTask Storage File Metadata",
        description="Read metadata for a stored file by its media slug. Does not expose raw file content.",
        mime_type="application/json",
    )
    async def read_storage_metadata(media_slug: str) -> str:
        """Return storage file metadata as a JSON block."""
        config = ctx.config_factory()
        ws_slug = _resolve_ws_slug(config, None)
        if not ws_slug:
            return "Error: no workspace configured. Set OTASK_DEFAULT_WS_SLUG."

        client = ctx.get_client(config)
        endpoint = f"/api/v1/ws/{ws_slug}/storages/{media_slug}"
        try:
            data, err = await _do_request(client, config, "GET", endpoint)
        except OtaskAPIError as exc:
            return f"Error reading storage metadata: {exc.message} (HTTP {exc.status_code})"
        if err is not None:
            return f"Error reading storage metadata: {err.get('error', 'unknown')}"

        return _storage_metadata(data)
