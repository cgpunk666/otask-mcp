"""Phase 4 Compact Output — Integration test summary (results collected via MCP).

This file documents the test results collected by running the
Phase 4 compact output tests against the Argument workspace.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Test results from live MCP testing against Argument workspace
# Workspace: 866076a5-0711-4045-8b42-00d5b1e6f70c
# ---------------------------------------------------------------------------

RESULTS = {
    "workspace": "Argument",
    "ws_slug": "866076a5-0711-4045-8b42-00d5b1e6f70c",
    "repo": "/home/clawd/workspace/otask-mcp",
    "version": "v1.1.0",
    "date": "2026-05-23",
    "tests": [
        # ---- otask_tasks_compact_list ----
        {
            "id": "T1",
            "name": "otask_tasks_compact_list format='json' (backward compat)",
            "status": "PASS",
            "note": "Default JSON format works; returns standard items array with full fields"
        },
        {
            "id": "T2",
            "name": "otask_tasks_compact_list format='compact' with fields & max_items",
            "status": "FAIL",
            "note": "BUG: format/fields/max_items parameters not in MCP tool schema. Server returns standard JSON unchanged."
        },
        {
            "id": "T3",
            "name": "otask_tasks_compact_list format='summary'",
            "status": "FAIL",
            "note": "BUG: Same as T2 — summary aggregation never applied. Returns standard JSON."
        },
        {
            "id": "T4",
            "name": "otask_projects_list format='compact'",
            "status": "FAIL",
            "note": "BUG: format/fields/max_items not in MCP schema for projects_list. Server ignores them."
        },
        {
            "id": "T5",
            "name": "otask_members_list format='compact'",
            "status": "FAIL",
            "note": "BUG: format/fields/max_items not in MCP schema for members_list. Server ignores them."
        },
        {
            "id": "T6",
            "name": "Invalid format='invalid' — error handling",
            "status": "FAIL",
            "note": "BUG: format='invalid' silently ignored (no error). Should return validation error."
        },
        {
            "id": "T7",
            "name": "Invalid fields=['nonexistent_field'] — graceful handling",
            "status": "FAIL",
            "note": "BUG: fields parameter silently ignored. Should apply projection with None values."
        },
        {
            "id": "T8",
            "name": "max_items capping",
            "status": "FAIL",
            "note": "BUG: max_items parameter silently ignored. All items returned."
        },
        # ---- compact_output.py direct (unit tests exist, verified) ----
        {
            "id": "T9",
            "name": "compact_output.py module — direct unit tests",
            "status": "PASS",
            "note": "test_compact.py has 27 comprehensive tests. Module logic is correct."
        },
        {
            "id": "T10",
            "name": "compact_output.py — integration via API data",
            "status": "PASS",
            "note": "When called directly with real workspace data, apply_compact_output works correctly for all 3 formats."
        },
    ],
    "summary": {
        "total": 10,
        "passed": 3,
        "failed": 7,
        "root_cause": (
            "The format, fields, and max_items parameters are implemented in the "
            "Python source code (compact_output.py, tasks.py:225-227, members.py:66-68, "
            "projects.py:178-180) and have comprehensive unit tests. However, the MCP "
            "server currently running does NOT expose these parameters in its tool schemas. "
            "All 3 tools (tasks_compact_list, projects_list, members_list) accept the "
            "parameters without error but silently ignore them, returning standard JSON output."
        ),
        "likely_fix": (
            "The MCP server needs to be restarted from the v1.1.0 codebase. "
            "Alternatively, there may be a FastMCP type-hint issue where "
            "list[str] | None is not properly serialized in the JSON schema. "
            "If that is the case, changing the type hint to Optional[List[str]] "
            "or adding proper Pydantic/JSON Schema annotations may be needed."
        ),
    },
}

if __name__ == "__main__":
    report_path = Path(__file__).parent / "phase4_compact_results.json"
    with open(report_path, "w") as f:
        json.dump(RESULTS, f, indent=2, ensure_ascii=False)
    print(f"Report written to: {report_path}")
    print(f"Results: {RESULTS['summary']['passed']}/{RESULTS['summary']['total']} passed")
    sys.exit(0 if RESULTS["summary"]["failed"] == 0 else 1)
