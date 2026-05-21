from __future__ import annotations

from otask_mcp import server


def test_project_tools_are_exported_on_server_module() -> None:
    assert callable(getattr(server, "otask_projects_list", None))
    assert callable(getattr(server, "otask_project_create", None))
    assert callable(getattr(server, "otask_board_create", None))
    assert callable(getattr(server, "otask_report_members", None))


def test_project_tools_are_registered_in_mcp_registry() -> None:
    tool_names = set(server.mcp._tool_manager._tools.keys())
    assert "otask_projects_list" in tool_names
    assert "otask_project_create" in tool_names
    assert "otask_board_create" in tool_names
    assert "otask_report_members" in tool_names
    assert "otask_project_notes" in tool_names
    assert "otask_projects_export" in tool_names
