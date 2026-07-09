#!/usr/bin/env python3
"""Performance benchmark script for the oTask MCP server.

Measures:
  - Total tool count (registered tools)
  - Simulation of startup time (import + bootstrap)
  - Round-trip time for otask_health (when server is running)

Outputs a single JSON line to stdout for easy ingestion by CI or tooling.

Usage::

    # Offline benchmark (tool count only, no running server)
    python scripts/benchmark.py

    # Full benchmark (requires a running server on MCP_HOST:MCP_PORT)
    OTASK_BENCHMARK_URL=http://127.0.0.1:8000 OTASK_BENCHMARK_TOKEN=... python scripts/benchmark.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _measure_tool_count() -> int:
    """Eagerly import the server and count registered tools (before profile filtering)."""
    # Clear any cached imports for a clean measurement
    for mod in list(sys.modules.keys()):
        if mod.startswith("otask_mcp"):
            sys.modules.pop(mod, None)

    import otask_mcp.server as server  # noqa: F811

    # Trigger registration by accessing the mcp object
    return len(server._FULL_TOOL_REGISTRY)


def _measure_startup_time() -> float:
    """Measure the time to import and bootstrap the server."""
    for mod in list(sys.modules.keys()):
        if mod.startswith("otask_mcp"):
            sys.modules.pop(mod, None)

    start = time.perf_counter()

    import otask_mcp.server as server  # noqa: F401  # trigger full registration

    elapsed_ms = (time.perf_counter() - start) * 1000
    return round(elapsed_ms, 1)


def _measure_health_latency(url: str, token: str | None) -> float:
    """Measure round-trip latency to the otask_health MCP endpoint via HTTP POST.

    Uses ``otask_call`` tool proxy with tool_name=otask_health.
    """
    import httpx

    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    # MCP Streamable HTTP endpoint — POST with messages
    payload = {
        "jsonrpc": "2.0",
        "id": "benchmark-1",
        "method": "tools/call",
        "params": {
            "name": "otask_health",
            "arguments": {},
        },
    }

    start = time.perf_counter()
    with httpx.Client(timeout=30) as client:
        response = client.post(url, json=payload, headers=headers)
        response.raise_for_status()
    elapsed_ms = (time.perf_counter() - start) * 1000
    return round(elapsed_ms, 1)


def main() -> None:
    benchmark_url = os.getenv("OTASK_BENCHMARK_URL", "").strip()
    benchmark_token = os.getenv("OTASK_BENCHMARK_TOKEN", "").strip()

    result: dict[str, Any] = {
        "tool_count": 0,
        "startup_ms": 0,
        "health_latency_ms": None,
        "timestamp": datetime.now(UTC).isoformat(),
    }

    # 1. Tool count
    try:
        result["tool_count"] = _measure_tool_count()
    except Exception as exc:
        print(f"WARN: tool count measurement failed: {exc}", file=sys.stderr)

    # 2. Startup time
    try:
        result["startup_ms"] = _measure_startup_time()
    except Exception as exc:
        print(f"WARN: startup time measurement failed: {exc}", file=sys.stderr)

    # 3. Health latency (only when a server URL is configured)
    if benchmark_url:
        try:
            result["health_latency_ms"] = _measure_health_latency(
                benchmark_url, benchmark_token or None
            )
        except Exception as exc:
            print(
                f"WARN: health latency measurement failed (is the server running at {benchmark_url}?): {exc}",
                file=sys.stderr,
            )

    print(json.dumps(result, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
