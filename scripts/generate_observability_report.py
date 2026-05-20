#!/usr/bin/env python3
"""Generate observability metrics report from structured oTask MCP event logs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.observability_metrics import (  # noqa: E402
    aggregate_observability_metrics,
    load_structured_events,
    render_metrics_markdown,
)

DEFAULT_INPUT = ROOT / "docs" / "observability-events.sample.jsonl"
DEFAULT_JSON_OUTPUT = ROOT / "docs" / "observability-report.json"
DEFAULT_MD_OUTPUT = ROOT / "docs" / "observability-report.md"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        nargs="+",
        default=[str(DEFAULT_INPUT)],
        help="One or more log files containing structured JSON event lines.",
    )
    parser.add_argument("--json-output", default=str(DEFAULT_JSON_OUTPUT))
    parser.add_argument("--md-output", default=str(DEFAULT_MD_OUTPUT))
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    input_paths = [Path(item).resolve() for item in args.input]

    events = load_structured_events(input_paths)
    report = aggregate_observability_metrics(events)
    report["meta"] = {
        "inputs": [str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path) for path in input_paths],
    }

    json_output = Path(args.json_output).resolve()
    md_output = Path(args.md_output).resolve()
    json_output.parent.mkdir(parents=True, exist_ok=True)
    md_output.parent.mkdir(parents=True, exist_ok=True)

    json_output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_output.write_text(render_metrics_markdown(report) + "\n", encoding="utf-8")

    print(f"Wrote {json_output.relative_to(ROOT)}")
    print(f"Wrote {md_output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
