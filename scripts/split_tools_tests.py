"""Split test_tools_write.py and test_tools_read.py into domain modules (WP3)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"

WRITE_HEADER = '''\
from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig

from tests.conftest_tools import FakeClient, last_request

'''

READ_HEADER = '''\
from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig

from tests.conftest_tools import last_request

'''

WRITE_SPLITS: list[tuple[str, list[tuple[int, int]]]] = [
    ("test_write_tasks.py", [(63, 476), (1688, 1831), (2599, 2876)]),
    ("test_write_finance.py", [(477, 671), (857, 884)]),
    ("test_write_storage.py", [(672, 856)]),
    ("test_write_crm.py", [(885, 1126), (1211, 1238), (1265, 1300), (2158, 2326)]),
    ("test_write_clients.py", [(1127, 1209), (1239, 1264)]),
    ("test_write_reports_kb.py", [(1301, 1548)]),
    ("test_write_team.py", [(1549, 1687)]),
    ("test_write_projects.py", [(1833, 2157)]),
    ("test_write_meta.py", [(2327, 2598)]),
]

READ_SPLITS: list[tuple[str, list[tuple[int, int]]]] = [
    ("test_read_auth.py", [(71, 192)]),
    ("test_read_projects.py", [(194, 351), (1246, 1417), (2070, 2175)]),
    ("test_read_tasks.py", [(353, 870)]),
    ("test_read_crm.py", [(871, 1244), (1621, 1639)]),
    ("test_read_finance.py", [(1418, 1516)]),
    ("test_read_storage.py", [(1517, 1620)]),
    ("test_read_clients.py", [(1640, 1698)]),
    ("test_read_knowledge_base.py", [(1699, 1766), (2319, 2357)]),
    ("test_read_team.py", [(1767, 1921)]),
    ("test_read_task_meta.py", [(1922, 2067), (2176, 2317), (2360, 2653)]),
    ("test_read_workspace.py", [(2655, 2865)]),
]


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines(keepends=True)


def _extract_ranges(lines: list[str], ranges: list[tuple[int, int]]) -> str:
    chunks: list[str] = []
    for start, end in ranges:
        chunks.append("".join(lines[start - 1 : end]))
    return "".join(chunks)


def _write_split(source: Path, splits: list[tuple[str, list[tuple[int, int]]]], header: str) -> None:
    lines = _read_lines(source)
    for filename, ranges in splits:
        body = _extract_ranges(lines, ranges)
        (TESTS / filename).write_text(header + body, encoding="utf-8")


def main() -> None:
    write_src = TESTS / "test_tools_write.py"
    read_src = TESTS / "test_tools_read.py"
    _write_split(write_src, WRITE_SPLITS, WRITE_HEADER)
    _write_split(read_src, READ_SPLITS, READ_HEADER)
    write_src.unlink()
    read_src.unlink()


if __name__ == "__main__":
    main()
