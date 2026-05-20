from __future__ import annotations

from otask_mcp.slo_policy import evaluate_slo, load_policy


def test_evaluate_slo_passes_at_threshold_edges() -> None:
    policy = load_policy(
        {
            "max_failure_rate": 0.25,
            "max_p95_latency_ms": 200,
            "max_expected_feature_unavailable": 2,
        }
    )
    observability = {
        "totals": {"events": 4, "failure": 1},
        "latency": {"p95_ms": 200},
    }
    live_smoke = {"counts": {"expected_feature_unavailable": 2}}

    result = evaluate_slo(policy, observability, live_smoke)

    assert result["pass"] is True
    assert result["exit_code"] == 0


def test_evaluate_slo_fails_on_missing_latency_sample() -> None:
    policy = load_policy(
        {
            "max_failure_rate": 0.5,
            "max_p95_latency_ms": 100,
            "max_expected_feature_unavailable": 5,
        }
    )
    observability = {
        "totals": {"events": 10, "failure": 2},
        "latency": {"p95_ms": None},
    }
    live_smoke = {"counts": {"expected_feature_unavailable": 0}}

    result = evaluate_slo(policy, observability, live_smoke)

    assert result["pass"] is False
    assert result["exit_code"] == 1
    checks = {item["name"]: item for item in result["checks"]}
    assert checks["p95_latency_ms"]["ok"] is False


def test_evaluate_slo_fails_when_no_events() -> None:
    policy = load_policy(
        {
            "max_failure_rate": 0.9,
            "max_p95_latency_ms": 1000,
        }
    )
    observability = {
        "totals": {"events": 0, "failure": 0},
        "latency": {"p95_ms": 20},
    }
    live_smoke = {"counts": {"expected_feature_unavailable": 0}}

    result = evaluate_slo(policy, observability, live_smoke)

    assert result["pass"] is False
    checks = {item["name"]: item for item in result["checks"]}
    assert checks["failure_rate"]["actual"] == 1.0


def test_load_policy_rejects_invalid_expected_unavailable() -> None:
    try:
        load_policy(
            {
                "max_failure_rate": 0.2,
                "max_p95_latency_ms": 300,
                "max_expected_feature_unavailable": -1,
            }
        )
    except ValueError as exc:
        assert "max_expected_feature_unavailable" in str(exc)
    else:
        raise AssertionError("Expected ValueError")
