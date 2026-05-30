"""Observability metrics aggregation for structured oTask MCP events."""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any


def _nearest_rank(sorted_values: list[int], percentile: float) -> int | None:
    """Return nearest-rank percentile value for deterministic small-sample behavior."""

    if not sorted_values:
        return None
    rank = max(1, math.ceil(percentile * len(sorted_values)))
    return sorted_values[rank - 1]


def compute_latency_percentiles(latencies_ms: list[int]) -> dict[str, int | None]:
    """Compute deterministic latency percentiles from millisecond values."""

    cleaned = sorted(v for v in latencies_ms if isinstance(v, int) and v >= 0)
    return {
        "p50_ms": _nearest_rank(cleaned, 0.50),
        "p95_ms": _nearest_rank(cleaned, 0.95),
        "p99_ms": _nearest_rank(cleaned, 0.99),
    }


def _parse_event_line(line: str) -> dict[str, Any] | None:
    raw = line.strip()
    if not raw:
        return None

    # Accept direct JSON event lines and Python logger-style prefix lines.
    candidate = raw
    if "{" in raw and not raw.startswith("{"):
        candidate = raw[raw.find("{") :]

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        return None

    if not isinstance(parsed, dict):
        return None
    return parsed


def load_structured_events(paths: list[Path]) -> list[dict[str, Any]]:
    """Load JSON structured events from one or more newline-delimited log files."""

    events: list[dict[str, Any]] = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            event = _parse_event_line(line)
            if event is not None:
                events.append(event)
    return events


def aggregate_observability_metrics(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate request/tool metrics from structured logs."""

    tool_counter: Counter[str] = Counter()
    event_counter: Counter[str] = Counter()
    status_counter: Counter[str] = Counter()
    error_code_counter: Counter[str] = Counter()
    latencies: list[int] = []

    for event in events:
        tool_name = event.get("tool_name")
        if isinstance(tool_name, str) and tool_name.strip():
            tool_counter[tool_name] += 1

        event_name = event.get("event")
        if isinstance(event_name, str) and event_name.strip():
            event_counter[event_name] += 1

        status = event.get("status")
        if isinstance(status, str) and status.strip():
            normalized = status.strip().lower()
            status_counter[normalized] += 1

        error_code = event.get("error_code")
        if isinstance(error_code, str) and error_code.strip():
            error_code_counter[error_code.strip()] += 1

        duration = event.get("duration_ms")
        if isinstance(duration, int) and duration >= 0:
            latencies.append(duration)

    total = len(events)
    success = status_counter.get("ok", 0)
    failure = total - success

    return {
        "schema_version": "1",
        "totals": {
            "events": total,
            "tools": int(sum(tool_counter.values())),
            "success": success,
            "failure": failure,
        },
        "counts": {
            "by_tool": dict(sorted(tool_counter.items())),
            "by_event": dict(sorted(event_counter.items())),
            "by_status": dict(sorted(status_counter.items())),
            "by_error_code": dict(sorted(error_code_counter.items())),
        },
        "latency": {
            "samples": len(latencies),
            "min_ms": min(latencies) if latencies else None,
            "max_ms": max(latencies) if latencies else None,
            **compute_latency_percentiles(latencies),
        },
    }


def render_metrics_markdown(report: dict[str, Any]) -> str:
    """Render concise markdown report from aggregated metrics."""

    totals = report.get("totals", {})
    counts = report.get("counts", {})
    latency = report.get("latency", {})

    lines: list[str] = [
        "# oTask MCP Observability Metrics",
        "",
        "## Summary",
        "",
        f"- Events: {totals.get('events', 0)}",
        f"- Tool requests: {totals.get('tools', 0)}",
        f"- Success: {totals.get('success', 0)}",
        f"- Failure: {totals.get('failure', 0)}",
        "",
        "## Latency",
        "",
        f"- Samples: {latency.get('samples')}",
        f"- min/p50/p95/p99/max (ms): {latency.get('min_ms')} / {latency.get('p50_ms')} / {latency.get('p95_ms')} / {latency.get('p99_ms')} / {latency.get('max_ms')}",
        "",
        "## Error codes",
        "",
    ]

    by_error_code = counts.get("by_error_code", {})
    if isinstance(by_error_code, dict) and by_error_code:
        for key, value in by_error_code.items():
            lines.append(f"- `{key}`: {value}")
    else:
        lines.append("- (none)")

    lines.extend(["", "## Tool counts", ""])
    by_tool = counts.get("by_tool", {})
    if isinstance(by_tool, dict) and by_tool:
        for key, value in by_tool.items():
            lines.append(f"- `{key}`: {value}")
    else:
        lines.append("- (none)")

    lines.append("")
    return "\n".join(lines)
