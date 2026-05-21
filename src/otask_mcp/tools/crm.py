"""CRM-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from otask_mcp.tools._crm_helpers import (
    build_crm_company_api_body,
    build_crm_contact_api_body,
    build_crm_deal_api_body,
    build_deal_list_lookups,
    compact_crm_deal,
    resolve_deal_funnel_and_status,
)
from otask_mcp.tools._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit


def register_crm_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register CRM-domain tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)


    OtaskAPIError = helpers["OtaskAPIError"]

    def _compact_params(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_params"](*args, **kwargs)

    def _compact_collection_response(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_collection_response"](*args, **kwargs)

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _do_request(*args: Any, **kwargs: Any) -> Any:
        return helpers["_do_request"](*args, **kwargs)

    def _extract_items(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_items"](*args, **kwargs)

    def _extract_ws_slug_from_endpoint(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_ws_slug_from_endpoint"](*args, **kwargs)

    def _first_present(*args: Any, **kwargs: Any) -> Any:
        return helpers["_first_present"](*args, **kwargs)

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

    def _paginate_all(*args: Any, **kwargs: Any) -> Any:
        return helpers["_paginate_all"](*args, **kwargs)

    def _pick_name(*args: Any, **kwargs: Any) -> Any:
        return helpers["_pick_name"](*args, **kwargs)

    def _compact_people(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_people"](*args, **kwargs)

    def _post_json(*args: Any, **kwargs: Any) -> Any:
        return helpers["_post_json"](*args, **kwargs)

    def _resolve_ws_slug(*args: Any, **kwargs: Any) -> Any:
        return helpers["_resolve_ws_slug"](*args, **kwargs)

    def _validation_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_validation_error"](*args, **kwargs)

    # ------------------------------------------------------------------
    # CRM helper functions (closures over shared helpers)
    # ------------------------------------------------------------------

    def _compact_crm_contact(contact: dict[str, Any]) -> dict[str, Any]:
        """Project a raw CRM contact into fields agents usually need."""


        return {
            "id": contact.get("id"),
            "slug": contact.get("slug"),
            "name": contact.get("name") or contact.get("title") or contact.get("full_name") or contact.get("full_name_short"),
            "email": contact.get("email"),
            "phone": contact.get("phone") or contact.get("phone_number"),
            "company": _pick_name(contact.get("company")),
            "responsible": _pick_name(contact.get("responsible") or contact.get("manager")),
            "created_at": contact.get("created_at"),
            "updated_at": contact.get("updated_at"),
            "url": contact.get("url") or contact.get("link"),
        }

    def _compact_crm_company(company: dict[str, Any]) -> dict[str, Any]:
        """Project a raw CRM company into fields agents usually need."""

        return {
            "id": company.get("id"),
            "slug": company.get("slug"),
            "name": company.get("name") or company.get("title"),
            "email": company.get("email"),
            "phone": company.get("phone") or company.get("phone_number"),
            "responsible": _pick_name(company.get("responsible") or company.get("manager")),
            "created_at": company.get("created_at"),
            "updated_at": company.get("updated_at"),
            "url": company.get("url") or company.get("website") or company.get("link"),
        }

    def _compact_crm_deal(
        deal: dict[str, Any],
        *,
        funnel_name: str | None = None,
        lookups: dict[str, dict[Any, dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        """Project a raw CRM deal into fields agents usually need."""

        return compact_crm_deal(
            deal,
            pick_name=_pick_name,
            first_present=_first_present,
            compact_people=_compact_people,
            funnel_name=funnel_name,
            lookups=lookups,
        )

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
    def otask_crm_funnels_list(ws_slug: str | None = None) -> dict[str, Any]:
        """List CRM funnels in a workspace."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_crm_funnel_statuses_list(
        ws_slug: str | None = None,
        funnel_id: int | str | None = None,
        funnel: int | str | None = None,
        include_archive: bool | int | str | None = None,
    ) -> dict[str, Any]:
        """List CRM funnel statuses using oTask's flexible POST filter body."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/statuses"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params({"funnel_id": funnel_id, "funnel": funnel, "include_archive": include_archive})

        result = _post_json(endpoint, body=body)
        if result.get("ok") is True:
            result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_crm_deals_list(
        funnel: int | str,
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        query: str | None = None,
        status_id: int | str | None = None,
    ) -> dict[str, Any]:
        """List raw CRM deals for a funnel with optional server-side filters.

        {pagination_doc}
        """.format(pagination_doc=LIST_PAGINATION_DOC)

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
        body = _compact_params({"page": page, "per_page": per_page, "query": query, "status_id": status_id})

        result = _post_json(endpoint, body=body)
        if result.get("ok") is True:
            result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_crm_deals_compact_list(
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
        """List CRM deals for a funnel and return lightweight deal records.

        {pagination_doc}
        """.format(pagination_doc=LIST_PAGINATION_DOC)

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
        body = _compact_params({"page": page, "per_page": per_page, "query": query, "status_id": status_id})

        client = _get_client(config)

        # --- auto_paginate path ---
        if auto_paginate:
            pag_body = {k: v for k, v in body.items() if k not in ("page", "per_page")}
            effective_page_size = per_page if isinstance(per_page, int) and per_page > 0 else 50

            pag_result, pag_err = _paginate_all(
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
                "pagination": {
                    "pages_fetched": pag_result.get("pages_fetched", 0) if pag_result else 0,
                    "total": pag_result.get("total") if pag_result else None,
                    "truncated": pag_result.get("truncated", False) if pag_result else False,
                },
            }
            result = _normalize_success(method=method, endpoint=endpoint, data=compact_data)
            result["params"] = _compact_params({**body, "auto_paginate": True})
            return result

        # Standard single-page path
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        lookups = build_deal_list_lookups(data)
        items = [
            _compact_crm_deal(
                deal,
                funnel_name=str(funnel) if funnel is not None else None,
                lookups=lookups,
            )
            for deal in _extract_items(data, candidate_keys=("deals", "items", "records", "data"))
        ]
        result = _compact_collection_response(method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw)
        result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_crm_contacts_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        query: str | None = None,
        include_raw: bool = False,
    ) -> dict[str, Any]:
        """List CRM contacts with pagination/search and return compact records.

        {pagination_doc}
        """.format(pagination_doc=LIST_PAGINATION_DOC)

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params({"page": page, "per_page": per_page, "query": query})

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        items = [_compact_crm_contact(contact) for contact in _extract_items(data, candidate_keys=("contacts", "items", "records", "data"))]
        result = _compact_collection_response(method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw)
        result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_crm_companies_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        query: str | None = None,
        include_raw: bool = False,
    ) -> dict[str, Any]:
        """List CRM companies with pagination/search and return compact records.

        {pagination_doc}
        """.format(pagination_doc=LIST_PAGINATION_DOC)

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params({"page": page, "per_page": per_page, "query": query})

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        items = [_compact_crm_company(company) for company in _extract_items(data, candidate_keys=("companies", "items", "records", "data"))]
        result = _compact_collection_response(method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw)
        result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_crm_company_get(
        company_slug: str | int | None = None,
        company_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single CRM company by slug or id.

        ``company_id`` (int) can be used as alternative to ``company_slug``.
        """

        method = "GET"
        config = _config_factory()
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
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_crm_contact_get(
        contact_slug: str | int | None = None,
        contact_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single CRM contact by slug or id.

        ``contact_id`` (int) can be used as alternative to ``contact_slug``.
        """

        method = "GET"
        config = _config_factory()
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
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM Write tools
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann())
    def otask_crm_contact_create(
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
        config = _config_factory()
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

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_crm_contact_update(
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
        config = _config_factory()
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
            return _validation_error(method=method, endpoint=endpoint, error="CRM contact update body must not be empty")

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    def otask_crm_company_create(
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        website: str | None = None,
        address: str | None = None,
        inn: str | None = None,
        description: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a CRM company. Only ``name`` is required."""

        method = "POST"
        config = _config_factory()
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

        body = build_crm_company_api_body(
            name=name,
            email=email,
            phone=phone,
            website=website,
            address=address,
            inn=inn,
            description=description,
        )

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_crm_company_update(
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
    ) -> dict[str, Any]:
        """Update a CRM company by slug or id.

        ``company_id`` (int) can be used as alternative to ``company_slug``.
        """

        method = "PATCH"
        config = _config_factory()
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
            inn=inn,
            description=description,
        )
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="CRM company update body must not be empty",
            )

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    def otask_crm_deal_create(
        name: str | None = None,
        funnel_id: int | str | None = None,
        status_id: int | str | None = None,
        budget: float | int | str | None = None,
        contact_id: int | str | None = None,
        company_id: int | str | None = None,
        description: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a CRM deal. ``name`` is required.

        ``funnel_id`` and ``status_id`` are optional — when omitted (or when
        only ``funnel_id`` is given), the first workspace funnel and its first
        status are auto-selected.
        """

        method = "POST"
        config = _config_factory()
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

        client = _get_client(config)
        try:
            resolved_funnel_id, resolved_status_id, resolve_error = resolve_deal_funnel_and_status(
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
        )

        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            err = _normalize_error(exc, method=method, endpoint=endpoint)
            # Provide a helpful hint when status_id does not belong to funnel_id.
            if exc.status_code == 404 and "Этап не найден" in (exc.message or ""):
                err["error"] = (
                    exc.message
                    + " — verify that status_id belongs to the specified funnel_id."
                )
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        if resolved_funnel_id != funnel_id or resolved_status_id != status_id:
            result["auto_resolved"] = {
                "funnel_id": resolved_funnel_id,
                "status_id": resolved_status_id,
            }
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_crm_deal_get(
        deal_slug: str | int | None = None,
        deal_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single CRM deal by slug or id.

        ``deal_id`` (int) can be used as alternative to ``deal_slug``.
        """

        method = "GET"
        config = _config_factory()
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
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_crm_deal_update(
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
    ) -> dict[str, Any]:
        """Update a CRM deal by slug or id.

        ``deal_id`` (int) can be used as alternative to ``deal_slug``.
        """

        method = "PATCH"
        config = _config_factory()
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
        )
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="CRM deal update body must not be empty")

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    def otask_crm_deal_delete(
        deal_slug: str | int | None = None,
        deal_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a CRM deal permanently.

        ``deal_id`` (int) can be used as alternative to ``deal_slug``.

        WARNING: This is a destructive operation. There is no undo.
        """
        method = "DELETE"
        config = _config_factory()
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

        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM Funnels CRUD
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann())
    def otask_crm_funnel_create(
        name: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a new CRM funnel in a workspace."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels"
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

        body = {"name": name}
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_crm_funnel_update(
        funnel: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Update a CRM funnel's name."""

        method = "PATCH"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)

        body = _compact_params({"name": name})
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="CRM funnel update body must not be empty",
            )

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    def otask_crm_funnel_delete(
        funnel: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a CRM funnel permanently."""

        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)

        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM Funnel Statuses CRUD
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann())
    def otask_crm_funnel_status_create(
        funnel: int | str,
        name: str | None = None,
        ws_slug: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Create a new status in a CRM funnel."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required field: name",
                missing_fields=["name"],
            )

        body = _compact_params({"name": name, "color": color})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_crm_funnel_status_update(
        funnel: int | str,
        status: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Update a CRM funnel status's name and/or color."""

        method = "PATCH"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, funnel=funnel, status=status
        )

        body = _compact_params({"name": name, "color": color})
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="CRM funnel status update body must not be empty",
            )

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    def otask_crm_funnel_status_delete(
        funnel: int | str,
        status: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a CRM funnel status permanently."""

        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, funnel=funnel, status=status
        )

        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj)
        and (
            name.startswith("otask_crm_")
        )
    }
    return exported
