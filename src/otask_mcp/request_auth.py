"""Request-scoped O!task bearer token for HTTP MCP deployments."""

from __future__ import annotations

import contextvars
import os
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp

from mcp.server.fastmcp import FastMCP

_otask_bearer_token: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "otask_bearer_token",
    default=None,
)

PUBLIC_PATHS = frozenset({"/health", "/ready"})


def http_auth_mode() -> str:
    """Return ``pass_through`` or ``env`` (default)."""

    return os.getenv("OTASK_HTTP_AUTH_MODE", "env").strip().lower()


def get_request_bearer_token() -> str | None:
    """Bearer token from the current HTTP request context, if any."""

    return _otask_bearer_token.get()


def parse_bearer_header(authorization: str | None) -> str | None:
    """Extract token from ``Authorization: Bearer …``."""

    if not authorization:
        return None
    prefix = "Bearer "
    if not authorization.startswith(prefix):
        return None
    token = authorization[len(prefix) :].strip()
    return token or None


class OtaskBearerMiddleware(BaseHTTPMiddleware):
    """Inject per-request O!task bearer token into a ContextVar."""

    def __init__(self, app: ASGIApp, *, require_bearer: bool = True) -> None:
        super().__init__(app)
        self._require_bearer = require_bearer

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        path = request.url.path.rstrip("/") or "/"
        if path in PUBLIC_PATHS:
            return await call_next(request)

        token = parse_bearer_header(request.headers.get("Authorization"))
        if (
            self._require_bearer
            and http_auth_mode() == "pass_through"
            and not token
        ):
            return JSONResponse(
                {
                    "ok": False,
                    "error": "missing_otask_bearer",
                    "hint": "Send Authorization: Bearer <otask_token from app login>",
                },
                status_code=401,
            )

        reset = _otask_bearer_token.set(token)
        try:
            return await call_next(request)
        finally:
            _otask_bearer_token.reset(reset)


def wrap_otask_bearer_app(app: ASGIApp, *, require_bearer: bool = True) -> ASGIApp:
    """Wrap a Starlette app with :class:`OtaskBearerMiddleware`."""

    return OtaskBearerMiddleware(app, require_bearer=require_bearer)


async def _health(_request: Request) -> JSONResponse:
    """Return server health including service status, tool count, and version."""
    from .server import mcp

    version = __import__("otask_mcp").__version__
    tool_count = len(mcp._tool_manager._tools)
    return JSONResponse({"status": "ok", "tool_count": tool_count, "version": version})


async def _ready(_request: Request) -> JSONResponse:
    from .server import mcp

    tool_count = len(mcp._tool_manager._tools)
    return JSONResponse({"ok": tool_count > 0, "tools": tool_count})


def register_health_routes(mcp_server: FastMCP) -> None:
    """Register unauthenticated ``/health`` and ``/ready`` on the MCP Starlette app."""

    existing = {getattr(route, "path", None) for route in mcp_server._custom_starlette_routes}
    if "/health" not in existing:
        mcp_server._custom_starlette_routes.append(Route("/health", _health, methods=["GET"]))
    if "/ready" not in existing:
        mcp_server._custom_starlette_routes.append(Route("/ready", _ready, methods=["GET"]))
