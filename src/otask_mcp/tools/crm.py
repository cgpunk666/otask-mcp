"""CRM-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from otask_mcp.tools._crm_bulk_delete import (
    apply_delete_verification_meta,
    delete_and_verify_with_retry,
    resolve_company_ids_for_bulk_delete,
    resolve_contact_ids_for_bulk_delete,
)
from otask_mcp.tools._crm_helpers import (
    _compact_crm_company,
    _compact_crm_contact,
    _compact_crm_deal,
    build_crm_company_api_body,
    build_crm_contact_api_body,
    build_crm_custom_field_maps,
    build_crm_deal_api_body,
    build_deal_list_lookups,
    enrich_crm_company_record,
    extract_crm_company_identity,
    extract_crm_deal_identity,
    fetch_crm_company_custom_field_definitions,
    prepare_crm_company_write_body,
    resolve_deal_funnel_and_status,
)
from otask_mcp.tools._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit

from ..client import OtaskAPIError
from ..context import ToolContext
from ..server_core import (
    _compact_collection_response,
    _compact_params,
    _do_request,
    _extract_items,
    _extract_ws_slug_from_endpoint,
    _is_missing,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _post_json,
    _resolve_ws_slug,
    _validation_error,
)
from ._annotations import _ann
from ._pagination import paginate_all as _paginate_all
from ._validation import validate_amount, validate_non_empty


def register_crm_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register CRM-domain tools on the provided FastMCP instance."""

    def _resolve_slug_identifier(
        slug: str | int | None,
        entity_id: int | str | None,
        *,
        slug_field: str,
        method: str,
        endpoint: str,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Accept slug or numeric id and return a URL path segment."""

        if not _is_missing(slug):
            return str(slug), None
        if entity_id is not None and not _is_missing(entity_id):
            return str(entity_id), None
        return None, _validation_error(
            method=method,
            endpoint=endpoint,
            error=f"{slug_field} or {slug_field.replace('_slug', '_id')} must be provided",
            field=slug_field,
        )

    def _resolve_deal_identifier(
        deal_slug: str | int | None,
        deal_id: int | str | None,
        *,
        method: str,
        endpoint: str,
    ) -> tuple[str | None, dict[str, Any] | None]:
        return _resolve_slug_identifier(
            deal_slug,
            deal_id,
            slug_field="deal_slug",
            method=method,
            endpoint=endpoint,
        )

    def _resolve_company_identifier(
        company_slug: str | int | None,
        company_id: int | str | None,
        *,
        method: str,
        endpoint: str,
    ) -> tuple[str | None, dict[str, Any] | None]:
        return _resolve_slug_identifier(
            company_slug,
            company_id,
            slug_field="company_slug",
            method=method,
            endpoint=endpoint,
        )

    def _resolve_contact_identifier(
        contact_slug: str | int | None,
        contact_id: int | str | None,
        *,
        method: str,
        endpoint: str,
    ) -> tuple[str | None, dict[str, Any] | None]:
        return _resolve_slug_identifier(
            contact_slug,
            contact_id,
            slug_field="contact_slug",
            method=method,
            endpoint=endpoint,
        )

    # ------------------------------------------------------------------
    # CRM Read tools
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_funnels_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List CRM funnels in a workspace.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"page": page, "per_page": per_page})
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, params=params or None)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_funnel_statuses_list(
        ws_slug: str | None = None,
        funnel_id: int | str | None = None,
        funnel: int | str | None = None,
        include_archive: bool | int | str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List CRM funnel statuses using oTask's flexible POST filter body.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/statuses"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        # --- Validate funnel is not an empty string ---
        for param_name, param_val in [("funnel_id", funnel_id), ("funnel", funnel)]:
            err = validate_non_empty(param_val, param_name)
            if err is not None:
                return _validation_error(
                    method=method, endpoint=endpoint, error=err, field=param_name
                )

        body = _compact_params(
            {
                "funnel_id": funnel_id,
                "funnel": funnel,
                "include_archive": include_archive,
                "page": page,
                "per_page": per_page,
            }
        )

        result = await _post_json(endpoint, body=body)
        if result.get("ok") is True:
            result["params"] = body
        return result

    # ------------------------------------------------------------------
    # Funnel CRUD tools
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_funnel_get(
        funnel: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single CRM funnel by slug or id.

        ``funnel`` is the funnel slug or numeric id.
        """
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_funnel_create(
        name: str | None = None,
        description: str | None = None,
        color: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a CRM funnel. ``name`` is required."""
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required CRM funnel create field(s): name",
                missing_fields=["name"],
            )

        body = _compact_params(
            {
                "name": name,
                "description": description,
                "color": color,
            }
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_funnel_update(
        funnel: str | int,
        ws_slug: str | None = None,
        name: str | None = None,
        description: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Update a CRM funnel by slug or id.

        All fields (``name``, ``description``, ``color``) are optional.
        """
        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
        body = _compact_params(
            {
                "name": name,
                "description": description,
                "color": color,
            }
        )
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="CRM funnel update body must not be empty",
            )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_funnel_delete(
        funnel: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a CRM funnel permanently by slug or id.

        WARNING: This is a destructive operation. There is no undo.
        """
        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_funnel_duplicate(
        funnel: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate a CRM funnel by slug or id.

        Creates a copy of the funnel including its statuses.
        """
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/duplicate"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_funnel_status_create(
        funnel: str | int,
        name: str | None = None,
        color: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a CRM funnel status. ``name`` is required.

        ``color`` is an optional hex color string (e.g. ``\"#FF5733\"``).
        """
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required CRM funnel status create field(s): name",
                missing_fields=["name"],
            )

        body = _compact_params(
            {
                "name": name,
                "color": color,
            }
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_funnel_status_update(
        funnel: str | int,
        status: str | int,
        ws_slug: str | None = None,
        name: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Update a CRM funnel status by slug or id.

        All fields (``name``, ``color``) are optional.
        """
        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, funnel=funnel, status=status
        )
        body = _compact_params(
            {
                "name": name,
                "color": color,
            }
        )
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="CRM funnel status update body must not be empty",
            )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_funnel_status_delete(
        funnel: str | int,
        status: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a CRM funnel status permanently by slug or id.

        WARNING: This is a destructive operation. There is no undo.
        """
        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, funnel=funnel, status=status
        )
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_deals_list(
        funnel: int | str,
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        query: str | None = None,
        status_id: int | str | None = None,
    ) -> dict[str, Any]:
        f"""List raw CRM deals for a funnel with optional server-side filters.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        # --- Validate funnel is not an empty string ---
        funnel_err = validate_non_empty(funnel, "funnel")
        if funnel_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint_template, error=funnel_err, field="funnel"
            )

        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
        body = _compact_params(
            {"page": page, "per_page": per_page, "query": query, "status_id": status_id}
        )

        result = await _post_json(endpoint, body=body)
        if result.get("ok") is True:
            result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_deals_compact_list(
        funnel: int | str,
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        query: str | None = None,
        status_id: int | str | None = None,
        include_raw: bool = False,
        auto_paginate: bool = False,
    ) -> dict[str, Any]:
        f"""List CRM deals for a funnel and return lightweight deal records.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        # --- Validate funnel is not an empty string ---
        funnel_err = validate_non_empty(funnel, "funnel")
        if funnel_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint_template, error=funnel_err, field="funnel"
            )

        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
        body = _compact_params(
            {"page": page, "per_page": per_page, "query": query, "status_id": status_id}
        )

        client = ctx.get_client(config)

        # --- auto_paginate path ---
        if auto_paginate:
            pag_body = {k: v for k, v in body.items() if k not in ("page", "per_page")}
            effective_page_size = per_page if isinstance(per_page, int) and per_page > 0 else 50

            pag_result, pag_err = await _paginate_all(
                _do_request,
                client,
                config,
                method,
                endpoint,
                json_body=pag_body if pag_body else None,
                page_size=effective_page_size,
                max_pages=20,
                data_key="data",
                ws_slug=_extract_ws_slug_from_endpoint(endpoint),
            )
            if pag_err is not None:
                return pag_err

            raw_items: list[Any] = pag_result.get("items", []) if pag_result else []
            items = [
                _compact_crm_deal(deal, funnel_name=str(funnel) if funnel is not None else None)
                for deal in raw_items
            ]
            compact_data: dict[str, Any] = {
                "count": len(items),
                "items": items,
            }
            result = _normalize_success(method=method, endpoint=endpoint, data=compact_data)
            result["_meta"] = {
                "pagination": {
                    "pages_fetched": pag_result.get("pages_fetched", 0) if pag_result else 0,
                    "total": pag_result.get("total") if pag_result else None,
                    "truncated": pag_result.get("truncated", False) if pag_result else False,
                },
            }
            result["params"] = _compact_params({**body, "auto_paginate": True})
            return result

        # Standard single-page path
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err

        lookups = build_deal_list_lookups(data)
        items = [
            _compact_crm_deal(
                deal,
                funnel_name=str(funnel) if funnel is not None else None,
                lookups=lookups,
            )
            for deal in _extract_items(data, candidate_keys=("deals", "items", "records", "data"))
        ]
        result = _compact_collection_response(
            method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw
        )
        result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_contacts_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        query: str | None = None,
        include_raw: bool = False,
    ) -> dict[str, Any]:
        f"""List CRM contacts with pagination/search and return compact records.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params({"page": page, "per_page": per_page, "query": query})

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err

        items = [
            _compact_crm_contact(contact)
            for contact in _extract_items(
                data, candidate_keys=("contacts", "items", "records", "data")
            )
        ]
        result = _compact_collection_response(
            method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw
        )
        result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_companies_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        query: str | None = None,
        include_raw: bool = False,
    ) -> dict[str, Any]:
        f"""List CRM companies with pagination/search and return compact records.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params({"page": page, "per_page": per_page, "query": query})

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err

        items = [
            _compact_crm_company(company)
            for company in _extract_items(
                data, candidate_keys=("companies", "items", "records", "data")
            )
        ]
        result = _compact_collection_response(
            method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw
        )
        result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_company_get(
        company_slug: str | int | None = None,
        company_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single CRM company by slug or id.

        ``company_id`` (int) can be used as alternative to ``company_slug``.
        """

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/{company}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_company, id_err = _resolve_company_identifier(
            company_slug,
            company_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, company=resolved_company)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err

        id_to_name: dict[Any, str] = {}
        custom_fields_warning: str | None = None
        try:
            definitions = await fetch_crm_company_custom_field_definitions(client, resolved_ws)
            _, id_to_name = build_crm_custom_field_maps(definitions)
        except OtaskAPIError as exc:
            custom_fields_warning = (
                f"Custom field definitions unavailable: {exc.message or exc.status_code}"
            )
        if isinstance(data, dict):
            payload = data.get("data", data)
            if isinstance(payload, dict):
                data["data"] = enrich_crm_company_record(payload, id_to_name=id_to_name or None)
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        if custom_fields_warning:
            result.setdefault("_meta", {})["custom_fields_warning"] = custom_fields_warning
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_contact_get(
        contact_slug: str | int | None = None,
        contact_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single CRM contact by slug or id.

        ``contact_id`` (int) can be used as alternative to ``contact_slug``.
        """

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts/{contact}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_contact, id_err = _resolve_contact_identifier(
            contact_slug,
            contact_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, contact=resolved_contact)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM Write tools
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_contact_create(
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        company_id: int | str | None = None,
        position: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a CRM contact. ``name`` is required and maps to the API's display
        name field."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required CRM contact create field(s): name",
                missing_fields=["name"],
            )

        body = build_crm_contact_api_body(
            name=name,
            email=email,
            phone=phone,
            company_id=company_id,
            position=position,
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_contact_update(
        contact_slug: str | int | None = None,
        contact_id: int | str | None = None,
        ws_slug: str | None = None,
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        company_id: int | str | None = None,
        position: str | None = None,
    ) -> dict[str, Any]:
        """Update a CRM contact by slug or id. Pass ``name`` to update the display name.

        ``contact_id`` (int) can be used as alternative to ``contact_slug``.
        """

        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts/{contact_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_contact, id_err = _resolve_contact_identifier(
            contact_slug,
            contact_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, contact_slug=resolved_contact)
        body = build_crm_contact_api_body(
            name=name,
            email=email,
            phone=phone,
            company_id=company_id,
            position=position,
        )
        if not body:
            return _validation_error(
                method=method, endpoint=endpoint, error="CRM contact update body must not be empty"
            )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_company_create(
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        website: str | None = None,
        address: str | None = None,
        inn: str | None = None,
        description: str | None = None,
        custom_fields: dict[str, Any] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a CRM company. Only ``name`` is required.

        All optional fields (``email``, ``phone``, ``website``, ``address``,
        ``description``, ``inn``, ``custom_fields``) are sent in a follow-up
        PATCH request to ensure they persist even if the POST create endpoint
        ignores non-name fields.

        ``custom_fields``: map of field display names to values (encoded as ``_{id}`` for the API).
        ``inn``: routed into an INN/ИНН custom field when defined (not sent as a native API field).
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required CRM company create field(s): name",
                missing_fields=["name"],
            )

        # --- Step 1: POST create with name only ---
        body = build_crm_company_api_body(name=name)
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err

        # --- Step 2: PATCH remaining fields ---
        identity = extract_crm_company_identity(data)
        company_slug = identity.get("company_slug")
        extra_body = build_crm_company_api_body(
            email=email,
            phone=phone,
            website=website,
            address=address,
            description=description,
        )
        has_extra = bool(extra_body) or custom_fields is not None or inn is not None

        if company_slug and has_extra:
            extra_body, write_meta = await prepare_crm_company_write_body(
                client,
                resolved_ws,
                extra_body,
                custom_fields=custom_fields,
                inn=inn,
            )
            if extra_body:
                patch_endpoint = f"/api/v1/ws/{resolved_ws}/crm/companies/{company_slug}"
                patch_data, patch_err = await _do_request(
                    client, config, "PATCH", patch_endpoint, json=extra_body, ws_slug=resolved_ws
                )
                if patch_err is not None:
                    result = _normalize_success(method=method, endpoint=endpoint, data=data)
                    result["_meta"] = {
                        "company_slug": company_slug,
                        "company_id": identity.get("company_id"),
                        "partial_warning": (
                            "Company was created with name only; "
                            "the follow-up PATCH for optional fields failed. "
                            f"Call otask_crm_company_update(company_slug={company_slug!r}, ...) "
                            "to set the remaining fields."
                        ),
                    }
                    return result
                result = _normalize_success(method=method, endpoint=endpoint, data=patch_data)
                result.setdefault("_meta", {})["company_slug"] = company_slug
                result["_meta"]["company_id"] = identity.get("company_id")
                if write_meta:
                    result["_meta"].update(write_meta)
                return result

        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        if identity:
            result.setdefault("_meta", {})["company_slug"] = identity.get("company_slug")
            result["_meta"]["company_id"] = identity.get("company_id")
        return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_company_update(
        company_slug: str | int | None = None,
        company_id: int | str | None = None,
        ws_slug: str | None = None,
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        website: str | None = None,
        address: str | None = None,
        inn: str | None = None,
        description: str | None = None,
        custom_fields: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update a CRM company by slug or id.

        ``company_id`` (int) can be used as alternative to ``company_slug``.
        ``custom_fields`` / ``inn``: same semantics as ``otask_crm_company_create``.
        """

        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/{company}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_company, id_err = _resolve_company_identifier(
            company_slug,
            company_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, company=resolved_company)
        body = build_crm_company_api_body(
            name=name,
            email=email,
            phone=phone,
            website=website,
            address=address,
            description=description,
        )
        if not body and custom_fields is None and inn is None:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="CRM company update body must not be empty",
            )

        client = ctx.get_client(config)
        body, write_meta = await prepare_crm_company_write_body(
            client,
            resolved_ws,
            body,
            custom_fields=custom_fields,
            inn=inn,
        )
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="CRM company update body must not be empty",
            )
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        identity = extract_crm_company_identity(data)
        if identity.get("company_id") is not None:
            result["company_id"] = identity["company_id"]
            result["company_slug"] = identity.get("company_slug")
            if identity.get("slug") in (None, ""):
                result.setdefault("_meta", {})["slug_was_null"] = True
        if write_meta:
            result["_meta"] = {**result.get("_meta", {}), **write_meta}
        return result

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_deal_create(
        name: str | None = None,
        funnel_id: int | str | None = None,
        status_id: int | str | None = None,
        funnel: int | str | None = None,
        status: int | str | None = None,
        budget: float | int | str | None = None,
        contact_id: int | str | None = None,
        company_id: int | str | None = None,
        description: str | None = None,
        custom_fields: dict[str, Any] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a CRM deal. ``name`` is required.

        ``funnel_id`` and ``status_id`` are optional — when omitted (or when
        only ``funnel_id`` is given), the first workspace funnel and its first
        status are auto-selected. Aliases: ``funnel`` → ``funnel_id``,
        ``status`` → ``status_id``.

        ``custom_fields``: map of CRM custom field display names to values
        (e.g. ``{"Tier": "A"}``). These are resolved to the API's ``_{id}``
        keys using workspace custom field definitions. Pass raw ``_{id}`` keys
        directly if you know the field IDs.
        """

        # Resolve parameter aliases (#007).
        if _is_missing(funnel_id) and funnel is not None and not _is_missing(funnel):
            funnel_id = funnel
            auto_selected_funnel = True
        else:
            auto_selected_funnel = _is_missing(funnel_id)
        if _is_missing(status_id) and status is not None and not _is_missing(status):
            status_id = status

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required CRM deal create field(s): name",
                missing_fields=["name"],
            )

        # --- Validate budget is numeric ---
        budget_err = validate_amount(budget, "budget")
        if budget_err is not None:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error=budget_err,
                field="budget",
            )

        client = ctx.get_client(config)
        try:
            (
                resolved_funnel_id,
                resolved_status_id,
                resolve_error,
            ) = await resolve_deal_funnel_and_status(
                client,
                resolved_ws,
                funnel_id,
                status_id,
                is_missing=_is_missing,
            )
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        if resolve_error is not None:
            return _validation_error(method=method, endpoint=endpoint, error=resolve_error)

        body = build_crm_deal_api_body(
            name=name,
            funnel_id=resolved_funnel_id,
            status_id=resolved_status_id,
            budget=budget,
            contact_id=contact_id,
            company_id=company_id,
            description=description,
            custom_fields=custom_fields,
        )

        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            # Provide a helpful hint when status_id does not belong to funnel_id.
            if err.get("status_code") == 404 and "Этап не найден" in (err.get("error") or ""):
                err["error"] = (
                    err.get("error", "")
                    + " — verify that status_id belongs to the specified funnel_id."
                )
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        identity = extract_crm_deal_identity(data)
        if identity.get("deal_id") is not None:
            result["deal_id"] = identity["deal_id"]
            result["deal_slug"] = identity.get("deal_slug")
            if identity.get("slug") in (None, ""):
                result.setdefault("_meta", {})["slug_was_null"] = True
        if auto_selected_funnel:
            result.setdefault("_meta", {})["auto_selected_funnel"] = True
        if resolved_funnel_id != funnel_id or resolved_status_id != status_id:
            result.setdefault("_meta", {})["auto_selected_funnel"] = True
            result["auto_resolved"] = {
                "funnel_id": resolved_funnel_id,
                "status_id": resolved_status_id,
            }
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_deal_get(
        deal_slug: str | int | None = None,
        deal_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single CRM deal by slug or id.

        ``deal_id`` (int) can be used as alternative to ``deal_slug``.
        """

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_deal, id_err = _resolve_deal_identifier(
            deal_slug,
            deal_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, deal_slug=resolved_deal)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_deal_update(
        deal_slug: str | int | None = None,
        deal_id: int | str | None = None,
        ws_slug: str | None = None,
        name: str | None = None,
        funnel_id: int | str | None = None,
        status_id: int | str | None = None,
        budget: float | int | str | None = None,
        contact_id: int | str | None = None,
        company_id: int | str | None = None,
        description: str | None = None,
        custom_fields: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update a CRM deal by slug or id.

        ``deal_id`` (int) can be used as alternative to ``deal_slug``.
        ``custom_fields``: same semantics as ``otask_crm_deal_create``.
        """

        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_deal, id_err = _resolve_deal_identifier(
            deal_slug,
            deal_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, deal_slug=resolved_deal)
        body = build_crm_deal_api_body(
            name=name,
            funnel_id=funnel_id,
            status_id=status_id,
            budget=budget,
            contact_id=contact_id,
            company_id=company_id,
            description=description,
            custom_fields=custom_fields,
        )
        if not body:
            return _validation_error(
                method=method, endpoint=endpoint, error="CRM deal update body must not be empty"
            )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_deal_delete(
        deal_slug: str | int | None = None,
        deal_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a CRM deal permanently.

        Prefer ``deal_id`` (numeric) — the API expects a numeric identifier
        in the URL.  When ``deal_slug`` is a non-numeric string this tool
        tries to resolve it to a numeric ``deal_id`` automatically, but
        resolution is slower and may fail for deleted or renamed deals.

        WARNING: This is a destructive operation. There is no undo.
        """
        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint="/api/v1/ws/{ws_slug}/crm/deals/{deal_id}")

        client = ctx.get_client(config)

        # --- Shortcut: deal_id provided directly, slug not required ---
        # API often returns slug: null, so bypass slug resolution entirely.
        if deal_id is not None and not _is_missing(deal_id) and (_is_missing(deal_slug) or deal_slug is None):
            endpoint = f"/api/v1/ws/{resolved_ws}/crm/deals/{deal_id}"
            data, err = await _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        # --- Fallback: slug-based path (backward compat) ---
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"

        resolved_deal, id_err = _resolve_deal_identifier(
            deal_slug,
            deal_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        # Resolve slug to numeric ID when the API expects numeric path segments
        if not str(resolved_deal).strip().isdigit():
            listed_deals, list_err = await _do_request(
                client,
                config,
                "GET",
                f"/api/v1/ws/{resolved_ws}/crm/deals",
                params={"per_page": 100},
                ws_slug=resolved_ws,
            )
            if list_err is None and isinstance(listed_deals, dict):
                raw_items = listed_deals.get("data") or listed_deals.get("items") or []
                if isinstance(raw_items, list):
                    for item in raw_items:
                        if isinstance(item, dict) and item.get("slug") == resolved_deal:
                            numeric_id = item.get("id")
                            if numeric_id is not None:
                                resolved_deal = str(numeric_id)
                            break

        endpoint = endpoint_template.format(ws_slug=resolved_ws, deal_slug=resolved_deal)

        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM company custom fields
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_company_custom_fields_list(ws_slug: str | None = None) -> dict[str, Any]:
        """List CRM company custom field definitions."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/custom-fields"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_company_custom_field_create(
        name: str | None = None,
        type: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a CRM company custom field definition."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/custom-fields"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required field: name",
                missing_fields=["name"],
            )
        body = _compact_params({"name": name, "type": type})
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_company_custom_field_update(
        field_id: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
        type: str | None = None,
    ) -> dict[str, Any]:
        """Update a CRM company custom field definition."""

        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/custom-fields/{field_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, field_id=field_id)
        body = _compact_params({"name": name, "type": type})
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="CRM company custom field update body must not be empty",
            )
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_company_custom_field_delete(
        field_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a CRM company custom field definition permanently."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/custom-fields/{field_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, field_id=field_id)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM deletes / duplicates / lifecycle
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_company_delete(
        company_ids: list[int | str] | None = None,
        ids: list[int | str] | None = None,
        company_slugs: list[int | str] | None = None,
        ws_slug: str | None = None,
        verify_deletion: bool = True,
    ) -> dict[str, Any]:
        """Bulk-delete CRM companies (``lists`` body).

        Pass numeric ids via ``company_ids`` / ``ids``, or UUID/slug strings via
        ``company_slugs`` (numeric strings are treated as ids). When
        ``verify_deletion`` is True (default), re-lists each id and sets ``ok: false``
        with ``error_code=delete_not_verified`` if the API reported success but the
        company still exists (known oTask upstream bug).
        """

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = ctx.get_client(config)
        effective_ids, resolve_errors = await resolve_company_ids_for_bulk_delete(
            client,
            resolved_ws,
            company_ids=company_ids,
            ids=ids,
            company_slugs=company_slugs,
        )
        if not effective_ids:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="company_ids, ids, or company_slugs must not be empty"
                + (f"; {'; '.join(resolve_errors)}" if resolve_errors else ""),
            )
        if verify_deletion:
            still, temp_errors = await delete_and_verify_with_retry(
                client,
                config,
                resolved_ws,
                entity="companies",
                endpoint=endpoint,
                effective_ids=effective_ids,
            )
            result = _normalize_success(
                method=method, endpoint=endpoint, data={"deleted": len(effective_ids)}
            )
            apply_delete_verification_meta(
                result,
                entity_label="company",
                requested_ids=effective_ids,
                still_present_ids=still,
                resolve_errors=resolve_errors + [f"temp_error:{e}" for e in temp_errors]
                if temp_errors
                else (resolve_errors or None),
            )
        else:
            data, err = await _do_request(
                client, config, method, endpoint, json={"lists": effective_ids}, ws_slug=resolved_ws
            )
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
        return result

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_contact_delete(
        contact_ids: list[int | str] | None = None,
        ids: list[int | str] | None = None,
        contact_slugs: list[int | str] | None = None,
        ws_slug: str | None = None,
        verify_deletion: bool = True,
    ) -> dict[str, Any]:
        """Bulk-delete CRM contacts (``lists`` body).

        Accepts ``contact_ids`` / ``ids`` / ``contact_slugs``. Verifies deletion by
        default; see ``otask_crm_company_delete`` for ``delete_not_verified`` behavior.
        """

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = ctx.get_client(config)
        effective_ids, resolve_errors = await resolve_contact_ids_for_bulk_delete(
            client,
            resolved_ws,
            contact_ids=contact_ids,
            ids=ids,
            contact_slugs=contact_slugs,
        )
        if not effective_ids:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="contact_ids, ids, or contact_slugs must not be empty"
                + (f"; {'; '.join(resolve_errors)}" if resolve_errors else ""),
            )
        if verify_deletion:
            still, temp_errors = await delete_and_verify_with_retry(
                client,
                config,
                resolved_ws,
                entity="contacts",
                endpoint=endpoint,
                effective_ids=effective_ids,
            )
            result = _normalize_success(
                method=method, endpoint=endpoint, data={"deleted": len(effective_ids)}
            )
            apply_delete_verification_meta(
                result,
                entity_label="contact",
                requested_ids=effective_ids,
                still_present_ids=still,
                resolve_errors=resolve_errors + [f"temp_error:{e}" for e in temp_errors]
                if temp_errors
                else (resolve_errors or None),
            )
        else:
            data, err = await _do_request(
                client, config, method, endpoint, json={"lists": effective_ids}, ws_slug=resolved_ws
            )
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
        return result

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_company_duplicate(
        company_ids: list[int | str] | None = None,
        ids: list[int | str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate one or more CRM companies."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/duplicate"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        effective_ids = company_ids or ids
        if not effective_ids:
            return _validation_error(
                method=method, endpoint=endpoint, error="company_ids must not be empty"
            )
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json={"lists": effective_ids}, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_contact_duplicate(
        contact_ids: list[int | str] | None = None,
        ids: list[int | str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate one or more CRM contacts."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts/duplicate"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        effective_ids = contact_ids or ids
        if not effective_ids:
            return _validation_error(
                method=method, endpoint=endpoint, error="contact_ids must not be empty"
            )
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json={"lists": effective_ids}, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_deal_duplicate(
        deal_slug: str | int | None = None,
        deal_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate a CRM deal."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal}/duplicate"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        resolved_deal, id_err = _resolve_deal_identifier(
            deal_slug,
            deal_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err
        endpoint = endpoint_template.format(ws_slug=resolved_ws, deal=resolved_deal)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_deal_complete(
        deal_slug: str | int | None = None,
        deal_id: int | str | None = None,
        ws_slug: str | None = None,
        completed: bool | int | None = None,
    ) -> dict[str, Any]:
        """Mark a CRM deal complete or reopen it (``PATCH .../complete``)."""

        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal}/complete"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        resolved_deal, id_err = _resolve_deal_identifier(
            deal_slug,
            deal_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err
        endpoint = endpoint_template.format(ws_slug=resolved_ws, deal=resolved_deal)
        body = _compact_params({"completed": completed})
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body or None, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_deals_bulk_delete(
        deal_ids: list[int | str] | None = None,
        ids: list[int | str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Bulk-delete CRM deals via ``DELETE /crm/deals``."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        effective_ids = deal_ids or ids
        if not effective_ids:
            return _validation_error(
                method=method, endpoint=endpoint, error="deal_ids must not be empty"
            )
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json={"lists": effective_ids}, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM Tasks — list / CRUD
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_tasks_list(
        ws_slug: str | None = None,
        funnel_id: int | str | None = None,
        status_id: int | str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List CRM tasks with optional funnel/status filter. {LIST_PAGINATION_DOC}"""

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params(
            {"funnel_id": funnel_id, "status_id": status_id, "page": page, "per_page": per_page}
        )
        result = await _post_json(endpoint, body=body)
        if result.get("ok") is True:
            result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_tasks_list_view(
        ws_slug: str | None = None,
        funnel_id: int | str | None = None,
        query: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List CRM tasks as a flat view with optional search query. {LIST_PAGINATION_DOC}"""

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/tasks/list"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params(
            {"funnel_id": funnel_id, "query": query, "page": page, "per_page": per_page}
        )
        result = await _post_json(endpoint, body=body)
        if result.get("ok") is True:
            result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_tasks_bulk_delete(
        task_ids: list[int | str] | None = None,
        ids: list[int | str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Bulk-delete CRM tasks via ``DELETE /crm/tasks``."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        effective_ids = task_ids or ids
        if not effective_ids:
            return _validation_error(
                method=method, endpoint=endpoint, error="task_ids must not be empty"
            )
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json={"lists": effective_ids}, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_task_get(
        task: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single CRM task by slug or id."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/tasks/{task}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task=task)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_task_update(
        task: str | int,
        ws_slug: str | None = None,
        name: str | None = None,
        description: str | None = None,
        status_id: int | str | None = None,
        assignee_id: int | str | None = None,
        due_date: str | None = None,
    ) -> dict[str, Any]:
        """Update a CRM task's fields (name, description, status, assignee, due_date)."""

        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/tasks/{task}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task=task)

        body = _compact_params(
            {
                "name": name,
                "description": description,
                "status_id": status_id,
                "assignee_id": assignee_id,
                "due_date": due_date,
            }
        )
        if not body:
            return _validation_error(
                method=method, endpoint=endpoint, error="CRM task update body must not be empty"
            )
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_task_duplicate(
        task: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate a CRM task."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/tasks/{task}/duplicate"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task=task)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_task_delete(
        task: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a CRM task permanently."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/tasks/{task}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task=task)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM tasks board
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_tasks_columns(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List CRM board tasks grouped by columns. {LIST_PAGINATION_DOC}"""

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params({"page": page, "per_page": per_page})
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        result["params"] = body
        return result

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj) and (name.startswith("otask_crm_"))
    }
    return exported
