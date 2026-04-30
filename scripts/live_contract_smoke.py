#!/usr/bin/env python3
"""Live contract smoke for oTask MCP wrappers.

Wave 2 policy:
- preflight capability probes by feature group
- classification: pass | expected_feature_unavailable | fail
- exit non-zero only on real regressions / policy violations
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from otask_mcp.server import (
    otask_kanban_list,
    otask_kanban_tags,
    otask_kanban_tasks,
    otask_projects_list,
    otask_user_get,
)

WS = os.getenv("OTASK_DEFAULT_WS_SLUG") or os.getenv("OTASK_WS_SLUG")

STATUS_PASS = "pass"
STATUS_EXPECTED_UNAVAILABLE = "expected_feature_unavailable"
STATUS_FAIL = "fail"

GROUP_REQUIRED = "required"
GROUP_FEATURE_GATED = "feature_gated"


def _call_user_get() -> dict[str, Any]:
    return otask_user_get()


def _call_projects_list() -> dict[str, Any]:
    return otask_projects_list(ws_slug=WS, per_page=3)


def _call_kanban_list() -> dict[str, Any]:
    return otask_kanban_list(ws_slug=WS)


def _call_kanban_tags() -> dict[str, Any]:
    return otask_kanban_tags(ws_slug=WS)


def _call_kanban_tasks() -> dict[str, Any]:
    return otask_kanban_tasks(ws_slug=WS)


CAPABILITY_MATRIX: list[dict[str, Any]] = [
    {
        "group": "core",
        "availability": GROUP_REQUIRED,
        "probe": ("otask_user_get", _call_user_get),
        "checks": [
            ("otask_user_get", _call_user_get),
            ("otask_projects_list", _call_projects_list),
        ],
    },
    {
        "group": "kanban",
        "availability": GROUP_FEATURE_GATED,
        "probe": ("otask_kanban_list", _call_kanban_list),
        "checks": [
            ("otask_kanban_list", _call_kanban_list),
            ("otask_kanban_tags", _call_kanban_tags),
            ("otask_kanban_tasks", _call_kanban_tasks),
        ],
    },
]


def _preflight_missing() -> list[str]:
    missing: list[str] = []
    if not (os.getenv("OTASK_USER") and os.getenv("OTASK_PASSWORD")):
        missing.append("OTASK_USER/OTASK_PASSWORD")
    if not WS:
        missing.append("OTASK_DEFAULT_WS_SLUG or OTASK_WS_SLUG")
    return missing


def _error_code(result: dict[str, Any]) -> str | None:
    return result.get("error_code") or (result.get("detail") or {}).get("error_code")


def _is_feature_unavailable(result: dict[str, Any]) -> bool:
    return _error_code(result) == "feature_unavailable" and result.get("status_code") == 404


def classify_check(name: str, result: dict[str, Any], availability: str) -> dict[str, Any]:
    ok = result.get("ok", False)
    if ok:
        return {"tool": name, "status": STATUS_PASS, "endpoint": result.get("endpoint")}

    code = _error_code(result)
    status_code = result.get("status_code")
    if availability == GROUP_FEATURE_GATED and code == "feature_unavailable" and status_code == 404:
        return {
            "tool": name,
            "status": STATUS_EXPECTED_UNAVAILABLE,
            "endpoint": result.get("endpoint"),
            "error_code": code,
        }

    return {
        "tool": name,
        "status": STATUS_FAIL,
        "endpoint": result.get("endpoint"),
        "error": result.get("error"),
        "error_code": code,
        "status_code": status_code,
    }


def classify_probe(group: str, availability: str, probe_name: str, result: dict[str, Any]) -> dict[str, Any]:
    if result.get("ok", False):
        return {
            "group": group,
            "probe": probe_name,
            "availability": availability,
            "status": STATUS_PASS,
            "signal": "available",
        }

    if availability == GROUP_FEATURE_GATED and _is_feature_unavailable(result):
        return {
            "group": group,
            "probe": probe_name,
            "availability": availability,
            "status": STATUS_EXPECTED_UNAVAILABLE,
            "signal": "feature_unavailable",
            "error_code": _error_code(result),
            "status_code": result.get("status_code"),
        }

    return {
        "group": group,
        "probe": probe_name,
        "availability": availability,
        "status": STATUS_FAIL,
        "signal": "probe_failed",
        "error": result.get("error"),
        "error_code": _error_code(result),
        "status_code": result.get("status_code"),
    }


def _preflight_capabilities() -> list[dict[str, Any]]:
    probe_results: list[dict[str, Any]] = []
    for group in CAPABILITY_MATRIX:
        probe_name, probe_fn = group["probe"]
        probe_raw = probe_fn()
        probe_results.append(classify_probe(group["group"], group["availability"], probe_name, probe_raw))
    return probe_results


def _evaluate_checks(preflight: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_group = {item["group"]: item for item in preflight}
    checks: list[dict[str, Any]] = []

    for group in CAPABILITY_MATRIX:
        group_name = group["group"]
        availability = group["availability"]
        preflight_status = by_group[group_name]["status"]

        for check_name, check_fn in group["checks"]:
            if preflight_status == STATUS_EXPECTED_UNAVAILABLE and availability == GROUP_FEATURE_GATED:
                checks.append(
                    {
                        "tool": check_name,
                        "group": group_name,
                        "status": STATUS_EXPECTED_UNAVAILABLE,
                        "reason": "group_feature_unavailable_preflight",
                    }
                )
                continue

            check_raw = check_fn()
            classified = classify_check(check_name, check_raw, availability)
            classified["group"] = group_name
            checks.append(classified)

    return checks


def _exit_code(preflight: list[dict[str, Any]], checks: list[dict[str, Any]]) -> int:
    any_fail = any(x["status"] == STATUS_FAIL for x in preflight + checks)
    return 1 if any_fail else 0


def _summarize(preflight: list[dict[str, Any]], checks: list[dict[str, Any]], exit_code: int) -> dict[str, Any]:
    all_items = preflight + checks
    return {
        "policy": {
            "classes": [STATUS_PASS, STATUS_EXPECTED_UNAVAILABLE, STATUS_FAIL],
            "fail_on": [STATUS_FAIL],
            "feature_gated_class": STATUS_EXPECTED_UNAVAILABLE,
        },
        "counts": {
            STATUS_PASS: sum(1 for x in all_items if x["status"] == STATUS_PASS),
            STATUS_EXPECTED_UNAVAILABLE: sum(
                1 for x in all_items if x["status"] == STATUS_EXPECTED_UNAVAILABLE
            ),
            STATUS_FAIL: sum(1 for x in all_items if x["status"] == STATUS_FAIL),
        },
        "preflight": preflight,
        "checks": checks,
        "exit_code": exit_code,
    }


def _print_human(summary: dict[str, Any]) -> None:
    counts = summary["counts"]
    print(
        "live_contract_smoke "
        f"pass={counts[STATUS_PASS]} "
        f"expected_feature_unavailable={counts[STATUS_EXPECTED_UNAVAILABLE]} "
        f"fail={counts[STATUS_FAIL]} "
        f"exit={summary['exit_code']}"
    )


def _write_report(path: str | None, report: dict[str, Any]) -> None:
    if not path:
        return
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--safe",
        action="store_true",
        help="Do not fail when required env vars are missing; emit a skipped preflight report instead.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional output path for deterministic JSON report artifact.",
    )
    args = parser.parse_args()

    missing = _preflight_missing()
    if missing:
        report = {
            "policy": {"classes": [STATUS_PASS, STATUS_EXPECTED_UNAVAILABLE, STATUS_FAIL]},
            "preflight": [
                {
                    "tool": "preflight",
                    "status": "skipped_preflight",
                    "missing": missing,
                }
            ],
            "checks": [],
            "counts": {STATUS_PASS: 0, STATUS_EXPECTED_UNAVAILABLE: 0, STATUS_FAIL: 0},
            "exit_code": 0 if args.safe else 2,
        }
        _print_human(report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        _write_report(args.output, report)
        return 0 if args.safe else 2

    preflight = _preflight_capabilities()
    checks = _evaluate_checks(preflight)
    exit_code = _exit_code(preflight, checks)
    report = _summarize(preflight, checks, exit_code)

    _print_human(report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    _write_report(args.output, report)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
