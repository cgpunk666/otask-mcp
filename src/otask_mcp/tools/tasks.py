"""Task-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..context import ToolContext
from ._tasks_helpers import TaskToolsShared
from .post160_gaps import register_post160_task_tools
from .tasks_columns import register_tasks_columns_tools
from .tasks_kanban import register_tasks_kanban_tools
from .tasks_list import register_tasks_list_tools
from .tasks_mutations import register_tasks_mutations_tools
from .tasks_timers_files import register_tasks_timers_files_tools
from .tasks_workspace import register_tasks_workspace_tools


def register_task_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register task-domain tools on the provided FastMCP instance."""

    shared = TaskToolsShared(ctx=ctx)
    exported: dict[str, Any] = {}
    for register in (
        register_tasks_list_tools,
        register_tasks_workspace_tools,
        register_tasks_mutations_tools,
        register_tasks_timers_files_tools,
        register_tasks_columns_tools,
        register_tasks_kanban_tools,
        register_post160_task_tools,
    ):
        exported.update(register(mcp_server, shared=shared))
    return exported
