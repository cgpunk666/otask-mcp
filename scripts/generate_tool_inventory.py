#!/usr/bin/env python3
"""Generate deterministic tool inventory artifacts from server.py.

CI-friendly: runs without network, exits 0 on success, non-zero on error.

Writes (always):
- docs/tool-inventory.json  — machine-readable inventory
- docs/tool-inventory.md    — human-readable markdown

When --check is passed, compares generated markdown against the on-disk
file and exits non-zero if they differ (CI stale-check gate).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.tool_inventory import (
    build_inventory_from_server_path,
)

SERVER_PATH = ROOT / "src" / "otask_mcp" / "server.py"
REPORT_JSON_PATH = ROOT / "docs" / "tool-inventory.json"
REPORT_MD_PATH = ROOT / "docs" / "tool-inventory.md"


def _build_enhanced_inventory(server_path: Path) -> dict:
    """Build inventory and enrich with budget-aware summary sections."""
    report = build_inventory_from_server_path(server_path)

    # Add profile summary section
    profiles = report.get("profiles", {})

    # Budget reference — keep in sync with tests/test_budget.py
    try:
        from otask_mcp.server import _CONSOLIDATED_REPLACED

        replaced_count = len(_CONSOLIDATED_REPLACED)
        consolidated_exposed = profiles.get("consolidated", 0) - replaced_count
    except Exception:
        replaced_count = 0
        consolidated_exposed = profiles.get("consolidated", 0)

    report["budget"] = {
        "replaced_by_consolidated": replaced_count,
        "profiles": {
            "core+short": {
                "tools": profiles.get("core", 0),
                "note": "Core profile with OTASK_SHORT_DESCRIPTIONS=1. CI max 33 tools.",
            },
            "consolidated+short": {
                "tools": consolidated_exposed,
                "note": "Consolidated profile (minus replaced CRUD). CI max 222 tools.",
            },
        },
        "thresholds": {
            "core+short": {"max_tools": 33, "max_schema_chars": 28_000},
            "consolidated+short": {"max_tools": 222, "max_schema_chars": 100_000},
        },
    }

    return report


def _render_enhanced_markdown(report: dict) -> str:
    """Render inventory markdown with budget sections."""
    lines: list[str] = ["# oTask MCP Tool Inventory", ""]
    lines.append(
        "> Auto-generated. Run `python scripts/generate_tool_inventory.py` to refresh."
    )
    lines.append("")

    totals = report["totals"]
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Total tools (full profile): {totals['tools']}")
    cons_exposed = report.get("budget", {}).get("profiles", {}).get("consolidated+short", {}).get(
        "tools", report["profiles"].get("consolidated", "N/A")
    )
    lines.append(f"- Total tools (consolidated profile, exposed): {cons_exposed}")
    lines.append(f"- Domain buckets: {totals['domains']}")
    replaced = report.get("budget", {}).get("replaced_by_consolidated", 52)
    lines.append(
        f"- Consolidated action-tools: 9 (replacing {replaced} individual CRUD tools)"
    )
    lines.append("")

    lines.append("## Profile counts")
    lines.append("")
    for profile, count in report["profiles"].items():
        note = ""
        budget = report.get("budget", {}).get("thresholds", {}).get(f"{profile}+short")
        if budget:
            note = f" *(CI budget: ≤{budget['max_tools']} tools)*"
        lines.append(f"- {profile}: {count}{note}")
    lines.append("")

    lines.append("## Domain counts")
    lines.append("")
    for domain, count in report["domains"].items():
        lines.append(f"- {domain}: {count}")
    lines.append("")

    # Consolidated tools section
    lines.append("## Consolidated Tools (9)")
    lines.append("")
    lines.append(
        "These tools use an `action` parameter for dispatch. "
        "Available in both `full` and `consolidated` profiles."
    )
    lines.append("")

    consolidated_info = [
        ("otask_article", "5", "list, get, create, update, delete",
         "otask_articles_list, otask_article_get, otask_article_create, otask_article_update, otask_article_delete"),
        ("otask_storage", "6", "browse, create_folder, upload, download, rename, delete",
         "6 individual storage tools"),
        ("otask_tag", "4", "create, update, delete, change_position",
         "4 individual tag tools"),
        ("otask_payment", "9", "list, create, update, delete, analytics, export, summary, categories_list, category_create",
         "9 individual finance tools"),
        ("otask_member", "12", "list, get, info, resolve, invite, cancel_invite, accept, change_role, update, remove, destroy, export",
         "12 individual member tools"),
        ("otask_crm_company", "2", "list, create",
         "otask_crm_companies_list, otask_crm_company_create"),
        ("otask_crm_contact", "3", "list, create, update",
         "otask_crm_contacts_list, otask_crm_contact_create, otask_crm_contact_update"),
        ("otask_crm_deal", "5", "list, list_compact, get, create, update",
         "5 individual deal tools"),
        ("otask_crm_funnel", "8", "list, create, update, delete, status_list, status_create, status_update, status_delete",
         "8 individual funnel tools"),
    ]
    for name, action_count, actions, replaces in consolidated_info:
        lines.append(
            f"- `{name}` — actions: {actions} ({action_count})"
        )
        lines.append(f"  - Replaces: {replaces}")
    lines.append("")

    # Individual tools
    lines.append("## Individual Tools")
    lines.append("")
    for row in report.get("tools", []):
        profiles_str = ", ".join(row.get("profiles", [])) if row.get("profiles") else "-"
        lines.append(
            f"- `{row['name']}` — domain: `{row['domain']}`; profiles: `{profiles_str}`"
        )
    lines.append("")

    # Budget section
    lines.append("## CI Token Budget")
    lines.append("")
    lines.append(
        "Token budgets are enforced by `tests/test_budget.py`. "
        "The test fails if any profile exceeds its thresholds."
    )
    lines.append("")
    for profile, info in report.get("budget", {}).get("profiles", {}).items():
        lines.append(f"- **{profile}**: {info['tools']} tools")
        lines.append(f"  - {info['note']}")
    lines.append("")

    # Context optimization
    lines.append("## Context Optimization Options")
    lines.append("")
    lines.append("| Option | Effect | Savings |")
    lines.append("|--------|--------|---------|")
    lines.append(
        f"| `OTASK_TOOL_PROFILE=consolidated` | 9 action-tools replace {replaced} CRUD tools | ~32% |"
    )
    lines.append(
        "| `OTASK_SHORT_DESCRIPTIONS=1` | Truncate descriptions to first sentence | ~20% |"
    )
    lines.append(
        "| `OTASK_TOOL_DOMAINS=tasks,crm` | Load only specific domains | ~40% |"
    )
    lines.append("| All combined | Maximum optimization | up to ~60% |")
    lines.append("")

    return "\n".join(lines)


def main() -> int:
    check_mode = "--check" in sys.argv

    try:
        report = _build_enhanced_inventory(SERVER_PATH)
    except Exception as exc:
        print(f"ERROR: Failed to build inventory: {exc}", file=sys.stderr)
        return 1

    markdown = _render_enhanced_markdown(report)

    if check_mode:
        if not REPORT_MD_PATH.exists():
            print(
                f"ERROR: {REPORT_MD_PATH.relative_to(ROOT)} does not exist. "
                "Run without --check to generate it.",
                file=sys.stderr,
            )
            return 1
        existing = REPORT_MD_PATH.read_text(encoding="utf-8")
        if existing.strip() != markdown.strip():
            print(
                f"ERROR: {REPORT_MD_PATH.relative_to(ROOT)} is stale. "
                "Run `python scripts/generate_tool_inventory.py` to regenerate.",
                file=sys.stderr,
            )
            return 1
        print(f"OK: {REPORT_MD_PATH.relative_to(ROOT)} is up-to-date.")
        return 0

    # Write artifacts
    REPORT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON_PATH.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    REPORT_MD_PATH.write_text(markdown, encoding="utf-8")

    rel_json = REPORT_JSON_PATH.relative_to(ROOT)
    rel_md = REPORT_MD_PATH.relative_to(ROOT)
    print(f"Wrote {rel_json}")
    print(f"Wrote {rel_md}")
    print(f"Total tools: {report['totals']['tools']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
