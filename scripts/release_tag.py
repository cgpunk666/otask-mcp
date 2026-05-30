#!/usr/bin/env python3
"""Validate version/tag consistency and optionally create release tag."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.release_tagging import (
    TaggingConfig,
    render_human_summary,
    run_release_tagging,
)

DEFAULT_OUTPUT = ROOT / "docs" / "release-tag-report.json"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", default=None, help="Release tag name. Defaults to v<project.version>.")
    parser.add_argument("--apply", action="store_true", help="Create tag when checks pass (default is safe dry-run).")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="Path for machine-readable JSON report.")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    config = TaggingConfig(root=ROOT, tag=args.tag, apply=args.apply, output_path=Path(args.output).resolve())

    try:
        summary = run_release_tagging(config)
    except Exception as exc:
        print(f"release-tagging ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    print(render_human_summary(summary))
    raise SystemExit(int(summary["exit_code"]))


if __name__ == "__main__":
    main()
