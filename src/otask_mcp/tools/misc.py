"""Miscellaneous MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..client import OtaskAPIError
from ..context import ToolContext
from ..endpoints import search_endpoints
from ..server_core import (
    _compact_params,
    _do_request,
    _is_absolute_or_protocol_relative_path,
    _make_error,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ..utils.read_cache import get_read_cache
from ._annotations import _ann


def register_misc_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register misc tools on the provided FastMCP instance."""

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_health() -> dict[str, Any]:
        """Return health status for the oTask MCP server: service status, tool count, and version."""

        version = __import__("otask_mcp").__version__
        tool_count = len(mcp_server._tool_manager._tools)
        return {"status": "ok", "tool_count": tool_count, "version": version}

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_mcp_version() -> dict[str, Any]:
        """Return oTask MCP server version, git SHA, build timestamp, and tool profile info.

        Reads version from the package metadata, git SHA from ``OTASK_GIT_SHA``
        env var (or ``git rev-parse HEAD`` at startup), build date from
        ``OTASK_BUILD_DATE`` env var, and the currently active tool profile.

        Returns all available profile names and the count of exposed tools.
        """

        import os as _os
        import subprocess as _sp
        from datetime import UTC, datetime

        # ── Version ─────────────────────────────────────────────────
        version = __import__("otask_mcp").__version__

        # ── Git SHA ─────────────────────────────────────────────────
        git_sha: str | None = _os.getenv("OTASK_GIT_SHA")
        if not git_sha:
            try:
                result = _sp.run(
                    ["git", "rev-parse", "HEAD"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.returncode == 0:
                    git_sha = result.stdout.strip()[:8]
            except Exception:
                pass

        # ── Build timestamp ─────────────────────────────────────────
        build_date = _os.getenv("OTASK_BUILD_DATE")
        if not build_date:
            build_date = datetime.now(UTC).isoformat()

        # ── Profiles ────────────────────────────────────────────────
        # Import server internals lazily to avoid circular imports
        from ..server import _TOOL_PROFILE_PREFIXES

        all_profiles = sorted(set(_TOOL_PROFILE_PREFIXES.keys()) | {"core"})
        current_profile = _os.getenv("OTASK_TOOL_PROFILE", "meta")

        # ── Tool count ──────────────────────────────────────────────
        exposed_tools = mcp_server._tool_manager._tools
        # Try full registry for total count
        total_registered = len(exposed_tools)
        try:
            from ..server import _FULL_TOOL_REGISTRY
            total_registered = len(_FULL_TOOL_REGISTRY)
        except Exception:
            pass

        return {
            "ok": True,
            "version": version,
            "git_sha": git_sha or "unknown",
            "build_date": build_date,
            "tool_profiles": {
                "available": all_profiles,
                "active": current_profile,
            },
            "tools": {
                "exposed": len(exposed_tools),
                "total_registered": total_registered,
            },
        }

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_auth_status(ws_slug: str | None = None) -> dict[str, Any]:
        """Report oTask auth/configuration status without exposing secrets.

        ``ws_slug`` is optional and ignored — auth status is global, not workspace-scoped.
        """

        config = ctx.config_factory()
        auth_mode = "api_token" if config.uses_api_token else "login"
        endpoint = "OTASK_API_TOKEN" if config.uses_api_token else "/api/v1/auth/login"
        method = "CONFIG" if config.uses_api_token else "POST"
        status: dict[str, Any] = {
            "credentials_configured": config.has_credentials,
            "auth_mode": auth_mode,
            "default_ws_slug_configured": bool(config.default_ws_slug),
            "base_url_configured": bool(config.base_url),
        }
        if not config.has_credentials:
            return _make_error(
                "OTASK_API_TOKEN or OTASK_USER and OTASK_PASSWORD are required for authenticated requests",
                detail={"method": method, "endpoint": endpoint, "data": status},
                method=method,
                endpoint=endpoint,
                data=status,
            )

        if config.uses_api_token:
            status.update({"authenticated": True, "api_token_configured": True})
            return _normalize_success(method=method, endpoint=endpoint, data=status)

        client = ctx.get_client(config)
        if getattr(client, "token", None):
            status.update({"authenticated": True, "token_reused": True})
            return _normalize_success(method=method, endpoint=endpoint, data=status)
        try:
            body = await client.login()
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
    async def otask_global_search(query: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Search globally inside an oTask workspace."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/global-search"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, params={"query": query}, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_raw_request(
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
        config = ctx.config_factory()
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
        client = ctx.get_client(config)
        try:
            data = await client.request(method_upper, path, params=request_params or None, json=json_body, auth=True)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method_upper, endpoint=path)
        return _normalize_success(method=method_upper, endpoint=path, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_endpoint_search(
        query: str, section: str | None = None, limit: int = 20
    ) -> dict[str, Any]:
        """Search the local extracted oTask endpoint catalog without credentials or network."""

        data = search_endpoints(query=query, section=section, limit=limit)
        return _normalize_success(method="LOCAL", endpoint="otask_endpoints.json", data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_cache_invalidate(
        tools: list[str] | None = None,
    ) -> dict[str, Any]:
        """Invalidate (clear) cached responses for one or more oTask list tools.

        Pass ``tools`` with tool names like ``["otask_projects_list", "otask_members_list"]``.
        When ``tools`` is omitted or empty, ALL cached responses are cleared.

        Cache TTL is 120 seconds; after invalidation the next call fetches fresh data.
        """

        cache = get_read_cache()
        if not tools:
            count = await cache.invalidate()
            return {"ok": True, "cleared": count, "all": True}
        count = 0
        for name in tools:
            if await cache.invalidate(name):
                count += 1
        return {"ok": True, "cleared": count, "tools": tools}

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj)
        and (
            name == "otask_health"
            or name == "otask_mcp_version"
            or name == "otask_auth_status"
            or name == "otask_global_search"
            or name == "otask_raw_request"
            or name == "otask_endpoint_search"
            or name == "otask_cache_invalidate"
        )
    }
    return exported