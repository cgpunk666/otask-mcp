from __future__ import annotations

from otask_mcp.regression_trends import classify_trend, compute_trends


def test_classify_trend_improving_stable_regressing() -> None:
    assert classify_trend(first=0.20, last=0.10, tolerance=0.0) == "improving"
    assert classify_trend(first=0.20, last=0.202, tolerance=0.01) == "stable"
    assert classify_trend(first=120, last=180, tolerance=10) == "regressing"


def test_compute_trends_uses_first_and_last_points() -> None:
    history = [
        {
            "timestamp": "2026-05-20T00:00:00Z",
            "commit": "a1",
            "metrics": {
                "failure_rate": 0.2,
                "p95_latency_ms": 300,
                "expected_feature_unavailable": 2,
            },
        },
        {
            "timestamp": "2026-05-21T00:00:00Z",
            "commit": "a2",
            "metrics": {
                "failure_rate": 0.1,
                "p95_latency_ms": 240,
                "expected_feature_unavailable": 0,
            },
        },
    ]

    report = compute_trends(history)

    assert report["history_points"] == 2
    assert report["latest"]["commit"] == "a2"
    assert report["trends"]["failure_rate"]["status"] == "improving"
    assert report["trends"]["p95_latency_ms"]["status"] == "improving"
    assert report["trends"]["expected_feature_unavailable"]["status"] == "improving"
