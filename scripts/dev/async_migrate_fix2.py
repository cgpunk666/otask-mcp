#!/usr/bin/env python3
"""Second-pass fixes for async migration."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fix_file(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    original = text

    text = text.replace("pag_result, pag_err = _paginate_all(", "pag_result, pag_err = await _paginate_all(")
    text = text.replace("return _execute_otask_call(", "return await _execute_otask_call(")
    text = text.replace("result = tool(**args)", "result = await tool(**args)")
    text = text.replace("result = tool(**kwargs)", "result = await tool(**kwargs)")
    text = re.sub(
        r"(\s+)result = (tool|fn|func)\(\*\*args\)",
        r"\1result = await \2(**args)",
        text,
    )

    if path.parts[-2:] == ("tests", "conftest_tools.py") or path.name == "conftest_tools.py":
        pass

    if text != original:
        path.write_text(text, encoding="utf-8")
        return True
    return False


def main() -> int:
    changed = 0
    for path in list((ROOT / "src").rglob("*.py")) + list((ROOT / "tests").rglob("*.py")):
        if fix_file(path):
            print(path.relative_to(ROOT))
            changed += 1
    print(f"fixed {changed} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
