"""Tests for progress reporting in long-running operations."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

# ── Fake progress context ───────────────────────────────────────────────────


class FakeProgressContext:
    """Simulates an MCP context that records progress calls."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def report_progress(
        self, progress: float, total: float | None = None, message: str | None = None
    ) -> None:
        call: dict[str, Any] = {"progress": progress}
        if total is not None:
            call["total"] = total
        if message is not None:
            call["message"] = message
        self.calls.append(call)


# ── report_if_available tests ───────────────────────────────────────────────


async def test_report_if_available_sends_progress() -> None:
    """Normal path: context is available and records progress."""
    from otask_mcp.progress import report_if_available

    ctx = FakeProgressContext()
    mcp = MagicMock()
    mcp.get_context.return_value = ctx

    await report_if_available(mcp, 5.0, total=10.0, message="Halfway")

    assert len(ctx.calls) == 1
    assert ctx.calls[0]["progress"] == 5.0
    assert ctx.calls[0]["total"] == 10.0
    assert ctx.calls[0]["message"] == "Halfway"


async def test_report_if_available_handles_missing_context() -> None:
    """When get_context raises, silently skip."""
    from otask_mcp.progress import report_if_available

    mcp = MagicMock()
    mcp.get_context.side_effect = RuntimeError("no context")

    # Should not raise
    await report_if_available(mcp, 1.0)


async def test_report_if_available_handles_none_context() -> None:
    """When get_context returns None, silently skip."""
    from otask_mcp.progress import report_if_available

    mcp = MagicMock()
    mcp.get_context.return_value = None

    await report_if_available(mcp, 1.0)


async def test_report_if_available_handles_report_exception() -> None:
    """When report_progress raises, silently skip."""
    from otask_mcp.progress import report_if_available

    ctx = MagicMock()
    ctx.report_progress = AsyncMock(side_effect=RuntimeError("client gone"))
    mcp = MagicMock()
    mcp.get_context.return_value = ctx

    # Should not raise
    await report_if_available(mcp, 1.0)


# ── otask_call_batch progress integration tests ─────────────────────────────


async def test_batch_with_progress_reports_small_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Small batches (<3 calls) skip progress for brevity."""
    from otask_mcp.server import mcp as mcp_server

    ctx = FakeProgressContext()
    async def fake_report(mcp, progress, total=None, message=None):
        await ctx.report_progress(progress, total=total, message=message)
    monkeypatch.setattr("otask_mcp.tools.discovery.report_if_available", fake_report)

    # Find the batch tool in registered tools
    tools = mcp_server._tool_manager._tools
    batch_fn = tools.get("otask_call_batch")
    if batch_fn is None:
        pytest.skip("otask_call_batch not registered (profile-filtered?)")

    # Execute with 2 calls — should NOT trigger progress (threshold is 3)
    calls = [
        {"tool_name": "otask_help", "args": None},
        {"tool_name": "otask_health", "args": None},
    ]
    result = await batch_fn.fn(calls=calls)
    assert result.get("ok") is True
    # Progress should not be triggered for < 3 calls
    assert len(ctx.calls) == 0, f"Expected 0 progress calls for small batch, got {ctx.calls}"
