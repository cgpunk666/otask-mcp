#!/usr/bin/env python3
"""Live contract smoke for oTask MCP wrappers.

Classifies expected feature-gated 404s separately from real failures.
"""

from __future__ import annotations

import json
import os

from otask_mcp.server import (
    otask_user_get,
    otask_projects_list,
    otask_kanban_list,
    otask_kanban_tags,
    otask_kanban_tasks,
)

WS = os.getenv("OTASK_DEFAULT_WS_SLUG") or os.getenv("OTASK_WS_SLUG")


def classify(name: str, result: dict) -> dict:
    ok = result.get("ok", False)
    if ok:
        return {"tool": name, "status": "ok", "endpoint": result.get("endpoint")}

    code = result.get("error_code") or (result.get("detail") or {}).get("error_code")
    status_code = result.get("status_code")
    if code == "feature_unavailable" and status_code == 404:
        return {
            "tool": name,
            "status": "expected_feature_unavailable",
            "endpoint": result.get("endpoint"),
            "error_code": code,
        }
    return {
        "tool": name,
        "status": "failed",
        "endpoint": result.get("endpoint"),
        "error": result.get("error"),
        "error_code": code,
        "status_code": status_code,
    }


def main() -> int:
    calls = [
        ("otask_user_get", lambda: otask_user_get()),
        ("otask_projects_list", lambda: otask_projects_list(ws_slug=WS, per_page=3)),
        ("otask_kanban_list", lambda: otask_kanban_list(ws_slug=WS)),
        ("otask_kanban_tags", lambda: otask_kanban_tags(ws_slug=WS)),
        ("otask_kanban_tasks", lambda: otask_kanban_tasks(ws_slug=WS)),
    ]

    report = [classify(name, fn()) for name, fn in calls]
    print(json.dumps(report, ensure_ascii=False, indent=2))

    hard_failures = [x for x in report if x["status"] == "failed"]
    return 1 if hard_failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
