"""Consolidated CRM tools — replaces 18 individual CRM tools with 4 action-based tools."""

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
from ._validation import validate_amount


def register_consolidated_crm_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register consolidated CRM tools on the provided FastMCP instance."""

    # ==================================================================
    # Tool 1: otask_crm_company  (replaces crm_companies_list, crm_company_create)
    # ==================================================================

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_company(
        action: str,
        company_slug: str | int | None = None,
        company_id: int | str | None = None,
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        website: str | None = None,
        address: str | None = None,
        inn: str | None = None,
        description: str | None = None,
        custom_fields: dict[str, Any] | None = None,
        company_ids: list[int | str] | None = None,
        ids: list[int | str] | None = None,
        company_slugs: list[int | str] | None = None,
        query: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        include_raw: bool = False,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        f"""Manage CRM companies. Actions: ``list``, ``create``, ``update``, ``get``, ``delete``.

        ``list``: Search/list companies with pagination ({LIST_PAGINATION_DOC}).
        ``create``: Create a new company (``name`` is required).
        ``update``: Update a company by ``company_slug`` or ``company_id``.
        ``get``: Fetch one company (decoded ``custom_fields``, ``website`` alias).
        ``delete``: Bulk-delete companies (``company_ids``, ``ids``, or ``company_slugs``).
        """

        action = action.strip().lower()
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)

        # --- list ---
        if action == "list":
            page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
            method = "POST"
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
                _compact_crm_company(c)
                for c in _extract_items(
                    data, candidate_keys=("companies", "items", "records", "data")
                )
            ]
            result = _compact_collection_response(
                method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw
            )
            result["params"] = body
            return result

        # --- create ---
        if action == "create":
            method = "POST"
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

            client = ctx.get_client(config)

            # --- Step 1: POST create with name only ---
            body = build_crm_company_api_body(name=name)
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
                if identity.get("slug") in (None, ""):
                    result.setdefault("_meta", {})["slug_was_null"] = True
            return result

        if action == "get":
            method = "GET"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/{company}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if not _is_missing(company_slug):
                resolved_company = str(company_slug)
            elif company_id is not None and not _is_missing(company_id):
                resolved_company = str(company_id)
            else:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="company_slug or company_id must be provided",
                    field="company_slug",
                )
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

        if action == "delete":
            method = "DELETE"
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
                    error="company_ids, ids, or company_slugs must not be empty",
                )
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
            resolve_with_temp = (
                resolve_errors + [f"temp_error:{e}" for e in temp_errors]
                if temp_errors
                else resolve_errors
            )
            return apply_delete_verification_meta(
                result,
                entity_label="company",
                requested_ids=effective_ids,
                still_present_ids=still,
                resolve_errors=resolve_with_temp or None,
            )

        if action == "update":
            method = "PATCH"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/{company}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            if not _is_missing(company_slug):
                resolved_company = str(company_slug)
            elif company_id is not None and not _is_missing(company_id):
                resolved_company = str(company_id)
            else:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="company_slug or company_id must be provided",
                    field="company_slug",
                )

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
            try:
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
                data = await client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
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

        return _validation_error(
            method="POST",
            endpoint="/api/v1/ws/{ws_slug}/crm/companies",
            error=f"Unknown action '{action}'. Supported: list, create, update, get, delete",
        )

    # ==================================================================
    # Tool 2: otask_crm_contact  (replaces crm_contacts_list, crm_contact_create, crm_contact_update)
    # ==================================================================

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_contact(
        action: str,
        contact_slug: str | None = None,
        contact_id: int | str | None = None,
        contact_ids: list[int | str] | None = None,
        ids: list[int | str] | None = None,
        contact_slugs: list[int | str] | None = None,
        name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        company_id: int | str | None = None,
        position: str | None = None,
        query: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        include_raw: bool = False,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        f"""Manage CRM contacts. Actions: ``list``, ``create``, ``update``, ``get``, ``delete``.

        ``list``: Search/list contacts with pagination ({LIST_PAGINATION_DOC}).
        ``create``: Create a contact (``name`` is required).
        ``update``: Update a contact by ``contact_slug``.
        ``get``: Fetch one contact by ``contact_slug`` or ``contact_id``.
        ``delete``: Bulk-delete contacts (``contact_ids``, ``ids``, or ``contact_slugs``).
        """

        action = action.strip().lower()
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)

        # --- list ---
        if action == "list":
            page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
            method = "POST"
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
                _compact_crm_contact(c)
                for c in _extract_items(
                    data, candidate_keys=("contacts", "items", "records", "data")
                )
            ]
            result = _compact_collection_response(
                method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw
            )
            result["params"] = body
            return result

        # --- create ---
        if action == "create":
            method = "POST"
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

        # --- update ---
        if action == "update":
            method = "PATCH"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts/{contact_slug}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if _is_missing(contact_slug):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="contact_slug is required for update action",
                    missing_fields=["contact_slug"],
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, contact_slug=contact_slug)

            body = build_crm_contact_api_body(
                name=name,
                email=email,
                phone=phone,
                company_id=company_id,
                position=position,
            )
            if not body:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="CRM contact update body must not be empty",
                )

            client = ctx.get_client(config)
            data, err = await _do_request(
                client, config, method, endpoint, json=body, ws_slug=resolved_ws
            )

            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        if action == "get":
            method = "GET"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts/{contact}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if not _is_missing(contact_slug):
                resolved_contact = str(contact_slug)
            elif contact_id is not None and not _is_missing(contact_id):
                resolved_contact = str(contact_id)
            else:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="contact_slug or contact_id must be provided",
                    field="contact_slug",
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, contact=resolved_contact)
            client = ctx.get_client(config)
            data, err = await _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        if action == "delete":
            method = "DELETE"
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
                    error="contact_ids, ids, or contact_slugs must not be empty",
                )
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
            resolve_with_temp = (
                resolve_errors + [f"temp_error:{e}" for e in temp_errors]
                if temp_errors
                else resolve_errors
            )
            return apply_delete_verification_meta(
                result,
                entity_label="contact",
                requested_ids=effective_ids,
                still_present_ids=still,
                resolve_errors=resolve_with_temp or None,
            )

        return _validation_error(
            method="POST",
            endpoint="/api/v1/ws/{ws_slug}/crm/contacts",
            error=f"Unknown action '{action}'. Supported: list, create, update, get, delete",
        )

    # ==================================================================
    # Tool 3: otask_crm_deal  (replaces 5 deal tools)
    # ==================================================================

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_deal(
        action: str,
        deal_slug: str | None = None,
        deal_id: int | str | None = None,
        name: str | None = None,
        description: str | None = None,
        budget: float | int | str | None = None,
        funnel_id: int | str | None = None,
        status_id: int | str | None = None,
        company_id: int | str | None = None,
        contact_id: int | str | None = None,
        funnel: int | str | None = None,
        query: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        include_raw: bool = False,
        auto_paginate: bool = False,
        custom_fields: dict[str, Any] | None = None,
        completed: bool | int | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        f"""Manage CRM deals. Actions: ``list``, ``list_compact``, ``get``, ``create``, ``update``, ``delete``, ``duplicate``, ``complete``.

        ``list``: Raw deal list for a funnel (``funnel`` id required; {LIST_PAGINATION_DOC}).
        ``list_compact``: Compact deal list with projection (``funnel`` id required).
        ``get``: Fetch a single deal by ``deal_slug``.
        ``create``: Create a deal (``name`` is required; ``funnel_id``/``status_id`` auto-resolve when omitted).
        ``update``: Update a deal by ``deal_slug``.
        ``delete``: Delete a deal by ``deal_slug`` (permanent).
        ``duplicate``: Duplicate a CRM deal by ``deal_slug`` or ``deal_id``.
        ``complete``: Mark a deal complete or reopen it (``completed`` boolean toggle).
        """

        action = action.strip().lower()
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)

        # --- list (raw) ---
        if action == "list":
            page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
            method = "POST"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if funnel is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="funnel (funnel id) is required for list action",
                    missing_fields=["funnel"],
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
            body = _compact_params(
                {"page": page, "per_page": per_page, "query": query, "status_id": status_id}
            )

            result = await _post_json(endpoint, body=body)
            if result.get("ok") is True:
                result["params"] = body
            return result

        # --- list_compact ---
        if action == "list_compact":
            page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
            method = "POST"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if funnel is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="funnel (funnel id) is required for list_compact action",
                    missing_fields=["funnel"],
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
                for deal in _extract_items(
                    data, candidate_keys=("deals", "items", "records", "data")
                )
            ]
            result = _compact_collection_response(
                method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw
            )
            result["params"] = body
            return result

        # --- get ---
        if action == "get":
            method = "GET"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if _is_missing(deal_slug):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="deal_slug is required for get action",
                    missing_fields=["deal_slug"],
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, deal_slug=deal_slug)

            client = ctx.get_client(config)
            data, err = await _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        # --- create ---
        if action == "create":
            method = "POST"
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

            try:
                data = await client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                err = _normalize_error(exc, method=method, endpoint=endpoint)
                if exc.status_code == 404 and "Этап не найден" in (exc.message or ""):
                    err["error"] = (
                        exc.message + " — verify that status_id belongs to the specified funnel_id."
                    )
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            if resolved_funnel_id != funnel_id or resolved_status_id != status_id:
                result["auto_resolved"] = {
                    "funnel_id": resolved_funnel_id,
                    "status_id": resolved_status_id,
                }
            return result

        # --- update ---
        if action == "update":
            method = "PATCH"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if _is_missing(deal_slug):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="deal_slug is required for update action",
                    missing_fields=["deal_slug"],
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, deal_slug=deal_slug)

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

        if action == "delete":
            method = "DELETE"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if _is_missing(deal_slug):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="deal_slug is required for delete action",
                    missing_fields=["deal_slug"],
                )
            client = ctx.get_client(config)

            # Resolve slug to numeric ID when the API expects numeric path segments
            resolved_slug = str(deal_slug).strip()
            if not resolved_slug.isdigit():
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
                            if isinstance(item, dict) and item.get("slug") == resolved_slug:
                                numeric_id = item.get("id")
                                if numeric_id is not None:
                                    resolved_slug = str(numeric_id)
                                break

            endpoint = endpoint_template.format(ws_slug=resolved_ws, deal_slug=resolved_slug)
            data, err = await _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        # --- duplicate ---
        if action == "duplicate":
            method = "POST"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal}/duplicate"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if not _is_missing(deal_slug):
                resolved_deal = str(deal_slug)
            elif deal_id is not None and not _is_missing(deal_id):
                resolved_deal = str(deal_id)
            else:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="deal_slug or deal_id must be provided for duplicate action",
                    field="deal_slug",
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, deal=resolved_deal)
            client = ctx.get_client(config)
            data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        # --- complete ---
        if action == "complete":
            method = "PATCH"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal}/complete"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if not _is_missing(deal_slug):
                resolved_deal = str(deal_slug)
            elif deal_id is not None and not _is_missing(deal_id):
                resolved_deal = str(deal_id)
            else:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="deal_slug or deal_id must be provided for complete action",
                    field="deal_slug",
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, deal=resolved_deal)
            body = _compact_params({"completed": completed})
            client = ctx.get_client(config)
            data, err = await _do_request(
                client, config, method, endpoint, json=body or None, ws_slug=resolved_ws
            )
            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        return _validation_error(
            method="POST",
            endpoint="/api/v1/ws/{ws_slug}/crm/deals",
            error=f"Unknown action '{action}'. Supported: list, list_compact, get, create, update, delete, duplicate, complete",
        )

    # ==================================================================
    # Tool 4: otask_crm_funnel  (replaces 8 funnel/status tools)
    # ==================================================================

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_funnel(
        action: str,
        funnel: int | str | None = None,
        name: str | None = None,
        color: str | None = None,
        status: int | str | None = None,
        funnel_id: int | str | None = None,
        include_archive: bool | int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Manage CRM funnels and their statuses. Actions: ``list``, ``create``, ``update``, ``delete``,
        ``status_list``, ``status_create``, ``status_update``, ``status_delete``.

        ``list``: List all funnels.
        ``create``: Create a funnel (``name`` required).
        ``update``: Update a funnel name (``funnel`` id required).
        ``delete``: Delete a funnel (``funnel`` id required).
        ``status_list``: List statuses in a funnel (``funnel`` id required).
        ``status_create``: Create a status (``funnel`` id + ``name`` required).
        ``status_update``: Update a status (``funnel`` id + ``status`` id required).
        ``status_delete``: Delete a status (``funnel`` id + ``status`` id required).
        """

        action = action.strip().lower()
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)

        # --- list funnels ---
        if action == "list":
            method = "GET"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)
            client = ctx.get_client(config)
            data, err = await _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        # --- create funnel ---
        if action == "create":
            method = "POST"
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
            client = ctx.get_client(config)
            data, err = await _do_request(
                client, config, method, endpoint, json=body, ws_slug=resolved_ws
            )

            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        # --- update funnel ---
        if action == "update":
            method = "PATCH"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if funnel is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="funnel id is required for update action",
                    missing_fields=["funnel"],
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)

            body = _compact_params({"name": name})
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

        # --- delete funnel ---
        if action == "delete":
            method = "DELETE"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if funnel is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="funnel id is required for delete action",
                    missing_fields=["funnel"],
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)

            client = ctx.get_client(config)
            data, err = await _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        # --- status_list ---
        if action == "status_list":
            method = "POST"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/statuses"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)
            body = _compact_params(
                {
                    "funnel_id": funnel_id if funnel_id is not None else funnel,
                    "funnel": funnel,
                    "include_archive": include_archive,
                }
            )

            result = await _post_json(endpoint, body=body)
            if result.get("ok") is True:
                result["params"] = body
            return result

        # --- status_create ---
        if action == "status_create":
            method = "POST"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            effective_funnel = funnel if funnel is not None else funnel_id
            if effective_funnel is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="funnel id is required for status_create action",
                    missing_fields=["funnel"],
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=effective_funnel)

            if _is_missing(name):
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="Missing required field: name",
                    missing_fields=["name"],
                )

            body = _compact_params({"name": name, "color": color})
            client = ctx.get_client(config)
            data, err = await _do_request(
                client, config, method, endpoint, json=body, ws_slug=resolved_ws
            )

            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        # --- status_update ---
        if action == "status_update":
            method = "PATCH"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if funnel is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="funnel id is required for status_update action",
                    missing_fields=["funnel"],
                )
            if status is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="status id is required for status_update action",
                    missing_fields=["status"],
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel, status=status)

            body = _compact_params({"name": name, "color": color})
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

        # --- status_delete ---
        if action == "status_delete":
            method = "DELETE"
            endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if funnel is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="funnel id is required for status_delete action",
                    missing_fields=["funnel"],
                )
            if status is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="status id is required for status_delete action",
                    missing_fields=["status"],
                )
            endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel, status=status)

            client = ctx.get_client(config)
            data, err = await _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        return _validation_error(
            method="GET",
            endpoint="/api/v1/ws/{ws_slug}/crm/funnels",
            error=f"Unknown action '{action}'. Supported: list, create, update, delete, status_list, status_create, status_update, status_delete",
        )

    return {}
