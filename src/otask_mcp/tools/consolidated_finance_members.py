"""Consolidated finance and members tools (Phase B2).

Replaces 9 finance tools with ``otask_payment`` and 12 member tools with ``otask_member``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from ._envelopes import (
    build_category_create_body,
    build_payment_create_body,
    build_payments_query_params,
    category_name_for_payment,
    extract_category_list,
    extract_payment_items,
    extract_payment_object,
    filter_payments_by_member,
    flatten_category_tree,
    merge_payment_update_body,
    normalize_export_format,
    payment_type_id,
    resolve_type_id,
)


def register_consolidated_finance_members_tools(
    mcp_server: FastMCP, *, helpers: dict[str, Any]
) -> None:
    """Register consolidated finance and member tools."""

    # -- local _ann (NOT from helpers) ------------------------------------
    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)

    # -- helper proxies ---------------------------------------------------
    OtaskAPIError = helpers["OtaskAPIError"]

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

    def _fetch_payment_object(
        client: Any,
        config: Any,
        *,
        resolved_ws: str,
        payment_slug: str,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """Load current payment state for merge-before-update flows."""

        get_endpoint = f"/api/v1/ws/{resolved_ws}/payments/{payment_slug}"
        try:
            current_data = client.request("GET", get_endpoint)
            payment_obj = extract_payment_object(current_data)
            if payment_obj:
                return payment_obj, None
        except OtaskAPIError:
            pass

        list_endpoint = f"/api/v1/ws/{resolved_ws}/payments"
        list_data, list_err = _do_request(
            client,
            config,
            "GET",
            list_endpoint,
            params={"per_page": 100, "page": 1},
            ws_slug=resolved_ws,
        )
        if list_err is not None:
            return {}, list_err

        for payment in extract_payment_items(list_data):
            if isinstance(payment, dict) and str(payment.get("slug")) == str(payment_slug):
                return payment, None
        return {}, _validation_error(
            method="GET",
            endpoint=get_endpoint,
            error=f"Payment not found for slug: {payment_slug}",
        )

    def _build_category_map(cat_data: Any) -> dict[int | str, dict[str, Any]]:
        return flatten_category_tree(extract_category_list(cat_data))

    # ── Tool 1: otask_payment ──────────────────────────────────────────

    @mcp_server.tool(annotations=_ann())
    def otask_payment(
        action: str,
        payment_slug: str | None = None,
        name: str | None = None,
        amount: int | float | str | None = None,
        date: str | None = None,
        type: str | None = None,
        description: str | None = None,
        category_id: int | str | None = None,
        project_id: int | str | None = None,
        member_id: int | str | None = None,
        payment_ids: list[int] | list[str] | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
        format: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Consolidated payment tool.

        Actions: list, create, update, delete, analytics, export,
        summary, categories_list, category_create
        """

        # ── list ────────────────────────────────────────────────────
        if action == "list":
            method = "GET"
            config = _config_factory()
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
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── create ──────────────────────────────────────────────────
        if action == "create":
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/payments/create"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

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
                    error="Missing required payment create field(s): type",
                    missing_fields=["type"],
                )
            if payment_type_id(type) is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="Invalid payment type. Use 'expense' (200), 'income' (100), or numeric 100/200.",
                    field="type",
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

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── update ──────────────────────────────────────────────────
        if action == "update":
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/payments/{payment_slug}/update"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            if _is_missing(payment_slug):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="Missing required field: payment_slug",
                    missing_fields=["payment_slug"],
                )

            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, payment_slug=payment_slug
            )
            assert payment_slug is not None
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
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="Payment update body must not be empty",
                )

            client = _get_client(config)
            current_payment, fetch_err = _fetch_payment_object(
                client,
                config,
                resolved_ws=resolved_ws,
                payment_slug=payment_slug,
            )
            if fetch_err is not None:
                return fetch_err

            body = merge_payment_update_body(current_payment, overrides)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── delete ──────────────────────────────────────────────────
        if action == "delete":
            method = "DELETE"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/payments/destroy"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

            if not payment_ids:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="payment_ids must not be empty",
                )

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json={"lists": payment_ids})
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── analytics ───────────────────────────────────────────────
        if action == "analytics":
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/payments/analytics"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)
            params = _compact_params(
                {
                    "date_from": date_from,
                    "date_to": date_to,
                    "project_id": project_id,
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
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── export ──────────────────────────────────────────────────
        if action == "export":
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/payments/export"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

            normalized_format, format_error = normalize_export_format(format)
            if format_error is not None:
                return _validation_error(method=method, endpoint=endpoint, error=format_error)

            body = _compact_params({"format": normalized_format})
            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body or None)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── summary ─────────────────────────────────────────────────
        if action == "summary":
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/payments"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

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
                return err

            payments: list[Any] = extract_payment_items(data)
            payments = filter_payments_by_member(payments, member_id)

            cat_endpoint = f"/api/v1/ws/{resolved_ws}/payments/categories"
            cat_client = _get_client(config)
            cat_data, cat_err = _do_request(cat_client, config, method, cat_endpoint)

            cat_map: dict[int | str, dict[str, Any]] = {}
            if cat_err is None and cat_data is not None:
                cat_map = _build_category_map(cat_data)

            total_income = 0.0
            total_expense = 0.0
            cat_agg: dict[int | str, dict[str, Any]] = {}

            for p in payments:
                if not isinstance(p, dict):
                    continue
                pamount = float(p.get("amount") or 0)
                ptype = payment_type_id(p)
                pcat_id = p.get("category_id")

                if ptype == 100:
                    total_income += pamount
                elif ptype == 200:
                    total_expense += pamount

                if pcat_id is not None:
                    if pcat_id not in cat_agg:
                        cat_info = cat_map.get(pcat_id, {})
                        cat_agg[pcat_id] = {
                            "id": pcat_id,
                            "name": cat_info.get("name") or category_name_for_payment(p, cat_map),
                            "type": cat_info.get("type"),
                            "amount": 0.0,
                            "count": 0,
                        }
                    cat_agg[pcat_id]["amount"] += pamount
                    cat_agg[pcat_id]["count"] += 1

            # 4. Burn rate
            burn_rate: float | None = None
            if date_from and date_to:
                try:
                    d_from = datetime.strptime(date_from, "%Y-%m-%d")
                    d_to = datetime.strptime(date_to, "%Y-%m-%d")
                    days = max((d_to - d_from).days, 1)
                    burn_rate = round(total_expense / days, 2)
                except (ValueError, TypeError):
                    pass

            summary_result: dict[str, Any] = {
                "ok": True,
                "period": {"date_from": date_from, "date_to": date_to},
                "total_income": round(total_income, 2),
                "total_expense": round(total_expense, 2),
                "net": round(total_income - total_expense, 2),
                "by_category": list(cat_agg.values()),
                "burn_rate": burn_rate,
                "_meta": {
                    "action": action,
                    "payments_fetched": len(payments),
                    "categories_fetched": len(cat_map),
                },
            }
            return summary_result

        # ── categories_list ─────────────────────────────────────────
        if action == "categories_list":
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/payments/categories"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)
            client = _get_client(config)
            data, err = _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── category_create ─────────────────────────────────────────
        if action == "category_create":
            method = "POST"
            config = _config_factory()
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

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── unknown action ──────────────────────────────────────────
        return _validation_error(
            method="",
            endpoint="",
            error=f"Unknown action: {action!r}. "
            "Valid: list, create, update, delete, analytics, export, "
            "summary, categories_list, category_create",
        )

    # ── Tool 2: otask_member ───────────────────────────────────────────

    @mcp_server.tool(annotations=_ann())
    def otask_member(
        action: str,
        member_id: int | str | None = None,
        role_id: int | str | None = None,
        emails: list[str] | None = None,
        query: str | None = None,
        search: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Consolidated member tool.

        Actions: list, get, info, resolve, invite, cancel_invite, accept,
        change_role, update, remove, destroy, export
        """

        # ── list ────────────────────────────────────────────────────
        if action == "list":
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)
            params = _compact_params(
                {"page": page, "per_page": per_page, "search": search}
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
                return err
            filtered_client_side = False
            if search is not None and str(search).strip():
                from ._member_resolver import apply_members_list_search

                data, filtered_client_side = apply_members_list_search(data, search)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            if filtered_client_side:
                result["_meta"]["filtered_client_side"] = True
                result["_meta"]["search"] = search
            return result

        # ── get ─────────────────────────────────────────────────────
        if action == "get":
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/{member_id}/info"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            if _is_missing(member_id):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="Missing required field: member_id",
                    missing_fields=["member_id"],
                )

            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, member_id=member_id
            )
            client = _get_client(config)
            data, err = _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── info ────────────────────────────────────────────────────
        if action == "info":
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/info"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            if _is_missing(member_id):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="Missing required field: member_id",
                    missing_fields=["member_id"],
                )

            endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)
            client = _get_client(config)
            data, err = _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── resolve ─────────────────────────────────────────────────
        if action == "resolve":
            method = "GET"
            config = _config_factory()
            endpoint_template = "/api/v1/ws/{ws_slug}/members"

            if _is_missing(query):
                resolved_ws_fallback = _resolve_ws_slug(config, ws_slug) or ""
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template.format(ws_slug=resolved_ws_fallback),
                    error="Missing required field: query",
                    field="query",
                )

            # query is guaranteed non-None after the check above
            _query: str = query  # type: ignore[assignment]

            try:
                from ._member_resolver import resolve_member

                resolve_result = resolve_member(_query, ws_slug, config=config)
            except ValueError as exc:
                if "workspace" in str(exc).lower():
                    return _missing_ws_error(method=method, endpoint=endpoint_template)
                resolved_ws_fallback = _resolve_ws_slug(config, ws_slug) or ""
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template.format(ws_slug=resolved_ws_fallback),
                    error=str(exc),
                    field="query",
                )

            if "error" in resolve_result:
                return resolve_result["error"]

            resolved_ws = _resolve_ws_slug(config, ws_slug) or ""
            endpoint = endpoint_template.format(ws_slug=resolved_ws)
            result = _normalize_success(
                method=method, endpoint=endpoint, data=resolve_result
            )
            result["_meta"] = {"action": action}
            return result

        # ── invite ──────────────────────────────────────────────────
        if action == "invite":
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/invite"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

            if not emails:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="emails must not be empty",
                )

            body = _compact_params({"emails": emails, "role_id": role_id})

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── cancel_invite ───────────────────────────────────────────
        if action == "cancel_invite":
            method = "DELETE"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/cancel"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            if _is_missing(member_id):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="Missing required field: member_id",
                    missing_fields=["member_id"],
                )

            endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

            client = _get_client(config)
            try:
                data = client.request(method, endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── accept ──────────────────────────────────────────────────
        if action == "accept":
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/accept"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            if _is_missing(member_id):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="Missing required field: member_id",
                    missing_fields=["member_id"],
                )

            endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

            client = _get_client(config)
            try:
                data = client.request(method, endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── change_role ─────────────────────────────────────────────
        if action == "change_role":
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/change-role"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

            if _is_missing(member_id):
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="Missing required field: member_id",
                    missing_fields=["member_id"],
                )
            if _is_missing(role_id):
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="Missing required field: role_id",
                    missing_fields=["role_id"],
                )

            client = _get_client(config)
            try:
                data = client.request(
                    method, endpoint, json={"member_id": member_id, "role_id": role_id}
                )
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── update ──────────────────────────────────────────────────
        if action == "update":
            method = "PUT"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/update"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            if _is_missing(member_id):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="Missing required field: member_id",
                    missing_fields=["member_id"],
                )

            endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

            body = _compact_params({"role_id": role_id})
            if not body:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="Update body must not be empty",
                )

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── remove ──────────────────────────────────────────────────
        if action == "remove":
            method = "DELETE"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/{member_id}/destroy"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            if _is_missing(member_id):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="Missing required field: member_id",
                    missing_fields=["member_id"],
                )

            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, member_id=member_id
            )

            client = _get_client(config)
            try:
                data = client.request(method, endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── destroy ─────────────────────────────────────────────────
        if action == "destroy":
            method = "DELETE"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/destroy"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            if _is_missing(member_id):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template,
                    error="Missing required field: member_id",
                    missing_fields=["member_id"],
                )

            endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

            client = _get_client(config)
            try:
                data = client.request(method, endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── export ──────────────────────────────────────────────────
        if action == "export":
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/members/export"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

            client = _get_client(config)
            try:
                data = client.request(method, endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {"action": action}
            return result

        # ── unknown action ──────────────────────────────────────────
        return _validation_error(
            method="",
            endpoint="",
            error=f"Unknown action: {action!r}. "
            "Valid: list, get, info, resolve, invite, cancel_invite, "
            "accept, change_role, update, remove, destroy, export",
        )
