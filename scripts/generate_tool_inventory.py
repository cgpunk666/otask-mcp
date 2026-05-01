#!/usr/bin/env python3
"""Generate deterministic tool inventory artifacts from server.py.

Writes:
- docs/tool-inventory.json
- docs/tool-inventory.md
"""

from __future__ import annotations

import json
from pathlib import Path

from otask_mcp.tool_inventory import build_inventory_from_server_path, render_inventory_markdown

ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = ROOT / "src" / "otask_mcp" / "server.py"
REPORT_JSON_PATH = ROOT / "docs" / "tool-inventory.json"
REPORT_MD_PATH = ROOT / "docs" / "tool-inventory.md"


def main() -> int:
    report = build_inventory_from_server_path(SERVER_PATH)

    REPORT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    REPORT_MD_PATH.write_text(render_inventory_markdown(report), encoding="utf-8")

    print(f"Wrote {REPORT_JSON_PATH.relative_to(ROOT)}")
    print(f"Wrote {REPORT_MD_PATH.relative_to(ROOT)}")
    print(f"Total tools: {report['totals']['tools']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
