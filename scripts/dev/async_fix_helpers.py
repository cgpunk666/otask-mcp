#!/usr/bin/env python3
"""Convert internal helpers to async and add await at call sites."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "otask_mcp"

HELPERS = [
    "fetch_task_subtasks",
    "resolve_task_identifier",
    "list_tasks_with_search_fallback",
    "resolve_project_id",
    "fetch_calendar_status_columns",
    "fetch_board_columns_for_task",
    "auto_discover_board_column_id",
    "load_workspace_tags",
    "load_task_for_tags",
    "update_task_tags",
    "resolve_deal_funnel_and_status",
    "_fetch_member_candidates",
    "resolve_member",
    "lookup_project_id_by_slug",
    "lookup_task_slug_by_id",
    "lookup_payment_slug_by_id",
    "_fetch_payment_object",
    "_resolve_payment_identifier",
    "_boards_from_project_sources",
    "_collect_crm_deals_by_prefix",
    "_collect_entities_by_prefix",
    "_delete_entity",
    "_visit",
    "resolve_requested_tag_ids",
]


def fix_text(text: str) -> str:
    for name in HELPERS:
        text = re.sub(rf"(?<![\w])def {name}\(", f"async def {name}(", text)
        text = re.sub(rf"(?<!\bawait )(?<!async def ){name}\(", f"await {name}(", text)
    text = re.sub(r"\bawait await ", "await ", text)
    text = re.sub(r"async def ", "async def ", text)
    return text


def main() -> int:
    changed = 0
    for path in SRC.rglob("*.py"):
        original = path.read_text(encoding="utf-8")
        updated = fix_text(original)
        if updated != original:
            path.write_text(updated, encoding="utf-8")
            print(path.relative_to(ROOT))
            changed += 1
    print(f"updated {changed} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
