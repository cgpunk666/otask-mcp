"""Autonomous extraction - clients domain tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from ..context import ToolContext
from ..server_core import (
    _compact_params,
    _do_request,
    _extract_ws_slug_from_endpoint,
    _is_missing,
    _missing_ws_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit


def register_clients_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register clients tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)



    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_clients_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        f"""List clients with optional pagination and search filters.

        {LIST_PAGINATION_DOC}
        Note: clients API endpoints may return 404 on legacy workspaces.
        This tool falls back to /clients/all when needed.
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/clients"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params(
            {
                "page": page,
                "per_page": per_page,
                "search": search,
            }
        )
        client = ctx.get_client(config)
        data, err = await _do_request(
            client,
            config,
            method,
            endpoint,
            params=params,
            ws_slug=_extract_ws_slug_from_endpoint(endpoint),
        )
        if err is not None:
            # Legacy workspaces can return 404 for /clients while /clients/all works.
            if err.get("status_code") == 404:
                fallback_endpoint = f"/api/v1/ws/{resolved_ws}/clients/all"
                fallback_data, fallback_err = await _do_request(
                    client,
                    config,
                    method,
                    fallback_endpoint,
                    params=params,
                    ws_slug=resolved_ws,
                )
                if fallback_err is None:
                    result = _normalize_success(method=method, endpoint=fallback_endpoint, data=fallback_data)
                    result["fallback"] = True
                    result["fallback_from"] = endpoint
                    return result
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_client_create(
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        company_name: str | None = None,
        description: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a client. Only ``name`` is required.

        Note: clients API may be unavailable (returns 404) on legacy workspaces.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/clients/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required client create field(s): name",
                missing_fields=["name"],
            )

        body = _compact_params(
            {
                "name": name,
                "email": email,
                "phone": phone,
                "company_name": company_name,
                "description": description,
            }
        )

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_client_update(
        client_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        company_name: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Update a client by slug.

        Note: clients API may be unavailable (returns 404) on legacy workspaces.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/clients/{client_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, client_slug=client_slug)
        body = _compact_params(
            {
                "name": name,
                "email": email,
                "phone": phone,
                "company_name": company_name,
                "description": description,
            }
        )
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Client update body must not be empty")

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_clients_export(
        ws_slug: str | None = None,
        format: str | None = None,
    ) -> dict[str, Any]:
        """Export clients from a workspace.

        Note: clients API may be unavailable (returns 404) on legacy workspaces.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/clients/export"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"format": format})
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body or None)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_clients_import(
        file_content: str | None = None,
        format: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Import clients from CSV/spreadsheet payload.

        Note: clients API may be unavailable (returns 404) on legacy workspaces.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/clients/import"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params({"file": file_content, "format": format, "content": file_content})
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body or None)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_clients_import_example(ws_slug: str | None = None) -> dict[str, Any]:
        """Download an example file for client import.

        Note: clients API may be unavailable (returns 404) on legacy workspaces.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/clients/example-import"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_clients_delete(
        client_ids: list[int | str] | None = None,
        ids: list[int | str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Bulk-delete clients.

        Note: clients API may be unavailable (returns 404) on legacy workspaces.
        """

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/clients/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        effective_ids = client_ids or ids
        if not effective_ids:
            return _validation_error(method=method, endpoint=endpoint, error="client_ids must not be empty")
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json={"lists": effective_ids})
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return {
        "otask_clients_list": otask_clients_list,
        "otask_client_create": otask_client_create,
        "otask_client_update": otask_client_update,
        "otask_clients_export": otask_clients_export,
        "otask_clients_import": otask_clients_import,
        "otask_clients_import_example": otask_clients_import_example,
        "otask_clients_delete": otask_clients_delete,
    }