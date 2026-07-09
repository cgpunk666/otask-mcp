#!/usr/bin/env python3
"""Build drift-summary.json artifact for the nightly drift workflow.

Reads the generated docs/coverage-matrix.md and the tool registry,
produces a structured drift summary JSON.

Usage:
    DRIFT_DETECTED=true python scripts/build_drift_summary.py
    # Writes artifacts/drift-summary.json
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
MATRIX_PATH = ROOT / "docs" / "coverage-matrix.md"
SRC = ROOT / "src"


def _extract_coverage_pct() -> str:
    if not MATRIX_PATH.exists():
        return "unknown"
    for line in MATRIX_PATH.read_text(encoding="utf-8").splitlines():
        if "Mapped to MCP tools" in line:
            try:
                # Format: "**: **225** (**93.0%**)"
                pct = line.split("%")[0].rsplit("**", 1)[-1].rsplit("(", 1)[-1]
                return pct
            except (IndexError, ValueError):
                return "unknown"
    return "unknown"


def _count_tools() -> int:
    try:
        if str(SRC) not in sys.path:
            sys.path.insert(0, str(SRC))
        from otask_mcp.server import _FULL_TOOL_REGISTRY  # type: ignore[import-untyped]

        return len(_FULL_TOOL_REGISTRY)
    except Exception:
        return 0


def main() -> int:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)

    drift_detected = os.environ.get("DRIFT_DETECTED", "false")

    summary: dict[str, object] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "catalog_tool_coverage_pct": _extract_coverage_pct(),
        "tool_count": _count_tools(),
        "drift_detected": drift_detected,
        "status": "completed",
    }

    out_path = ARTIFACTS / "drift-summary.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
