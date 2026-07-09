"""Wave 0A — Verify no duplicate MCP registrations and canonical contracts.

RED phase: These tests SHOULD FAIL because crm.py and tasks_mutations.py
still register tools that are already registered by crm_tasks.py and tasks_list.py.
"""
from __future__ import annotations

import subprocess
import sys
from typing import Any

from otask_mcp import server

# ---------------------------------------------------------------------------
# Duplicate-tool registry tests
# ---------------------------------------------------------------------------

# The 10 tool names that appear in two modules each
DUPLICATE_TOOL_NAMES = [
    # task list (tasks_list.py canonical vs tasks_mutations.py duplicate)
    "otask_task_list_get",
    "otask_task_list_get_more",
    "otask_task_list_get_children",
    # CRM tasks (crm_tasks.py canonical vs crm.py duplicate)
    "otask_crm_tasks_list",
    "otask_crm_tasks_list_view",
    "otask_crm_task_get",
    "otask_crm_task_update",
    "otask_crm_task_duplicate",
    "otask_crm_task_delete",
    "otask_crm_tasks_bulk_delete",
]


def test_no_stderr_tool_already_exists_on_import() -> None:
    """Import otask_mcp in a clean subprocess and verify zero 'Tool already
    exists' warnings on stderr — proving no module attempts a duplicate
    registration."""
    src_dir = str(server.__file__.rsplit("/", 2)[0])  # src/
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                f"import sys; sys.path.insert(0, {src_dir!r}); "
                "from otask_mcp.server import mcp; "
                "tools = mcp._tool_manager.list_tools(); "
                "print(f'{len(tools)} tools registered')"
            ),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    # stderr must be clean — no "Tool already exists" logger warnings
    stderr_lower = result.stderr.lower()
    assert "tool already exists" not in stderr_lower, (
        f"Found 'Tool already exists' on stderr during subprocess import!\n"
        f"stderr:\n{result.stderr}\nstdout:\n{result.stdout}"
    )
    # stdout should contain the tool count
    assert "tools registered" in result.stdout, (
        f"Expected tool count in stdout, got:\nstdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )


def test_no_tool_already_exists_warnings() -> None:
    """The tool manager MUST NOT contain duplicate registrations for the
    10 formerly-overlapping tool names."""
    # Collect tool registration counts
    tm = server.mcp._tool_manager
    counts: dict[str, int] = {}
    for t in tm.list_tools():
        name = t.name
        counts[name] = counts.get(name, 0) + 1

    duplicates = [name for name in DUPLICATE_TOOL_NAMES if counts.get(name, 0) > 1]
    assert not duplicates, (
        f"Duplicate tool registrations still exist: {duplicates}. "
        f"Remove the old @mcp_server.tool definitions from crm.py and "
        f"tasks_mutations.py so only the canonical modules (crm_tasks.py, "
        f"tasks_list.py) register these tools."
    )


def test_each_duplicate_name_registered_exactly_once() -> None:
    """Each of the formerly-duplicate 10 tool names must appear in the
    FastMCP tool manager registry at least once."""
    tm = server.mcp._tool_manager
    registered_names = {t.name for t in tm.list_tools()}
    missing = [n for n in DUPLICATE_TOOL_NAMES if n not in registered_names]
    assert not missing, (
        f"Tool names missing from registry after fix: {missing}"
    )


def test_each_name_is_server_attr() -> None:
    """Each of the 10 tool names must appear as a server-level callable."""
    missing = [n for n in DUPLICATE_TOOL_NAMES if not hasattr(server, n)]
    assert not missing, (
        f"Tool names missing from server module: {missing}"
    )
    for name in DUPLICATE_TOOL_NAMES:
        assert callable(getattr(server, name)), (
            f"{name} is not callable on server module"
        )


# ---------------------------------------------------------------------------
# Canonical CRM bulk delete contract
# ---------------------------------------------------------------------------

async def test_canonical_crm_tasks_bulk_delete_accepts_task_ids(
    fake_setup: dict[str, Any],
) -> None:
    """The canonical ``otask_crm_tasks_bulk_delete`` must accept ``task_ids``
    as its primary parameter (backward-compatible) and send ``{"lists": [...]}``
    in the DELETE body."""
    result = await server.otask_crm_tasks_bulk_delete(task_ids=[10, 20])

    assert result["ok"] is True
    from tests.conftest_tools import last_request
    req = last_request(fake_setup)
    assert req["method"] == "DELETE"
    assert req["path"].endswith("/crm/tasks")
    assert req["json"] == {"lists": [10, 20]}


# ---------------------------------------------------------------------------
# Canonical CRM tasks list route matches implementation
# ---------------------------------------------------------------------------

async def test_canonical_crm_tasks_list_accepts_funnel_id(
    fake_setup: dict[str, Any],
) -> None:
    """The canonical ``otask_crm_tasks_list`` must accept ``funnel_id`` and
    route to ``POST /crm/tasks`` with the funnel_id in the body."""
    result = await server.otask_crm_tasks_list(funnel_id=5)

    assert result["ok"] is True
    from tests.conftest_tools import last_request
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert "crm/tasks" in req["path"]
    assert req.get("json", {}).get("funnel_id") == 5
