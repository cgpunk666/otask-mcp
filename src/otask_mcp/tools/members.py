"""Autonomous extraction - members domain tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..client import OtaskAPIError
from ..context import ToolContext
from ..server_core import (
    _cached_list_call,
    _compact_params,
    _do_request,
    _extract_ws_slug_from_endpoint,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._annotations import _ann
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit
from ._pagination import paginate_all as _paginate_all
from ._validation import validate_email
from .compact_output import apply_compact_output as _apply_compact_output
from .compact_output import compact_api_response as _compact_api_response


def register_members_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register member-domain tools on the provided FastMCP instance."""



    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_members_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        search: str | None = None,
        format: str = "json",
        fields: list[str] | None = None,
        max_items: int | None = None,
        max_pages: int | None = None,
        auto_paginate: bool = False,
        compact: bool = False,
    ) -> dict[str, Any]:
        f"""List workspace members (paginated).

        {LIST_PAGINATION_DOC}

        Optional optimizations:
        - ``format``: output format — "json" (default), "compact", or "summary".
        - ``fields``: optional list of field names for projection.
        - ``max_items``: cap number of returned items.
        - ``auto_paginate``: fetch multiple pages automatically.
        - ``max_pages``: max pages when auto_paginate is used.

        Note: Results are cached for 120s. Use ``otask_cache_invalidate``
        to force a fresh fetch.
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        # --- validate compaction params ---
        from ..tools.compact_output import validate_compact_params

        compact_err = validate_compact_params(
            format=format if format != "json" else None,
            fields=fields,
            max_items=max_items,
            max_pages=max_pages,
        )
        if compact_err is not None:
            return compact_err

        async def _fetch() -> dict[str, Any]:
            nonlocal endpoint
            base_params = _compact_params({"page": page, "per_page": per_page, "search": search})
            client = ctx.get_client(config)

            # --- auto_paginate path ---
            if auto_paginate:
                pag_params = dict(base_params)
                pag_params.pop("per_page", None)
                pag_params.pop("page", None)
                effective_page_size = per_page if isinstance(per_page, int) and per_page > 0 else 50
                effective_max_pages = max_pages if isinstance(max_pages, int) and max_pages > 0 else 20

                pag_result, pag_err = await _paginate_all(
                    _do_request,
                    client,
                    config,
                    method,
                    endpoint,
                    params=pag_params,
                    page_size=effective_page_size,
                    max_pages=effective_max_pages,
                    data_key="data",
                    ws_slug=_extract_ws_slug_from_endpoint(endpoint),
                )
                if pag_err is not None:
                    return pag_err

                all_items = pag_result.get("items", []) if pag_result else []

                # Apply client-side search if needed
                filtered_client_side = False
                if search is not None and str(search).strip():
                    from ..tools._member_resolver import apply_members_list_search

                    wrapped = {"data": {"list": all_items}}
                    filtered_wrapped, filtered_client_side = apply_members_list_search(wrapped, search)
                    all_items = filtered_wrapped.get("data", {}).get("list", [])

                compact_data = {
                    "count": len(all_items),
                    "items": all_items,
                }
                result = _normalize_success(method=method, endpoint=endpoint, data=compact_data)
                result["params"] = _compact_params({**base_params, "page": page, "auto_paginate": True})
                _meta_members: dict[str, Any] = {
                    "pagination": {
                        "pages_fetched": pag_result.get("pages_fetched", 0) if pag_result else 0,
                        "total": pag_result.get("total") if pag_result else None,
                        "truncated": pag_result.get("truncated", False) if pag_result else False,
                    },
                }
                if filtered_client_side:
                    _meta_members["filtered_client_side"] = True
                    _meta_members["search"] = search
                result["_meta"] = _meta_members
                result = _apply_compact_output(result, format=format, fields=fields, max_items=max_items)
                if compact:
                    result = dict(result)
                    result["data"] = _compact_api_response(result.get("data"))
                    result["compact"] = True
                return result

            # --- single-page path ---
            data, err = await _do_request(
                client,
                config,
                method,
                endpoint,
                params=base_params,
                ws_slug=_extract_ws_slug_from_endpoint(endpoint),
            )
            if err is not None and err.get("status_code") == 404:
                list_endpoint = f"/api/v1/ws/{resolved_ws}/members/list"
                list_data, list_err = await _do_request(
                    client,
                    config,
                    method,
                    list_endpoint,
                    params=base_params,
                    ws_slug=resolved_ws,
                )
                if list_err is None:
                    data = list_data
                    endpoint = list_endpoint
                    err = None
            if err is not None:
                return err
            filtered_client_side = False
            if search is not None and str(search).strip():
                from ..tools._member_resolver import apply_members_list_search

                data, filtered_client_side = apply_members_list_search(data, search)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            if filtered_client_side:
                result["_meta"] = {"filtered_client_side": True, "search": search}
            result = _apply_compact_output(result, format=format, fields=fields, max_items=max_items)
            if compact:
                result = dict(result)
                result["data"] = _compact_api_response(result.get("data"))
                result["compact"] = True
            return result

        return await _cached_list_call(
            "otask_members_list",
            resolved_ws,
            _compact_params({"page": page, "per_page": per_page, "search": search, "auto_paginate": auto_paginate, "format": format, "compact": compact}),
            _fetch,
        )

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_member_get(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get detailed info for a workspace member."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{member_id}/info"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, member_id=member_id)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_member_invite(
        emails: list[str],
        ws_slug: str | None = None,
        role_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Invite users to a workspace by email."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/invite"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        if not emails:
            return _validation_error(method=method, endpoint=endpoint, error="emails must not be empty")
        for i, email_addr in enumerate(emails):
            email_err = validate_email(email_addr)
            if email_err is not None:
                return _validation_error(
                    method=method, endpoint=endpoint,
                    error=f"emails[{i}]: {email_err}",
                    field="emails",
                )
        body = _compact_params({"emails": emails, "role_id": role_id})

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)
        if err is not None:
            return err

        result = _normalize_success(method=method, endpoint=endpoint, data=data)

        # Extract invite/member IDs from common response shapes
        invite_ids: list[dict[str, Any]] = []
        if isinstance(data, dict):
            # data.data may contain a list of invited members
            payload = data.get("data", data)
            if isinstance(payload, list):
                for item in payload:
                    if isinstance(item, dict):
                        mid = item.get("id") or item.get("member_id") or item.get("invite_id")
                        if mid is not None:
                            invite_ids.append({"id": mid, "email": item.get("email")})
            elif isinstance(payload, dict):
                # Single invite response
                items = payload.get("members") or payload.get("invites") or []
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, dict):
                            mid = item.get("id") or item.get("member_id") or item.get("invite_id")
                            if mid is not None:
                                invite_ids.append({"id": mid, "email": item.get("email")})
                else:
                    mid = payload.get("id") or payload.get("member_id") or payload.get("invite_id")
                    if mid is not None:
                        invite_ids.append({"id": mid, "email": payload.get("email")})

        if invite_ids:
            result["invite_ids"] = invite_ids

        return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_member_change_role(
        member_id: int | str,
        role_slug: str | None = None,
        role_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Change a workspace member's role. Provide either ``role_slug`` or ``role_id``."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/change-role"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = {"member_id": member_id}
        if role_slug is not None:
            body["role_slug"] = role_slug
        elif role_id is not None:
            body["role_id"] = role_id
        else:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Either role_slug or role_id is required",
            )

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_member_remove(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Remove a member from a workspace."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{member_id}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, member_id=member_id)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_member_info(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get detailed info about a workspace member."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/info"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_member_update(
        member_id: int | str,
        ws_slug: str | None = None,
        role_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Update a workspace member (e.g. change role)."""

        method = "PUT"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        body = _compact_params({"role_id": role_id})
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Update body must not be empty")

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_member_destroy(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Remove a member from the workspace."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_member_cancel_invite(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Cancel a pending workspace invitation."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/cancel"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            if err.get("status_code") == 404:
                invite_endpoint = f"/api/v1/ws/{resolved_ws}/members/{member_id}/invite"
                invite_data, invite_err = await _do_request(client, config, method, invite_endpoint, ws_slug=resolved_ws)
                if invite_err is not None:
                    return invite_err
                result = _normalize_success(method=method, endpoint=invite_endpoint, data=invite_data)
                result["fallback"] = True
                result["fallback_from"] = endpoint
                return result
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_member_accept(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Accept a workspace invitation."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/accept"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_member_cancel(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Cancel a pending workspace invitation (alias for ``otask_member_cancel_invite``)."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/cancel"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            if err.get("status_code") == 404:
                invite_endpoint = f"/api/v1/ws/{resolved_ws}/members/{member_id}/invite"
                invite_data, invite_err = await _do_request(client, config, method, invite_endpoint, ws_slug=resolved_ws)
                if invite_err is not None:
                    return invite_err
                result = _normalize_success(method=method, endpoint=invite_endpoint, data=invite_data)
                result["fallback"] = True
                result["fallback_from"] = endpoint
                return result
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_members_export(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Export workspace members list."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/export"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_member_resolve(
        query: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Resolve a workspace member by id/name/email/slug with relevance ordering."""

        method = "GET"
        config = ctx.config_factory()
        endpoint_template = "/api/v1/ws/{ws_slug}/members"
        try:
            from ..tools._member_resolver import resolve_member
            result = await resolve_member(query, ws_slug, config=config)
        except ValueError as exc:
            if "workspace" in str(exc).lower():
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            resolved_ws_fallback = _resolve_ws_slug(config, ws_slug) or ""
            return _validation_error(method=method, endpoint=endpoint_template.format(ws_slug=resolved_ws_fallback), error=str(exc), field="query")
        if "error" in result:
            return result["error"]
        resolved_ws = _resolve_ws_slug(config, ws_slug) or ""
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        return _normalize_success(method=method, endpoint=endpoint, data=result)

    return {"otask_members_list": otask_members_list, "otask_member_get": otask_member_get, "otask_member_invite": otask_member_invite, "otask_member_change_role": otask_member_change_role, "otask_member_remove": otask_member_remove, "otask_member_info": otask_member_info, "otask_member_update": otask_member_update, "otask_member_destroy": otask_member_destroy, "otask_member_cancel_invite": otask_member_cancel_invite, "otask_member_cancel": otask_member_cancel, "otask_member_accept": otask_member_accept, "otask_members_export": otask_members_export, "otask_member_resolve": otask_member_resolve}