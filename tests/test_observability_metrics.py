from __future__ import annotations

from pathlib import Path

from otask_mcp.observability_metrics import (
    aggregate_observability_metrics,
    compute_latency_percentiles,
    load_structured_events,
)


def test_compute_latency_percentiles_nearest_rank() -> None:
    values = [10, 20, 30, 40, 50]
    percentiles = compute_latency_percentiles(values)
    assert percentiles == {"p50_ms": 30, "p95_ms": 50, "p99_ms": 50}


def test_aggregate_observability_metrics_counts_and_latency() -> None:
    events = [
        {
            "event": "otask.api.request",
            "tool_name": "otask_teams_list",
            "status": "ok",
            "duration_ms": 10,
            "error_code": None,
        },
        {
            "event": "otask.api.request",
            "tool_name": "otask_task_get",
            "status": "error",
            "duration_ms": 120,
            "error_code": "not_found",
        },
        {
            "event": "otask.api.request",
            "tool_name": "otask_task_get",
            "status": "error",
            "duration_ms": 60,
            "error_code": "rate_limited",
        },
    ]

    report = aggregate_observability_metrics(events)

    assert report["totals"] == {"events": 3, "tools": 3, "success": 1, "failure": 2}
    assert report["counts"]["by_tool"] == {"otask_task_get": 2, "otask_teams_list": 1}
    assert report["counts"]["by_error_code"] == {"not_found": 1, "rate_limited": 1}
    assert report["latency"] == {
        "samples": 3,
        "min_ms": 10,
        "max_ms": 120,
        "p50_ms": 60,
        "p95_ms": 120,
        "p99_ms": 120,
    }


def test_load_structured_events_accepts_prefixed_logger_lines(tmp_path: Path) -> None:
    path = tmp_path / "events.log"
    path.write_text(
        '\n'.join(
            [
                'INFO otask_mcp: {"event":"otask.api.request","tool_name":"otask_teams_list","status":"ok","duration_ms":12}',
                '{"event":"otask.api.request","tool_name":"otask_task_get","status":"error","duration_ms":30,"error_code":"not_found"}',
                'not-json',
            ]
        )
        + '\n',
        encoding="utf-8",
    )

    events = load_structured_events([path])
    assert len(events) == 2
    assert events[0]["tool_name"] == "otask_teams_list"
    assert events[1]["error_code"] == "not_found"
