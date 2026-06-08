"""Knowledge-base article-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from ..client import OtaskAPIError
from ..context import ToolContext
from ..server_core import (
    _compact_params,
    _do_request,
    _is_missing,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._article_markup import (
    ARTICLE_CHECKBOX_FORMAT_DOC,
    ARTICLE_CONTENT_FORMAT_DOC,
    ARTICLE_LINK_FORMAT_DOC,
    attach_content_format_warning,
)
from ._envelopes import first_present
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit


def register_articles_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register knowledge-base article tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_articles_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List knowledge base articles in a workspace.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/articles"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"page": page, "per_page": per_page}) or None
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, params=params)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_article_get(
        article_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single knowledge base article by slug."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, article_slug=article_slug)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_article_create(
        name: str | None = None,
        title: str | None = None,
        content: str | None = None,
        parent_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        f"""Create a knowledge base article. Only ``name`` is required.

        {ARTICLE_CONTENT_FORMAT_DOC}
        {ARTICLE_LINK_FORMAT_DOC}
        {ARTICLE_CHECKBOX_FORMAT_DOC}

        Note: the API create endpoint does not persist ``content``.  When
        ``content`` is supplied a follow-up update call is made automatically
        so the returned article includes it.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/articles"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        name = first_present(name, title)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required article create field(s): name",
                missing_fields=["name"],
            )

        body = _compact_params(
            {
                "title": name,
                "parent_id": parent_id,
            }
        )

        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        # The oTask API silently ignores ``content`` on the create endpoint.
        # If content was provided, push it via the update endpoint.
        content_update_warning: str | None = None
        if content is not None and content.strip():
            created_slug: str | None = None
            if isinstance(data, dict):
                nested = data.get("data")
                if isinstance(nested, dict):
                    created_slug = nested.get("slug") or data.get("slug")
                else:
                    created_slug = data.get("slug")
            if created_slug:
                update_endpoint = f"/api/v1/ws/{resolved_ws}/articles/{created_slug}/update"
                try:
                    data = await client.request("POST", update_endpoint, json={"content": content})
                except OtaskAPIError as exc:
                    content_update_warning = (
                        "Article created but content update failed: "
                        f"{exc.message or exc.status_code}"
                    )

        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        if content_update_warning:
            result.setdefault("_meta", {})["content_update_warning"] = content_update_warning
        attach_content_format_warning(result, content)
        return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_article_update(
        article_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        content: str | None = None,
        parent_id: int | str | None = None,
        parent_slug: str | None = None,
    ) -> dict[str, Any]:
        f"""Update a knowledge base article by slug. At least one field is required.

        {ARTICLE_CONTENT_FORMAT_DOC}
        {ARTICLE_LINK_FORMAT_DOC}
        {ARTICLE_CHECKBOX_FORMAT_DOC}
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, article_slug=article_slug)
        body = _compact_params(
            {
                "title": name,
                "content": content,
                "parent_id": parent_id,
                "parent_slug": parent_slug,
            }
        )
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Article update body must not be empty")

        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        attach_content_format_warning(result, content)
        return result

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_article_delete(
        article_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a knowledge base article by slug.

        Performs a two-step archive-then-delete flow because the API
        requires articles to be archived (``is_archive: true``) before
        they can be permanently removed.
        """

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, article_slug=article_slug)

        client = ctx.get_client(config)

        # Step 1: Archive the article via the update endpoint.
        archive_endpoint = f"/api/v1/ws/{resolved_ws}/articles/{article_slug}/update"
        try:
            await client.request("POST", archive_endpoint, json={"is_archive": True})
        except OtaskAPIError as exc:
            return _normalize_error(exc, method="POST", endpoint=archive_endpoint)

        # Step 2: Permanently delete via DELETE on the article resource.
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        return _normalize_success(
            method=method,
            endpoint=endpoint,
            data=data,
        )

    @mcp_server.tool(annotations=_ann())
    async def otask_article_duplicate(
        article_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate a knowledge base article."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}/duplicate"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, article_slug=article_slug)
        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return {
        "otask_articles_list": otask_articles_list,
        "otask_article_get": otask_article_get,
        "otask_article_create": otask_article_create,
        "otask_article_update": otask_article_update,
        "otask_article_delete": otask_article_delete,
        "otask_article_duplicate": otask_article_duplicate,
    }
