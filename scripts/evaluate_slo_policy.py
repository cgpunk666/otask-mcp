#!/usr/bin/env python3
"""Evaluate SLO policy against generated CI artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.slo_policy import evaluate_slo, load_policy  # noqa: E402

DEFAULT_POLICY = ROOT / "config" / "slo-policy.json"
DEFAULT_OBSERVABILITY = ROOT / "docs" / "observability-report.json"
DEFAULT_LIVE_SMOKE = ROOT / "docs" / "live-contract-smoke-report.json"
DEFAULT_OUTPUT = ROOT / "docs" / "slo-evaluation-report.json"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", default=str(DEFAULT_POLICY))
    parser.add_argument("--observability", default=str(DEFAULT_OBSERVABILITY))
    parser.add_argument("--live-smoke", default=str(DEFAULT_LIVE_SMOKE))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    return parser.parse_args()


def _load_json(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return payload


def main() -> None:
    args = _parse_args()
    policy_path = Path(args.policy).resolve()
    observability_path = Path(args.observability).resolve()
    live_smoke_path = Path(args.live_smoke).resolve()
    output_path = Path(args.output).resolve()

    try:
        policy_data = _load_json(policy_path)
        observability_data = _load_json(observability_path)
        live_smoke_data = _load_json(live_smoke_path)

        policy = load_policy(policy_data)
        report = evaluate_slo(policy, observability_data, live_smoke_data)
    except Exception as exc:  # deterministic single failure mode for CI
        print(f"SLO evaluation failed to run: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    status = "PASS" if report["pass"] else "FAIL"
    print(f"SLO {status} (exit_code={report['exit_code']})")
    for check in report["checks"]:
        marker = "ok" if check["ok"] else "violation"
        print(
            f"- {check['name']}: {marker}; actual={check['actual']} threshold={check['threshold']}"
        )

    raise SystemExit(int(report["exit_code"]))


if __name__ == "__main__":
    main()
