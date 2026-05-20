"""Miscellaneous MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..endpoints import search_endpoints
from mcp.types import ToolAnnotations as _TA


def register_misc_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register misc tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)


    OtaskAPIError = helpers["OtaskAPIError"]

    def _compact_params(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_params"](*args, **kwargs)

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _get_client(*args: Any, **kwargs: Any) -> Any:
        return helpers["_get_client"](*args, **kwargs)

    def _is_absolute_or_protocol_relative_path(*args: Any, **kwargs: Any) -> Any:
        return helpers["_is_absolute_or_protocol_relative_path"](*args, **kwargs)

    def _make_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_make_error"](*args, **kwargs)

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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_health() -> dict[str, Any]:
        """Return a placeholder health check for the oTask MCP server."""

        return {"ok": True, "status": "ok", "service": "otask-mcp"}

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_auth_status() -> dict[str, Any]:
        """Report oTask auth/configuration status without exposing secrets."""

        config = _config_factory()
        endpoint = "/api/v1/auth/login"
        method = "POST"
        status: dict[str, Any] = {
            "credentials_configured": config.has_credentials,
            "default_ws_slug_configured": bool(config.default_ws_slug),
            "base_url_configured": bool(config.base_url),
        }
        if not config.has_credentials:
            return _make_error(
                "OTASK_USER and OTASK_PASSWORD are required for authenticated requests",
                detail={"method": method, "endpoint": endpoint, "data": status},
                method=method,
                endpoint=endpoint,
                data=status,
            )

        client = _get_client(config)
        if getattr(client, "token", None):
            status.update({"authenticated": True, "token_reused": True})
            return _normalize_success(method=method, endpoint=endpoint, data=status)
        try:
            body = client.login()
        except OtaskAPIError as exc:
            payload = _normalize_error(exc, method=method, endpoint=endpoint)
            payload["data"] = status
            return payload

        # Never return login tokens or credentials from the status tool.
        safe_login_fields = {
            key: value
            for key, value in body.items()
            if key not in {"token", "access_token", "refresh_token"}
        }
        status.update({"authenticated": True, "login": safe_login_fields})
        return _normalize_success(method=method, endpoint=endpoint, data=status)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_global_search(query: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Search globally inside an oTask workspace."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/global-search"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, params={"query": query})
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    def otask_raw_request(
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
    ) -> dict[str, Any]:
        """Send a guarded generic oTask API request for endpoints not yet modeled as tools.

        This escape hatch is disabled unless ``OTASK_ENABLE_RAW_REQUEST=1``. It only
        accepts relative ``/api/v1/`` paths and a small HTTP method allowlist. File
        uploads are intentionally unsupported.
        """

        method_upper = (method or "").upper()
        endpoint = path
        config = _config_factory()
        if not config.enable_raw_request:
            return _validation_error(
                method=method_upper or "GET",
                endpoint=endpoint,
                error="otask_raw_request is disabled; set OTASK_ENABLE_RAW_REQUEST=1 to enable it",
            )

        allowed_methods = {"GET", "POST", "PUT", "PATCH", "DELETE"}
        if method_upper not in allowed_methods:
            return _validation_error(
                method=method_upper or "GET",
                endpoint=endpoint,
                error="Unsupported raw request method; allowed methods: DELETE, GET, PATCH, POST, PUT",
            )

        if (
            not isinstance(path, str)
            or _is_absolute_or_protocol_relative_path(path)
            or not path.startswith("/api/v1/")
        ):
            return _validation_error(
                method=method_upper,
                endpoint=endpoint,
                error="Raw request path must be a relative /api/v1/ path; absolute and protocol-relative URLs are not allowed",
            )

        request_params = _compact_params(params or {})
        client = _get_client(config)
        try:
            data = client.request(method_upper, path, params=request_params or None, json=json_body, auth=True)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method_upper, endpoint=path)
        return _normalize_success(method=method_upper, endpoint=path, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_endpoint_search(
        query: str, section: str | None = None, limit: int = 20
    ) -> dict[str, Any]:
        """Search the local extracted oTask endpoint catalog without credentials or network."""

        data = search_endpoints(query=query, section=section, limit=limit)
        return _normalize_success(method="LOCAL", endpoint="otask_endpoints.json", data=data)

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj)
        and (
            name == "otask_health"
            or name == "otask_auth_status"
            or name == "otask_global_search"
            or name == "otask_raw_request"
            or name == "otask_endpoint_search"
        )
    }
    return exported