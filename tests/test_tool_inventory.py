from __future__ import annotations

from otask_mcp.tool_inventory import (
    build_inventory,
    classify_domain,
    classify_operation,
    classify_profiles,
    domain_tag,
    extract_tool_names,
)


def test_extract_tool_names_finds_mcp_tools_only() -> None:
    source = """
from mcp.server.fastmcp import FastMCP
mcp = FastMCP('x')

@mcp.tool()
def otask_health():
    return {"ok": True}

def helper_fn():
    return None

@mcp.tool()
def otask_task_create():
    return {"ok": True}
"""
    assert extract_tool_names(source) == ["otask_health", "otask_task_create"]


def test_classify_domain_prefix_and_special_cases() -> None:
    assert classify_domain("otask_health") == "system"
    assert classify_domain("otask_task_create") == "tasks"
    assert classify_domain("otask_crm_deals_list") == "crm"
    assert classify_domain("otask_storage_browse") == "storage"
    assert classify_domain("otask_unknown_tool") == "uncategorized"


def test_classify_profiles_matches_multiple_prefix_groups() -> None:
    assert classify_profiles("otask_task_create") == ("core", "full", "ops", "tasks-only")
    assert classify_profiles("otask_crm_deals_list") == ("crm-only", "full")
    assert classify_profiles("otask_member_resolve") == ("core", "full", "ops")
    assert classify_profiles("otask_health") == ("full",)


def test_classify_profiles_core_exact_match() -> None:
    # Tools in _CORE_TOOLS get the "core" profile even if they don't match a prefix
    assert "core" in classify_profiles("otask_global_search")
    assert "core" in classify_profiles("otask_workspace_overview")
    assert "core" in classify_profiles("otask_board_snapshot")
    # Tools NOT in _CORE_TOOLS should not get core
    assert "core" not in classify_profiles("otask_health")
    assert "core" not in classify_profiles("otask_crm_deals_list")


def test_build_inventory_counts_are_deterministic() -> None:
    report = build_inventory(
        [
            "otask_health",
            "otask_task_create",
            "otask_crm_deals_list",
            "otask_project_get",
            "otask_report_tasks",
        ]
    )

    assert report["totals"]["tools"] == 5
    assert report["domains"]["system"] == 1
    assert report["domains"]["tasks"] == 1
    assert report["domains"]["crm"] == 1
    assert report["domains"]["projects"] == 1
    assert report["domains"]["reporting"] == 1
    assert report["profiles"]["full"] == 5
    assert report["profiles"]["ops"] == 3
    assert report["profiles"]["projects-only"] == 2
    assert report["profiles"]["crm-only"] == 1
    assert report["profiles"]["tasks-only"] == 1
    assert report["profiles"]["core"] == 2  # otask_task_create + otask_project_get are in core


# ---- classify_operation tests ----


def test_classify_operation_write_create() -> None:
    assert classify_operation("otask_task_create") == "write"


def test_classify_operation_write_update() -> None:
    assert classify_operation("otask_task_update") == "write"


def test_classify_operation_write_delete() -> None:
    assert classify_operation("otask_task_delete") == "write"


def test_classify_operation_write_patch() -> None:
    assert classify_operation("otask_task_patch") == "write"


def test_classify_operation_write_archive() -> None:
    assert classify_operation("otask_task_archive") == "write"


def test_classify_operation_write_move() -> None:
    assert classify_operation("otask_task_move") == "write"


def test_classify_operation_read_list() -> None:
    assert classify_operation("otask_tasks_list") == "read"


def test_classify_operation_read_get() -> None:
    assert classify_operation("otask_task_get") == "read"


# ---- domain_tag tests ----


def test_domain_tag_task_get() -> None:
    assert domain_tag("otask_task_get") == "[tasks/read]"


def test_domain_tag_task_create() -> None:
    assert domain_tag("otask_task_create") == "[tasks/write]"


def test_domain_tag_task_patch() -> None:
    assert domain_tag("otask_task_patch") == "[tasks/write]"


def test_domain_tag_members_list() -> None:
    assert domain_tag("otask_members_list") == "[members/read]"


def test_domain_tag_payment_create() -> None:
    assert domain_tag("otask_payment_create") == "[finance/write]"


def test_domain_tag_crm_deals_list() -> None:
    assert domain_tag("otask_crm_deals_list") == "[crm/read]"


def test_domain_tag_health() -> None:
    assert domain_tag("otask_health") == "[system/read]"


def test_domain_tag_storage_upload() -> None:
    assert domain_tag("otask_storage_upload") == "[storage/write]"


def test_domain_tag_storage_browse() -> None:
    assert domain_tag("otask_storage_browse") == "[storage/read]"


def test_domain_tag_comment_add() -> None:
    assert domain_tag("otask_comment_add") == "[comments/write]"
