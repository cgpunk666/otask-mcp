"""Autonomous extraction - clients domain tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit


def register_clients_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register clients tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)


    def _compact_params(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_params"](*args, **kwargs)

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _do_request(*args: Any, **kwargs: Any) -> Any:
        return helpers["_do_request"](*args, **kwargs)

    def _extract_ws_slug_from_endpoint(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_ws_slug_from_endpoint"](*args, **kwargs)

    def _get_client(*args: Any, **kwargs: Any) -> Any:
        return helpers["_get_client"](*args, **kwargs)

    def _is_missing(*args: Any, **kwargs: Any) -> Any:
        return helpers["_is_missing"](*args, **kwargs)

    def _missing_ws_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_missing_ws_error"](*args, **kwargs)

    def _normalize_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_error"](*args, **kwargs)

    def _normalize_success(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_success"](*args, **kwargs)

    def _resolve_ws_slug(*args: Any, **kwargs: Any) -> Any:
        return helpers["_resolve_ws_slug"](*args, **kwargs)

    def _validation_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_validation_error"](*args, **kwargs)

    OtaskAPIError = helpers["OtaskAPIError"]


    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_clients_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        """List clients with optional pagination and search filters.

        {pagination_doc}
        """.format(pagination_doc=LIST_PAGINATION_DOC)

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = _config_factory()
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
        client = _get_client(config)
        data, err = _do_request(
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
                fallback_data, fallback_err = _do_request(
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
    def otask_client_create(
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        company_name: str | None = None,
        description: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a client. Only ``name`` is required."""

        method = "POST"
        config = _config_factory()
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

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_client_update(
        client_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        company_name: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Update a client by slug."""

        method = "POST"
        config = _config_factory()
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

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_clients_export(
        ws_slug: str | None = None,
        format: str | None = None,
    ) -> dict[str, Any]:
        """Export clients from a workspace."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/clients/export"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"format": format})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return {"otask_clients_list": otask_clients_list, "otask_client_create": otask_client_create, "otask_client_update": otask_client_update, "otask_clients_export": otask_clients_export}