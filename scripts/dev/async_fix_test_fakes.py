#!/usr/bin/env python3
"""Convert test-local FakeClient.request/login to async."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"

HELPERS = [
    "resolve_deal_funnel_and_status",
    "resolve_member",
    "_fetch_member_candidates",
    "fetch_task_subtasks",
    "resolve_task_identifier",
    "list_tasks_with_search_fallback",
    "resolve_project_id",
    "auto_discover_board_column_id",
    "fetch_board_columns_for_task",
    "load_workspace_tags",
    "load_task_for_tags",
    "update_task_tags",
    "resolve_requested_tag_ids",
    "lookup_project_id_by_slug",
    "lookup_task_slug_by_id",
    "lookup_payment_slug_by_id",
    "invoke_registered_tool",
    "execute_otask_call",
]


def fix_file(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    original = text

    text = re.sub(r"(?<![\w])async def request\(", "async def request(", text)
    text = re.sub(r"(?<![\w])async def login\(", "async def login(", text)
    text = re.sub(r"(?<![\w])def request\(", "async def request(", text)
    text = re.sub(r"(?<![\w])def login\(", "async def login(", text)

    for name in HELPERS:
        text = re.sub(rf"(?<!\bawait )(?<!async def ){name}\(", f"await {name}(", text)

    text = re.sub(r"\bawait await ", "await ", text)

    if text != original:
        path.write_text(text, encoding="utf-8")
        return True
    return False


def main() -> int:
    count = 0
    for path in TESTS.rglob("*.py"):
        if fix_file(path):
            print(path.relative_to(ROOT))
            count += 1
    print(f"fixed {count} test files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
