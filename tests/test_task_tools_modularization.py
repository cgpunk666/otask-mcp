from __future__ import annotations

from otask_mcp import server


def test_task_tools_are_exported_on_server_module() -> None:
    assert callable(getattr(server, "otask_task_create", None))
    assert callable(getattr(server, "otask_tasks_list", None))


def test_task_tools_are_registered_in_mcp_registry() -> None:
    tool_names = set(server.mcp._tool_manager._tools.keys())
    assert "otask_task_create" in tool_names
    assert "otask_tasks_list" in tool_names
    assert "otask_kanban_list" in tool_names
