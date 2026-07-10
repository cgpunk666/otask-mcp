"""Progress reporting helpers for long-running MCP operations.

Uses FastMCP's ``Context.report_progress()`` to notify MCP clients about
the progress of imports, exports, and bulk operations.

Usage inside a tool function::

    from .progress import report_if_available

    await report_if_available(mcp_server, 0.5, total=1.0, message="Halfway")
"""

from __future__ import annotations

from contextlib import suppress

from mcp.server.fastmcp import FastMCP


async def report_if_available(
    mcp_server: FastMCP,
    progress: float,
    total: float | None = None,
    message: str | None = None,
) -> None:
    """Send a progress notification, silently skipping when unavailable.

    ``mcp_server`` — the FastMCP instance (available in tool closure).
    ``progress`` — 0.0 .. total (or 1.0 if total is None).
    ``total`` — optional upper bound for fractional progress.
    ``message`` — optional human-readable status message.
    """
    try:
        ctx = mcp_server.get_context()
    except Exception:
        return  # no active context — e.g. running in tests or stdio without client
    if ctx is not None:
        with suppress(Exception):
            await ctx.report_progress(progress=progress, total=total, message=message)
