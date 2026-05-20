#!/usr/bin/env python3
"""Generate CI regression trend dashboard from artifact history."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.regression_trends import (  # noqa: E402
    append_history_entry,
    compute_trends,
    load_history,
    render_dashboard_markdown,
    snapshot_from_artifacts,
)

DEFAULT_HISTORY = ROOT / "docs" / "ci-regression-history.jsonl"
DEFAULT_OBSERVABILITY = ROOT / "docs" / "observability-report.json"
DEFAULT_LIVE_SMOKE = ROOT / "docs" / "live-contract-smoke-report.json"
DEFAULT_JSON_OUTPUT = ROOT / "docs" / "regression-trend-dashboard.json"
DEFAULT_MD_OUTPUT = ROOT / "docs" / "regression-trend-dashboard.md"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", default=str(DEFAULT_HISTORY))
    parser.add_argument("--observability", default=str(DEFAULT_OBSERVABILITY))
    parser.add_argument("--live-smoke", default=str(DEFAULT_LIVE_SMOKE))
    parser.add_argument("--json-output", default=str(DEFAULT_JSON_OUTPUT))
    parser.add_argument("--md-output", default=str(DEFAULT_MD_OUTPUT))
    parser.add_argument(
        "--seed-if-empty",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Seed history from current artifacts when history has no snapshots.",
    )
    return parser.parse_args()


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return payload


def _git_commit(root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception:
        return "unknown"
    return result.stdout.strip() or "unknown"


def main() -> None:
    args = _parse_args()
    history_path = Path(args.history).resolve()

    history = load_history(history_path)

    if not history and args.seed_if_empty:
        observability = _load_json(Path(args.observability).resolve())
        live_smoke = _load_json(Path(args.live_smoke).resolve())
        baseline = snapshot_from_artifacts(
            observability,
            live_smoke,
            commit=_git_commit(ROOT),
        )
        history = [baseline]
        if not history_path.is_dir():
            append_history_entry(history_path, baseline)

    report = compute_trends(history)
    report["meta"] = {
        "history_source": str(history_path.relative_to(ROOT)) if history_path.is_relative_to(ROOT) else str(history_path)
    }

    json_output = Path(args.json_output).resolve()
    md_output = Path(args.md_output).resolve()
    json_output.parent.mkdir(parents=True, exist_ok=True)
    md_output.parent.mkdir(parents=True, exist_ok=True)

    json_output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_output.write_text(render_dashboard_markdown(report) + "\n", encoding="utf-8")

    print(f"Wrote {json_output.relative_to(ROOT)}")
    print(f"Wrote {md_output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
