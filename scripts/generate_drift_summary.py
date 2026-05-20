#!/usr/bin/env python3
"""Generate nightly drift summary for governance artifacts.

Produces:
- JSON machine report
- Markdown concise report

Exit code:
- 0: no threshold violations
- 1: one or more threshold violations detected
- 2: runtime error
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

ARTIFACTS = {
    "coverage": "docs/coverage-report.json",
    "observability": "docs/observability-report.json",
    "live_smoke": "docs/live-contract-smoke-report.json",
    "slo": "docs/slo-evaluation-report.json",
    "release_preflight": "docs/release-preflight-report.json",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def _read_artifacts(root: Path, baseline_dir: Path | None) -> dict[str, Any]:
    artifacts: dict[str, Any] = {}
    for name, rel in ARTIFACTS.items():
        current_path = root / rel
        item: dict[str, Any] = {
            "path": rel,
            "exists": current_path.exists(),
            "changed_vs_baseline": None,
            "current_sha256": None,
            "baseline_sha256": None,
        }

        if current_path.exists():
            item["current_sha256"] = _sha256(current_path)

        if baseline_dir is not None:
            baseline_path = baseline_dir / Path(rel).name
            if baseline_path.exists() and current_path.exists():
                item["baseline_sha256"] = _sha256(baseline_path)
                item["changed_vs_baseline"] = item["current_sha256"] != item["baseline_sha256"]
            elif baseline_path.exists() != current_path.exists():
                item["changed_vs_baseline"] = True

        artifacts[name] = item

    return artifacts


def _extract_metrics(root: Path) -> dict[str, Any]:
    metrics: dict[str, Any] = {}

    coverage = _load_json(root / ARTIFACTS["coverage"])
    totals = coverage.get("totals", {}) if isinstance(coverage.get("totals"), dict) else {}
    total_catalog = totals.get("total_catalog_endpoints")
    covered_typed = totals.get("covered_typed")
    tools_total = totals.get("total_tools")
    tools_typed = totals.get("tools_with_typed_endpoint_mapping")

    coverage_ratio = None
    if isinstance(covered_typed, int) and isinstance(total_catalog, int) and total_catalog > 0:
        coverage_ratio = covered_typed / total_catalog

    typed_coverage_ratio = None
    if isinstance(tools_typed, int) and isinstance(tools_total, int) and tools_total > 0:
        typed_coverage_ratio = tools_typed / tools_total

    metrics["coverage"] = {
        "coverage_ratio": coverage_ratio,
        "typed_coverage_ratio": typed_coverage_ratio,
        "endpoints_total": total_catalog,
        "uncovered": totals.get("uncovered"),
    }

    observability = _load_json(root / ARTIFACTS["observability"])
    latency = observability.get("latency", {}) if isinstance(observability.get("latency"), dict) else {}
    ob_totals = observability.get("totals", {}) if isinstance(observability.get("totals"), dict) else {}
    metrics["observability"] = {
        "events": ob_totals.get("events"),
        "failure": ob_totals.get("failure"),
        "p95_latency_ms": latency.get("p95_ms"),
    }

    smoke = _load_json(root / ARTIFACTS["live_smoke"])
    smoke_counts = smoke.get("counts", {}) if isinstance(smoke.get("counts"), dict) else {}
    metrics["live_smoke"] = {
        "pass": smoke_counts.get("pass"),
        "expected_feature_unavailable": smoke_counts.get("expected_feature_unavailable"),
        "fail": smoke_counts.get("fail"),
        "exit_code": smoke.get("exit_code"),
    }

    slo = _load_json(root / ARTIFACTS["slo"])
    metrics["slo"] = {
        "pass": slo.get("pass"),
        "exit_code": slo.get("exit_code"),
        "checks": slo.get("checks"),
    }

    preflight = _load_json(root / ARTIFACTS["release_preflight"])
    metrics["release_preflight"] = {
        "ok": preflight.get("ok"),
        "exit_code": preflight.get("exit_code"),
        "counts": preflight.get("counts"),
    }

    return metrics


def _find_violations(metrics: dict[str, Any]) -> list[str]:
    violations: list[str] = []

    slo = metrics.get("slo", {})
    if slo.get("pass") is not True:
        violations.append("SLO gate is failing")

    preflight = metrics.get("release_preflight", {})
    if preflight.get("ok") is not True:
        violations.append("Release preflight is failing")

    smoke = metrics.get("live_smoke", {})
    smoke_fail = smoke.get("fail")
    if isinstance(smoke_fail, int) and smoke_fail > 0:
        violations.append(f"Live smoke reported failures: {smoke_fail}")

    return violations


def _to_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# Nightly drift summary")
    lines.append("")
    lines.append(f"- generated_at: `{report['generated_at']}`")
    lines.append(f"- status: `{'PASS' if report['ok'] else 'FAIL'}`")
    lines.append("")

    lines.append("## Artifact drift")
    for name, info in report["artifacts"].items():
        changed = info.get("changed_vs_baseline")
        changed_label = "unknown"
        if changed is True:
            changed_label = "changed"
        elif changed is False:
            changed_label = "unchanged"
        lines.append(f"- {name}: exists={info['exists']}, drift={changed_label}")
    lines.append("")

    lines.append("## Key metrics")
    lines.append(f"- coverage_ratio: {report['metrics']['coverage'].get('coverage_ratio')}")
    lines.append(f"- typed_coverage_ratio: {report['metrics']['coverage'].get('typed_coverage_ratio')}")
    lines.append(f"- observability_p95_latency_ms: {report['metrics']['observability'].get('p95_latency_ms')}")
    lines.append(f"- slo_pass: {report['metrics']['slo'].get('pass')}")
    lines.append(f"- release_preflight_ok: {report['metrics']['release_preflight'].get('ok')}")
    lines.append("")

    lines.append("## Violations")
    if report["violations"]:
        for item in report["violations"]:
            lines.append(f"- {item}")
    else:
        lines.append("- none")

    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT), help="Repository root")
    parser.add_argument("--baseline-dir", default=None, help="Directory with baseline artifact JSON snapshots")
    parser.add_argument("--output-json", default=str(ROOT / "docs" / "nightly-drift-summary.json"))
    parser.add_argument("--output-md", default=str(ROOT / "docs" / "nightly-drift-summary.md"))
    args = parser.parse_args()

    root = Path(args.root).resolve()
    baseline_dir = Path(args.baseline_dir).resolve() if args.baseline_dir else None
    output_json = Path(args.output_json).resolve()
    output_md = Path(args.output_md).resolve()

    try:
        artifacts = _read_artifacts(root, baseline_dir)
        metrics = _extract_metrics(root)
        violations = _find_violations(metrics)

        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "ok": len(violations) == 0,
            "artifacts": artifacts,
            "metrics": metrics,
            "violations": violations,
        }

        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        output_md.write_text(_to_markdown(report), encoding="utf-8")

        print(f"nightly_drift {'PASS' if report['ok'] else 'FAIL'}")
        print(f"- json: {output_json}")
        print(f"- md: {output_md}")
        return 0 if report["ok"] else 1
    except Exception as exc:
        print(f"nightly_drift ERROR: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
