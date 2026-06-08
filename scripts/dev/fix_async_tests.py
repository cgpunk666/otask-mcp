#!/usr/bin/env python3
"""Ensure test functions using await are async def."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"


def fix_file(path: Path) -> bool:
    source = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False

    lines = source.splitlines(keepends=True)
    changed = False
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            has_await = any(isinstance(n, ast.Await) for n in ast.walk(node))
            if has_await:
                line_idx = node.lineno - 1
                line = lines[line_idx]
                if "async def" not in line:
                    lines[line_idx] = line.replace("def test_", "async def test_", 1)
                    changed = True

    if changed:
        path.write_text("".join(lines), encoding="utf-8")
    return changed


def main() -> int:
    count = 0
    for path in TESTS.rglob("test_*.py"):
        if fix_file(path):
            print(path.relative_to(ROOT))
            count += 1
    print(f"fixed {count} test files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
