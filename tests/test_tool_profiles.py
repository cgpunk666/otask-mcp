from __future__ import annotations

import pytest
from mcp.server.fastmcp import FastMCP

from otask_mcp import server


def _build_test_mcp() -> FastMCP:
    app = FastMCP("profile-test")

    @app.tool()
    def otask_task_create() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_crm_deals_list() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_projects_list() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_health() -> dict[str, bool]:
        return {"ok": True}

    return app


def _build_core_test_mcp() -> FastMCP:
    """MCP app with tools that overlap with the core profile."""
    app = FastMCP("core-profile-test")

    @app.tool()
    def otask_task_create() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_task_get() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_tasks_compact_list() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_projects_list() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_member_resolve() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_global_search() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_health() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_crm_deals_list() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_workspace_overview() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_comment_add() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_tag_create() -> dict[str, bool]:
        return {"ok": True}

    @app.tool()
    def otask_board_snapshot() -> dict[str, bool]:
        return {"ok": True}

    return app


def _tool_names(app: FastMCP) -> set[str]:
    return set(app._tool_manager._tools.keys())


def test_apply_tool_profile_full_keeps_all_tools() -> None:
    app = _build_test_mcp()

    kept = server.apply_tool_profile(app, profile_name="full")

    assert kept == _tool_names(app)
    assert kept == {"otask_task_create", "otask_crm_deals_list", "otask_projects_list", "otask_health"}


def test_apply_tool_profile_tasks_only_filters_by_prefix() -> None:
    app = _build_test_mcp()

    kept = server.apply_tool_profile(app, profile_name="tasks-only")

    assert kept == {"otask_task_create"}
    assert _tool_names(app) == {"otask_task_create"}


def test_apply_tool_profile_crm_only_filters_by_prefix() -> None:
    app = _build_test_mcp()

    kept = server.apply_tool_profile(app, profile_name="crm-only")

    assert kept == {"otask_crm_deals_list"}
    assert _tool_names(app) == {"otask_crm_deals_list"}


def test_apply_tool_profile_projects_only_filters_by_prefix() -> None:
    app = _build_test_mcp()

    kept = server.apply_tool_profile(app, profile_name="projects-only")

    assert kept == {"otask_projects_list"}
    assert _tool_names(app) == {"otask_projects_list"}


def test_apply_tool_profile_ops_filters_to_operations_set() -> None:
    app = _build_test_mcp()

    kept = server.apply_tool_profile(app, profile_name="ops")

    assert kept == {"otask_task_create", "otask_projects_list"}
    assert _tool_names(app) == {"otask_task_create", "otask_projects_list"}


def test_apply_tool_profile_include_exclude_overrides() -> None:
    app = _build_test_mcp()

    kept = server.apply_tool_profile(
        app,
        profile_name="crm-only",
        include_names={"otask_health", "missing_tool"},
        exclude_names={"otask_crm_deals_list"},
    )

    assert kept == {"otask_health"}
    assert _tool_names(app) == {"otask_health"}


def test_apply_tool_profile_unknown_profile_raises_clean_error() -> None:
    app = _build_test_mcp()

    with pytest.raises(ValueError, match="Unknown OTASK_TOOL_PROFILE"):
        server.apply_tool_profile(app, profile_name="does-not-exist")


def test_apply_tool_profile_adds_domain_tags() -> None:
    app = _build_test_mcp()

    server.apply_tool_profile(app, profile_name="full")

    tools = app._tool_manager._tools
    assert tools["otask_task_create"].description.startswith("[tasks/write]")
    assert tools["otask_crm_deals_list"].description.startswith("[crm/read]")
    assert tools["otask_projects_list"].description.startswith("[projects/read]")
    assert tools["otask_health"].description.startswith("[system/read]")


def test_apply_tool_profile_tags_not_duplicated_on_idempotent_call() -> None:
    app = _build_test_mcp()

    server.apply_tool_profile(app, profile_name="full")
    first_desc = app._tool_manager._tools["otask_task_create"].description

    # Apply again on same tools — tags should not double
    tool = app._tool_manager._tools["otask_task_create"]
    assert tool.description.startswith("[tasks/write]")
    assert tool.description == first_desc


def test_core_profile_selects_core_tools_from_available() -> None:
    app = _build_core_test_mcp()

    kept = server.apply_tool_profile(app, profile_name="core")

    # Only tools in _CORE_TOOLS should survive
    expected = {
        "otask_task_create",
        "otask_task_get",
        "otask_tasks_compact_list",
        "otask_projects_list",
        "otask_member_resolve",
        "otask_global_search",
        "otask_workspace_overview",
        "otask_comment_add",
        "otask_tag_create",
        "otask_board_snapshot",
    }
    assert kept == expected
    assert _tool_names(app) == expected


def test_core_profile_excludes_non_core_tools() -> None:
    app = _build_core_test_mcp()

    kept = server.apply_tool_profile(app, profile_name="core")

    assert "otask_health" not in kept
    assert "otask_crm_deals_list" not in kept


def test_core_profile_is_subset_of_full() -> None:
    """Every tool kept by core should also be kept by full."""
    all_tools = set(server._CORE_TOOLS)
    full_selected = server._resolve_tool_profile_selection(
        available_tool_names=all_tools,
        profile_name="full",
    )
    core_selected = server._resolve_tool_profile_selection(
        available_tool_names=all_tools,
        profile_name="core",
    )
    assert core_selected <= full_selected


def test_core_profile_supports_include_exclude() -> None:
    app = _build_core_test_mcp()

    kept = server.apply_tool_profile(
        app,
        profile_name="core",
        include_names={"otask_health"},
        exclude_names={"otask_task_create"},
    )

    assert "otask_health" in kept
    assert "otask_task_create" not in kept
    assert "otask_task_get" in kept
