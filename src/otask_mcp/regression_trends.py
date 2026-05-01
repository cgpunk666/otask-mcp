"""Regression trend aggregation and dashboard rendering for CI artifacts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class MetricTrend:
    metric: str
    first: float | int
    last: float | int
    delta: float
    marker: str


def _safe_int(value: Any) -> int | None:
    if isinstance(value, int):
        return value
    return None


def _safe_float(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    return None


def classify_trend(*, first: float, last: float, tolerance: float = 0.0) -> str:
    """Classify trend where lower values are better."""

    delta = last - first
    if abs(delta) <= tolerance:
        return "stable"
    if delta < 0:
        return "improving"
    return "regressing"


def snapshot_from_artifacts(
    observability_report: dict[str, Any],
    live_smoke_report: dict[str, Any],
    *,
    commit: str = "unknown",
    timestamp: str | None = None,
) -> dict[str, Any]:
    totals = observability_report.get("totals", {})
    latency = observability_report.get("latency", {})
    counts = live_smoke_report.get("counts", {})

    events = totals.get("events") if isinstance(totals, dict) else None
    failures = totals.get("failure") if isinstance(totals, dict) else None
    failure_rate = 1.0
    if isinstance(events, int) and events > 0 and isinstance(failures, int) and failures >= 0:
        failure_rate = failures / events

    p95_ms = latency.get("p95_ms") if isinstance(latency, dict) else None
    expected_unavailable = (
        counts.get("expected_feature_unavailable") if isinstance(counts, dict) else None
    )

    return {
        "timestamp": timestamp or datetime.now(UTC).isoformat(),
        "commit": commit,
        "metrics": {
            "failure_rate": round(float(failure_rate), 6),
            "p95_latency_ms": _safe_int(p95_ms),
            "expected_feature_unavailable": _safe_int(expected_unavailable) or 0,
        },
    }


def _metrics_from_snapshot(snapshot: dict[str, Any]) -> dict[str, float | int] | None:
    metrics = snapshot.get("metrics")
    if isinstance(metrics, dict):
        failure_rate = _safe_float(metrics.get("failure_rate"))
        p95 = _safe_int(metrics.get("p95_latency_ms"))
        expected = _safe_int(metrics.get("expected_feature_unavailable"))
        if failure_rate is not None and p95 is not None and expected is not None:
            return {
                "failure_rate": round(failure_rate, 6),
                "p95_latency_ms": p95,
                "expected_feature_unavailable": expected,
            }

    # fallback for nightly drift summary style objects
    nested = snapshot.get("metrics")
    if isinstance(nested, dict):
        obs = nested.get("observability")
        smoke = nested.get("live_smoke")
        if isinstance(obs, dict) and isinstance(smoke, dict):
            events = _safe_int(obs.get("events"))
            failure = _safe_int(obs.get("failure"))
            p95_ms = _safe_int(obs.get("p95_latency_ms"))
            expected = _safe_int(smoke.get("expected_feature_unavailable"))
            if events is not None and failure is not None and p95_ms is not None and expected is not None:
                rate = 1.0 if events == 0 else failure / events
                return {
                    "failure_rate": round(float(rate), 6),
                    "p95_latency_ms": p95_ms,
                    "expected_feature_unavailable": expected,
                }

    return None


def _entry_from_snapshot(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    metrics = _metrics_from_snapshot(snapshot)
    if metrics is None:
        return None
    return {
        "timestamp": snapshot.get("timestamp") or snapshot.get("generated_at") or "unknown",
        "commit": snapshot.get("commit") or "unknown",
        "metrics": metrics,
    }


def load_history(path: Path) -> list[dict[str, Any]]:
    """Load regression history from jsonl or a directory of json snapshots."""

    if not path.exists():
        return []

    entries: list[dict[str, Any]] = []
    if path.is_dir():
        for candidate in sorted(path.glob("*.json")):
            payload = json.loads(candidate.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                entry = _entry_from_snapshot(payload)
                if entry is not None:
                    entries.append(entry)
        return entries

    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        raw = line.strip()
        if not raw:
            continue
        payload = json.loads(raw)
        if isinstance(payload, dict):
            entry = _entry_from_snapshot(payload)
            if entry is not None:
                entries.append(entry)
    return entries


def append_history_entry(path: Path, entry: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def compute_trends(history: list[dict[str, Any]]) -> dict[str, Any]:
    if not history:
        raise ValueError("History is empty")

    latest = history[-1]
    metrics: dict[str, MetricTrend] = {}
    tolerances = {
        "failure_rate": 0.005,
        "p95_latency_ms": 20.0,
        "expected_feature_unavailable": 0.0,
    }

    for key in ("failure_rate", "p95_latency_ms", "expected_feature_unavailable"):
        series = [entry["metrics"][key] for entry in history if key in entry.get("metrics", {})]
        if not series:
            continue
        first = float(series[0])
        last = float(series[-1])
        metrics[key] = MetricTrend(
            metric=key,
            first=series[0],
            last=series[-1],
            delta=round(last - first, 6),
            marker=classify_trend(first=first, last=last, tolerance=tolerances[key]),
        )

    return {
        "schema_version": "1",
        "history_points": len(history),
        "latest": latest,
        "trends": {
            key: {
                "first": trend.first,
                "last": trend.last,
                "delta": trend.delta,
                "status": trend.marker,
            }
            for key, trend in metrics.items()
        },
        "history": history,
    }


def render_dashboard_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# CI Regression Trend Dashboard",
        "",
        f"- History points: {report.get('history_points', 0)}",
        f"- Latest timestamp: `{report.get('latest', {}).get('timestamp', 'unknown')}`",
        f"- Latest commit: `{report.get('latest', {}).get('commit', 'unknown')}`",
        "",
        "## Trend status",
        "",
    ]

    trends = report.get("trends", {})
    for metric in ("failure_rate", "p95_latency_ms", "expected_feature_unavailable"):
        item = trends.get(metric)
        if isinstance(item, dict):
            lines.append(
                f"- {metric}: {item.get('status')} (first={item.get('first')}, last={item.get('last')}, delta={item.get('delta')})"
            )

    lines.extend(["", "## Latest snapshot", ""])
    latest_metrics = report.get("latest", {}).get("metrics", {})
    lines.append(f"- failure_rate: {latest_metrics.get('failure_rate')}")
    lines.append(f"- p95_latency_ms: {latest_metrics.get('p95_latency_ms')}")
    lines.append(
        f"- expected_feature_unavailable: {latest_metrics.get('expected_feature_unavailable')}"
    )
    lines.append("")
    return "\n".join(lines)
