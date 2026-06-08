#!/usr/bin/env python3
"""Bulk async migration helpers for oTask MCP v1.6.0."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_TOOLS = ROOT / "src" / "otask_mcp" / "tools"
TESTS = ROOT / "tests"

AWAIT_PATTERNS = [
    (re.compile(r"(?<![.\w])client\.request\("), "await client.request("),
    (re.compile(r"(?<![.\w])_do_request\("), "await _do_request("),
    (re.compile(r"(?<![.\w])paginate_all\("), "await paginate_all("),
    (re.compile(r"(?<![.\w])_post_json\("), "await _post_json("),
    (re.compile(r"(?<![.\w])lookup_project_id_by_slug\("), "await lookup_project_id_by_slug("),
    (re.compile(r"(?<![.\w])lookup_task_slug_by_id\("), "await lookup_task_slug_by_id("),
    (re.compile(r"(?<![.\w])lookup_payment_slug_by_id\("), "await lookup_payment_slug_by_id("),
    (re.compile(r"(?<![.\w])execute_otask_call\("), "await execute_otask_call("),
    (re.compile(r"(?<![.\w])fetch_destructive_preview\("), "await fetch_destructive_preview("),
    (re.compile(r"(?<![.\w])client\.login\("), "await client.login("),
    (re.compile(r"(?<![.\w])tool_fn\("), "await tool_fn("),
    (re.compile(r"(?<![.\w])tool_func\("), "await tool_func("),
    (re.compile(r"(?<![.\w])handler\("), "await handler("),
]

DOUBLE_AWAIT = re.compile(r"\bawait await ")


def _convert_tool_defs(content: str) -> str:
    """Convert nested tool function defs inside register_* to async def."""

    lines = content.splitlines(keepends=True)
    out: list[str] = []
    in_register = False
    register_depth = 0

    for line in lines:
        stripped = line.lstrip()
        if "def register_" in line and stripped.startswith("def "):
            in_register = True
            register_depth = 0

        if in_register:
            register_depth += line.count("    def ") - line.count("    async def ")
            # Tool handlers: 4-space indent def otask_
            if re.match(r"    def otask_", line) and "async def" not in line:
                line = line.replace("    def otask_", "    async def otask_", 1)
            elif re.match(r"        def otask_", line) and "async def" not in line:
                line = line.replace("        def otask_", "        async def otask_", 1)
            # Inner helpers that call client
            elif re.match(r"    def _", line) and "async def" not in line:
                # Only convert if file uses client.request in that function block — conservative: skip
                pass

        out.append(line)

    return "".join(out)


def _apply_awaits(content: str) -> str:
    for pattern, repl in AWAIT_PATTERNS:
        content = pattern.sub(repl, content)
    content = DOUBLE_AWAIT.sub("await ", content)
    # Fix already-async definitions getting double-await on def line (shouldn't happen)
    content = content.replace("async def", "async def")
    return content


def migrate_source_file(path: Path) -> bool:
    original = path.read_text(encoding="utf-8")
    updated = _convert_tool_defs(original)
    updated = _apply_awaits(updated)
    if updated != original:
        path.write_text(updated, encoding="utf-8")
        return True
    return False


def migrate_test_file(path: Path) -> bool:
    original = path.read_text(encoding="utf-8")
    updated = original

    # server.otask_* calls → await server.otask_*
    updated = re.sub(
        r"(?<!\bawait )(?<!async def )(?<!async with )server\.(otask_[a-z0-9_]+)\(",
        r"await server.\1(",
        updated,
    )
    updated = DOUBLE_AWAIT.sub("await ", updated)

    # Fix test functions that now use await — add async to def test_
    lines = updated.splitlines(keepends=True)
    new_lines: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if re.match(r"def test_", line) and "async def" not in line:
            # peek ahead for await in function body (until next def at same indent)
            body = []
            j = i + 1
            while j < len(lines):
                if re.match(r"def test_", lines[j]) or re.match(r"class ", lines[j]):
                    break
                body.append(lines[j])
                j += 1
            if any("await " in b for b in body):
                line = line.replace("def test_", "async def test_", 1)
        new_lines.append(line)
        i += 1
    updated = "".join(new_lines)

    # Direct tool imports
    for pattern, repl in [
        (re.compile(r"(?<![.\w])otask_[a-z0-9_]+\("), None),  # skip — too broad
    ]:
        pass

    if updated != original:
        path.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> int:
    changed = 0
    targets = list(SRC_TOOLS.rglob("*.py"))
    targets += [
        ROOT / "src" / "otask_mcp" / "server_core.py",
        ROOT / "src" / "otask_mcp" / "server.py",
    ]
    for path in targets:
        if path.name == "__init__.py":
            continue
        if migrate_source_file(path):
            print(f"migrated src: {path.relative_to(ROOT)}")
            changed += 1

    for path in TESTS.rglob("test_*.py"):
        if migrate_test_file(path):
            print(f"migrated test: {path.relative_to(ROOT)}")
            changed += 1

    print(f"Done. {changed} files changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
