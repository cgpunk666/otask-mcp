"""Calendar-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..client import OtaskAPIError
from ..context import ToolContext
from ..server_core import (
    _compact_params,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
)
from ._annotations import _ann


def register_calendar_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register calendar-domain tools on the provided FastMCP instance."""

    # ------------------------------------------------------------------
    # Calendar — Read
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_calendar_weekly(
        week_start: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get weekly calendar view for an oTask workspace.

        Returns weekly task overview. Optional ``week_start`` (YYYY-MM-DD)
        defaults to the current week.
        """
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/calendar"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"date_from": week_start}) or None
        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, params=params)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_calendar_days_load_more(
        day: str | None = None,
        direction: str = "next",
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Load more calendar days (next or previous batch).

        Pass ``day`` (YYYY-MM-DD) as the reference point and ``direction``
        (``"next"`` or ``"prev"``) to indicate which direction to load.
        """
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/calendar/days"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"day": day, "direction": direction})
        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_calendar_month_days(
        month_start: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get monthly calendar view for an oTask workspace.

        Pass ``month_start`` (YYYY-MM-DD or YYYY-MM) to select the month.
        Defaults to the current month.
        """
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/month-calendar/days"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"month_start": month_start}) or None
        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        result["params"] = body
        return result

    return {
        "otask_calendar_weekly": otask_calendar_weekly,
        "otask_calendar_days_load_more": otask_calendar_days_load_more,
        "otask_calendar_month_days": otask_calendar_month_days,
    }
