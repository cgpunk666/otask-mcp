"""SLO policy evaluation against generated observability and live-smoke artifacts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SLOPolicy:
    max_failure_rate: float
    max_p95_latency_ms: int
    max_expected_feature_unavailable: int | None = None


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    actual: float | int | None
    threshold: float | int | None
    detail: str


def _coerce_float(value: Any, *, field_name: str) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    msg = f"Policy field '{field_name}' must be numeric"
    raise ValueError(msg)


def _coerce_int_or_none(value: Any, *, field_name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    msg = f"Policy field '{field_name}' must be an integer or null"
    raise ValueError(msg)


def load_policy(data: dict[str, Any]) -> SLOPolicy:
    """Parse and validate policy payload."""

    max_failure_rate = _coerce_float(data.get("max_failure_rate"), field_name="max_failure_rate")
    max_p95_latency_ms = _coerce_int_or_none(
        data.get("max_p95_latency_ms"), field_name="max_p95_latency_ms"
    )
    if max_p95_latency_ms is None:
        raise ValueError("Policy field 'max_p95_latency_ms' is required")

    max_expected_feature_unavailable = _coerce_int_or_none(
        data.get("max_expected_feature_unavailable"),
        field_name="max_expected_feature_unavailable",
    )

    if not 0 <= max_failure_rate <= 1:
        raise ValueError("Policy field 'max_failure_rate' must be in [0, 1]")
    if max_p95_latency_ms < 0:
        raise ValueError("Policy field 'max_p95_latency_ms' must be >= 0")
    if (
        max_expected_feature_unavailable is not None
        and max_expected_feature_unavailable < 0
    ):
        raise ValueError("Policy field 'max_expected_feature_unavailable' must be >= 0")

    return SLOPolicy(
        max_failure_rate=max_failure_rate,
        max_p95_latency_ms=max_p95_latency_ms,
        max_expected_feature_unavailable=max_expected_feature_unavailable,
    )


def _count_from_live_smoke(live_smoke: dict[str, Any], status: str) -> int:
    counts = live_smoke.get("counts")
    if isinstance(counts, dict):
        value = counts.get(status, 0)
        if isinstance(value, int) and value >= 0:
            return value
    return 0


def evaluate_slo(
    policy: SLOPolicy,
    observability_report: dict[str, Any],
    live_smoke_report: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate SLO policy and return a deterministic pass/fail report."""

    totals = observability_report.get("totals", {})
    latency = observability_report.get("latency", {})

    events = totals.get("events", 0)
    failures = totals.get("failure", 0)
    p95_ms = latency.get("p95_ms")

    if not isinstance(events, int) or events < 0:
        events = 0
    if not isinstance(failures, int) or failures < 0:
        failures = 0

    failure_rate = 1.0 if events == 0 else failures / events

    checks: list[CheckResult] = []
    checks.append(
        CheckResult(
            name="failure_rate",
            ok=failure_rate <= policy.max_failure_rate,
            actual=round(failure_rate, 6),
            threshold=policy.max_failure_rate,
            detail=f"failure={failures}, events={events}",
        )
    )

    p95_ok = isinstance(p95_ms, int) and p95_ms <= policy.max_p95_latency_ms
    checks.append(
        CheckResult(
            name="p95_latency_ms",
            ok=p95_ok,
            actual=p95_ms if isinstance(p95_ms, int) else None,
            threshold=policy.max_p95_latency_ms,
            detail="from observability-report.latency.p95_ms",
        )
    )

    expected_unavailable = _count_from_live_smoke(live_smoke_report, "expected_feature_unavailable")
    if policy.max_expected_feature_unavailable is not None:
        checks.append(
            CheckResult(
                name="expected_feature_unavailable",
                ok=expected_unavailable <= policy.max_expected_feature_unavailable,
                actual=expected_unavailable,
                threshold=policy.max_expected_feature_unavailable,
                detail="from live-contract-smoke-report.counts.expected_feature_unavailable",
            )
        )

    passed = all(check.ok for check in checks)
    return {
        "policy": {
            "max_failure_rate": policy.max_failure_rate,
            "max_p95_latency_ms": policy.max_p95_latency_ms,
            "max_expected_feature_unavailable": policy.max_expected_feature_unavailable,
        },
        "checks": [
            {
                "name": check.name,
                "ok": check.ok,
                "actual": check.actual,
                "threshold": check.threshold,
                "detail": check.detail,
            }
            for check in checks
        ],
        "pass": passed,
        "exit_code": 0 if passed else 1,
    }
