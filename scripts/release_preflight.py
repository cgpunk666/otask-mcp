#!/usr/bin/env python3
"""Release governance preflight for local and CI usage."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.release_governance import (  # noqa: E402
    PreflightConfig,
    render_human_summary,
    run_release_preflight,
    write_summary,
)

DEFAULT_OUTPUT = ROOT / "docs" / "release-preflight-report.json"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-version", default=None, help="Expected release version (defaults to pyproject version).")
    parser.add_argument(
        "--max-artifact-age-hours",
        type=int,
        default=72,
        help="Fail if required artifact is older than this many hours.",
    )
    parser.add_argument(
        "--allow-dirty-git",
        action="store_true",
        help="Do not fail preflight for dirty working tree (still reported with guidance).",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        help="Where to write machine-readable summary JSON.",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    config = PreflightConfig(
        root=ROOT,
        release_version=args.release_version,
        max_artifact_age_hours=args.max_artifact_age_hours,
        fail_on_dirty_git=not args.allow_dirty_git,
    )

    try:
        summary = run_release_preflight(config)
    except Exception as exc:
        print(f"release-preflight ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    write_summary(Path(args.output).resolve(), summary)
    print(render_human_summary(summary))
    raise SystemExit(int(summary["exit_code"]))


if __name__ == "__main__":
    main()
