"""Autonomous extraction - finance domain tools."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from mcp.server.fastmcp import FastMCP

from ..client import OtaskAPIError
from ..context import ToolContext
from ..server_core import (
    _compact_params,
    _do_request,
    _extract_ws_slug_from_endpoint,
    _is_missing,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._annotations import _ann
from ._envelopes import (
    _fetch_payment_object,
    build_category_create_body,
    build_payment_create_body,
    build_payments_query_params,
    category_name_for_payment,
    extract_category_list,
    extract_entity_slug,
    extract_payment_items,
    filter_payments_by_member,
    first_present,
    flatten_category_tree,
    looks_like_uuid,
    lookup_payment_slug_by_id,
    merge_payment_update_body,
    normalize_export_format,
    payment_type_id,
    resolve_type_id,
)
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit
from ._pagination import paginate_all as _paginate_all
from ._validation import validate_amount, validate_iso_date


def register_finance_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register finance-domain tools on the provided FastMCP instance."""


    async def _resolve_payment_identifier(
        payment_slug: str | int | None,
        payment_id: int | str | None,
        *,
        method: str,
        endpoint: str,
        client: Any | None = None,
        ws_slug: str | None = None,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Accept ``payment_slug`` or ``payment_id`` and return a URL path segment."""

        if not _is_missing(payment_slug):
            return str(payment_slug), None
        if payment_id is not None and not _is_missing(payment_id):
            payment_id_text = str(payment_id)
            if looks_like_uuid(payment_id_text):
                return payment_id_text, None
            if client is not None and ws_slug:
                resolved_slug = await lookup_payment_slug_by_id(client, ws_slug, payment_id)
                if resolved_slug:
                    return resolved_slug, None
            return payment_id_text, None
        return None, _validation_error(
            method=method,
            endpoint=endpoint,
            error="payment_slug or payment_id must be provided",
            field="payment_slug",
        )

    def _build_category_map(cat_data: Any) -> dict[int | str, dict[str, Any]]:
        return flatten_category_tree(extract_category_list(cat_data))

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_payments_list(
        ws_slug: str | None = None,
        project_id: int | str | None = None,
        member_id: int | str | None = None,
        category_id: int | str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        include_category_name: bool = False,
        max_items: int | None = None,
        auto_paginate: bool = False,
    ) -> dict[str, Any]:
        f"""List payments with optional filters (date range, project, member, category).

        {LIST_PAGINATION_DOC}

        When ``include_category_name`` is True the tool makes an extra call to
        the categories endpoint and enriches every payment with a
        ``category_name`` field.  ``max_items`` caps the number of returned
        items after pagination.
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = build_payments_query_params(
            project_id=project_id,
            member_id=member_id,
            category_id=category_id,
            date_from=date_from,
            date_to=date_to,
            page=page,
            per_page=per_page,
            compact_params=_compact_params,
        )
        client = ctx.get_client(config)

        # --- auto_paginate path: delegate to paginate_all helper ---
        if auto_paginate:
            pag_params = build_payments_query_params(
                project_id=project_id,
                member_id=member_id,
                category_id=category_id,
                date_from=date_from,
                date_to=date_to,
                compact_params=_compact_params,
            )
            effective_page_size = per_page if isinstance(per_page, int) and per_page > 0 else 50

            pag_result, pag_err = await _paginate_all(
                _do_request,
                client,
                config,
                method,
                endpoint,
                params=pag_params,
                page_size=effective_page_size,
                max_pages=20,
                data_key="data",
                ws_slug=_extract_ws_slug_from_endpoint(endpoint),
            )
            if pag_err is not None:
                return pag_err

            pag_payments = pag_result.get("items", []) if pag_result else []
            pag_payments = filter_payments_by_member(pag_payments, member_id)

            # Bug #82: API silently ignores category_id — apply client-side filter
            api_total_pag = len(pag_payments)
            if category_id is not None:
                target_cat = str(category_id)
                pag_payments = [
                    p for p in pag_payments
                    if isinstance(p, dict) and str(p.get("category_id") or "") == target_cat
                ]

            pages_fetched = pag_result.get("pages_fetched", 0) if pag_result else 0
            truncated = pag_result.get("truncated", False) if pag_result else False

            # Apply max_items
            max_items_applied_pag: int | None = None
            if max_items is not None and len(pag_payments) > max_items:
                pag_payments = pag_payments[:max_items]
                max_items_applied_pag = max_items

            result = _normalize_success(method=method, endpoint=endpoint, data=pag_payments)
            result["_meta"] = {
                "pages_fetched": pages_fetched,
                "truncated": truncated,
                "max_items_applied": max_items_applied_pag,
            }
            if category_id is not None:
                result["_meta"]["_filtered"] = True
                result["_meta"]["_filtered_total"] = len(pag_payments)
                result["_meta"]["_api_total"] = api_total_pag
            result["params"] = _compact_params({**params, "auto_paginate": True})
            return result

        data, err = await _do_request(
            client,
            config,
            method,
            endpoint,
            params=params,
            ws_slug=_extract_ws_slug_from_endpoint(endpoint),
        )
        if err is not None:
            return err

        # --- enrichment ---
        category_map: dict[int | str, dict[str, Any]] = {}
        category_names_resolved = False

        if include_category_name:
            cat_endpoint = f"/api/v1/ws/{resolved_ws}/payments/categories"
            cat_client = ctx.get_client(config)
            cat_data, cat_err = await _do_request(cat_client, config, method, cat_endpoint)
            if cat_err is None and cat_data is not None:
                category_map = _build_category_map(cat_data)
                category_names_resolved = bool(category_map)

        payments: list[Any] = extract_payment_items(data)
        payments = filter_payments_by_member(payments, member_id)

        # Bug #82: API silently ignores category_id — apply client-side filter
        api_total = len(payments) if isinstance(payments, list) else 0
        filtered_applied = False
        if category_id is not None and isinstance(payments, list):
            target_cat = str(category_id)
            filtered_list = [
                p for p in payments
                if isinstance(p, dict) and str(p.get("category_id") or "") == target_cat
            ]
            if len(filtered_list) != len(payments):
                filtered_applied = True
                payments = filtered_list

        if isinstance(payments, list):
            for p in payments:
                if isinstance(p, dict) and "category_name" not in p:
                    p["category_name"] = category_name_for_payment(p, category_map)

        # Apply max_items
        max_items_applied: int | None = None
        if max_items is not None and isinstance(payments, list) and len(payments) > max_items:
            payments = payments[:max_items]
            max_items_applied = max_items

        # Reconstruct data structure
        if isinstance(data, dict):
            data["data"] = payments
        else:
            data = payments

        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        result["_meta"] = {
            "category_names_resolved": category_names_resolved,
            "max_items_applied": max_items_applied,
        }
        if filtered_applied:
            result["_meta"]["_filtered"] = True
            result["_meta"]["_filtered_total"] = len(payments) if isinstance(payments, list) else 0
            result["_meta"]["_api_total"] = api_total
        return result

    @mcp_server.tool(annotations=_ann())
    async def otask_payment_create(
        name: str | None = None,
        date: str | None = None,
        type: str | None = None,
        type_id: int | str | None = None,
        amount: float | int | str | None = None,
        project_id: int | str | None = None,
        member_id: int | str | None = None,
        category_id: int | str | None = None,
        description: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a payment.

        Required: ``name``, ``date`` (Payment date, YYYY-MM-DD), ``type``.

        ``type`` accepts ``expense`` (200), ``income`` (100), or numeric
        ``100``/``200``. Mapped to API field ``type_id``.

        The MCP parameter ``date`` is mapped to the API field ``payment_date``.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        type = first_present(type, type_id)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required payment create field(s): name",
                missing_fields=["name"],
            )
        if _is_missing(date):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required payment create field(s): date",
                missing_fields=["date"],
            )
        if _is_missing(type):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="type is required. Valid values: expense, income (or 100, 200)",
                missing_fields=["type"],
            )
        try:
            resolved_type_id = payment_type_id(type)
        except TypeError:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="type is required. Valid values: expense, income (or 100, 200)",
                missing_fields=["type"],
            )
        if resolved_type_id is None:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Invalid payment type. Use 'expense' (200), 'income' (100), or numeric 100/200.",
                field="type",
            )

        # --- Validate amount is numeric ---
        amount_err = validate_amount(amount, "amount")
        if amount_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint,
                error=amount_err,
                field="amount",
            )

        # --- Validate date is ISO format ---
        date_iso_err = validate_iso_date(date)
        if date_iso_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint,
                error=f"date: {date_iso_err}",
                field="date",
            )

        body = build_payment_create_body(
            name=name,
            amount=amount,
            type=type,
            date=date,
            project_id=project_id,
            member_id=member_id,
            category_id=category_id,
            description=description,
            compact_params=_compact_params,
        )

        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        entity_slug = extract_entity_slug(data)
        if entity_slug:
            result.setdefault("_meta", {})["entity_slug"] = entity_slug
        return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_payment_update(
        payment_slug: str | int | None = None,
        payment_id: int | str | None = None,
        ws_slug: str | None = None,
        name: str | None = None,
        amount: float | int | str | None = None,
        type: str | None = None,
        date: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Update a payment.

        ``payment_id`` (int) can be used as alternative to ``payment_slug``.

        The MCP parameters ``date`` and ``type`` are mapped to the API fields
        ``payment_date`` and ``type_id`` respectively.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/{payment_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        overrides = _compact_params(
            {
                "name": name,
                "amount": amount,
                "type_id": resolve_type_id(type),
                "payment_date": date,
                "description": description,
            }
        )
        if not overrides:
            provisional_slug = None if _is_missing(payment_slug) else str(payment_slug)
            if provisional_slug is None and payment_id is not None and not _is_missing(payment_id):
                provisional_slug = str(payment_id)
            endpoint = endpoint_template.format(
                ws_slug=resolved_ws,
                payment_slug=provisional_slug or "{payment_slug}",
            )
            return _validation_error(method=method, endpoint=endpoint, error="Payment update body must not be empty")

        client = ctx.get_client(config)
        resolved_payment, id_err = await _resolve_payment_identifier(
            payment_slug,
            payment_id,
            method=method,
            endpoint=endpoint_template,
            client=client,
            ws_slug=resolved_ws,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, payment_slug=resolved_payment)

        current_payment, fetch_err = await _fetch_payment_object(
            client,
            config,
            resolved_ws=resolved_ws,
            payment_slug=str(resolved_payment),
        )
        if fetch_err is not None:
            return fetch_err

        body = merge_payment_update_body(current_payment, overrides)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_payments_delete(
        payment_ids: list[int] | list[str] | None = None,
        ids: list[int] | list[str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete payments (batch). Accepts ``payment_ids`` or alias ``ids``."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        effective_ids = payment_ids or ids
        if not effective_ids:
            return _validation_error(method=method, endpoint=endpoint, error="payment_ids must not be empty")

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json={"lists": effective_ids})
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_payment_categories_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List payment categories.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/categories"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"page": page, "per_page": per_page})
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, params=params or None)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_payment_category_create(
        name: str | None = None,
        type: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a payment category."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/categories"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required payment category create field(s): name",
                missing_fields=["name"],
            )

        body = build_category_create_body(name=name, type=type, compact_params=_compact_params)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_payment_category_get(
        category: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single payment category by id."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/categories/{category}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, category=category)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_payment_category_update(
        category: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
        type: str | None = None,
    ) -> dict[str, Any]:
        """Update a payment category."""

        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/categories/{category}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, category=category)
        body = build_category_create_body(name=name, type=type, compact_params=_compact_params)
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Payment category update body must not be empty",
            )
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_payment_category_delete(
        category: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a payment category permanently."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/categories/{category}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, category=category)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_payments_import(
        file_content: str | None = None,
        format: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Import payments from CSV/spreadsheet payload."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/import"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params({"file": file_content, "format": format, "content": file_content})
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body or None)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_payments_import_example(ws_slug: str | None = None) -> dict[str, Any]:
        """Download an example file for payment import."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/example-import"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_payment_analytics(
        ws_slug: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        project_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Get finance analytics."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/analytics"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        # --- Validate date filters ---
        for field_name in ("date_from", "date_to"):
            val = locals().get(field_name)
            date_err = validate_iso_date(val)
            if date_err is not None:
                return _validation_error(
                    method=method, endpoint=endpoint,
                    error=f"{field_name}: {date_err}",
                    field=field_name,
                )

        params = _compact_params(
            {
                "date_from": date_from,
                "date_to": date_to,
                "project_id": project_id,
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
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_payments_export(
        ws_slug: str | None = None,
        format: str | None = None,
    ) -> dict[str, Any]:
        """Export payments from a workspace."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/export"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        normalized_format, format_error = normalize_export_format(format)
        if format_error is not None:
            return _validation_error(method=method, endpoint=endpoint, error=format_error)

        body = _compact_params({"format": normalized_format})
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body or None)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_payments_summary(
        ws_slug: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        project_id: int | str | None = None,
        member_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Aggregate payments into a financial summary with category breakdown.

        Calls payments_list + categories_list internally, returns:
        - total_income, total_expense, net (float)
        - by_category: [{id, name, type, amount, count}]
        - burn_rate: average daily expense (only if date_from/date_to provided)
        - period: {date_from, date_to}
        """

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        # --- Validate date filters ---
        for field_name in ("date_from", "date_to"):
            val = locals().get(field_name)
            date_err = validate_iso_date(val)
            if date_err is not None:
                return _validation_error(
                    method=method, endpoint=endpoint_template.format(ws_slug=resolved_ws),
                    error=f"{field_name}: {date_err}",
                    field=field_name,
                )

        # 1. Fetch payments
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = build_payments_query_params(
            date_from=date_from,
            date_to=date_to,
            project_id=project_id,
            member_id=member_id,
            per_page=100,
            compact_params=_compact_params,
        )
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, params=params,
            ws_slug=_extract_ws_slug_from_endpoint(endpoint),
        )
        if err is not None:
            return err

        # Normalize payments list (handles nested envelopes).
        payments: list[Any] = extract_payment_items(data)
        payments = filter_payments_by_member(payments, member_id)

        # 2. Fetch categories
        cat_endpoint = f"/api/v1/ws/{resolved_ws}/payments/categories"
        cat_client = ctx.get_client(config)
        cat_data, cat_err = await _do_request(cat_client, config, method, cat_endpoint)

        cat_map: dict[int | str, dict[str, Any]] = {}
        if cat_err is None and cat_data is not None:
            cat_map = _build_category_map(cat_data)

        # 3. Aggregate
        total_income = 0.0
        total_expense = 0.0
        cat_agg: dict[int | str, dict[str, Any]] = {}

        for p in payments:
            if not isinstance(p, dict):
                continue
            amount = float(p.get("amount") or 0)
            ptype = payment_type_id(p)
            cat_id = p.get("category_id")

            if ptype == 100:
                total_income += amount
            elif ptype == 200:
                total_expense += amount

            if cat_id is not None:
                if cat_id not in cat_agg:
                    cat_info = cat_map.get(cat_id, {})
                    cat_agg[cat_id] = {
                        "id": cat_id,
                        "name": cat_info.get("name") or category_name_for_payment(p, cat_map),
                        "type": cat_info.get("type"),
                        "amount": 0.0,
                        "count": 0,
                    }
                cat_agg[cat_id]["amount"] += amount
                cat_agg[cat_id]["count"] += 1

        # 4. Burn rate
        burn_rate: float | None = None
        if date_from and date_to:
            try:
                d_from = datetime.strptime(date_from, "%Y-%m-%d")
                d_to = datetime.strptime(date_to, "%Y-%m-%d")
                days = max((d_to - d_from).days, 1)
                burn_rate = round(total_expense / days, 2)
            except (ValueError, TypeError):
                burn_rate = None

        return {
            "ok": True,
            "period": {"date_from": date_from, "date_to": date_to},
            "total_income": round(total_income, 2),
            "total_expense": round(total_expense, 2),
            "net": round(total_income - total_expense, 2),
            "by_category": list(cat_agg.values()),
            "burn_rate": burn_rate,
            "_meta": {
                "payments_fetched": len(payments),
                "categories_fetched": len(cat_map),
            },
        }

    return {
        "otask_payments_list": otask_payments_list,
        "otask_payment_create": otask_payment_create,
        "otask_payment_update": otask_payment_update,
        "otask_payments_delete": otask_payments_delete,
        "otask_payment_categories_list": otask_payment_categories_list,
        "otask_payment_category_create": otask_payment_category_create,
        "otask_payment_category_get": otask_payment_category_get,
        "otask_payment_category_update": otask_payment_category_update,
        "otask_payment_category_delete": otask_payment_category_delete,
        "otask_payments_import": otask_payments_import,
        "otask_payments_import_example": otask_payments_import_example,
        "otask_payment_analytics": otask_payment_analytics,
        "otask_payments_export": otask_payments_export,
        "otask_payments_summary": otask_payments_summary,
    }
