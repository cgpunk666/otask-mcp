"""Autonomous extraction - finance domain tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP


def register_finance_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register finance tools on the provided FastMCP instance."""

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

    @mcp_server.tool()
    def otask_payments_list(
        ws_slug: str | None = None,
        project_id: int | str | None = None,
        member_id: int | str | None = None,
        category_id: int | str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        """List payments with optional filters (date range, project, member, category)."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params(
            {
                "project_id": project_id,
                "member_id": member_id,
                "category_id": category_id,
                "date_from": date_from,
                "date_to": date_to,
                "page": page,
                "per_page": per_page,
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
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_payment_create(
        name: str | None = None,
        amount: float | int | str | None = None,
        type: str | None = None,
        date: str | None = None,
        project_id: int | str | None = None,
        member_id: int | str | None = None,
        category_id: int | str | None = None,
        description: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a payment."""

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

        body = _compact_params(
            {
                "name": name,
                "amount": amount,
                "type": type,
                "date": date,
                "project_id": project_id,
                "member_id": member_id,
                "category_id": category_id,
                "description": description,
            }
        )

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_payment_update(
        payment_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        amount: float | int | str | None = None,
        type: str | None = None,
        date: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Update a payment."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/{payment_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, payment_slug=payment_slug)
        body = _compact_params(
            {
                "name": name,
                "amount": amount,
                "type": type,
                "date": date,
                "description": description,
            }
        )
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Payment update body must not be empty")

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_payments_delete(
        payment_ids: list[int] | list[str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete payments (batch)."""

        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if not payment_ids:
            return _validation_error(method=method, endpoint=endpoint, error="payment_ids must not be empty")

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json={"ids": payment_ids})
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_payment_categories_list(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List payment categories."""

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
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_payment_category_create(
        name: str | None = None,
        type: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a payment category."""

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

        body = _compact_params({"name": name, "type": type})

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_payment_analytics(
        ws_slug: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        project_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Get finance analytics."""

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
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_payments_export(
        ws_slug: str | None = None,
        format: str | None = None,
    ) -> dict[str, Any]:
        """Export payments from a workspace."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/payments/export"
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

    return {"otask_payments_list": otask_payments_list, "otask_payment_create": otask_payment_create, "otask_payment_update": otask_payment_update, "otask_payments_delete": otask_payments_delete, "otask_payment_categories_list": otask_payment_categories_list, "otask_payment_category_create": otask_payment_category_create, "otask_payment_analytics": otask_payment_analytics, "otask_payments_export": otask_payments_export}