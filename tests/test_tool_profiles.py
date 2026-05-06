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
