from __future__ import annotations

from otask_mcp import server


def test_crm_tools_are_exported_on_server_module() -> None:
    assert callable(getattr(server, "otask_crm_funnels_list", None))
    assert callable(getattr(server, "otask_crm_funnel_create", None))
    assert callable(getattr(server, "otask_crm_deal_create", None))
    assert callable(getattr(server, "otask_crm_contact_create", None))


def test_crm_tools_are_registered_in_mcp_registry() -> None:
    tool_names = set(server.mcp._tool_manager._tools.keys())
    assert "otask_crm_funnels_list" in tool_names
    assert "otask_crm_funnel_statuses_list" in tool_names
    assert "otask_crm_deals_list" in tool_names
    assert "otask_crm_deals_compact_list" in tool_names
    assert "otask_crm_contacts_list" in tool_names
    assert "otask_crm_companies_list" in tool_names
    assert "otask_crm_contact_create" in tool_names
    assert "otask_crm_contact_update" in tool_names
    assert "otask_crm_company_create" in tool_names
    assert "otask_crm_deal_create" in tool_names
    assert "otask_crm_deal_get" in tool_names
    assert "otask_crm_deal_update" in tool_names
    assert "otask_crm_funnel_create" in tool_names
    assert "otask_crm_funnel_update" in tool_names
    assert "otask_crm_funnel_delete" in tool_names
    assert "otask_crm_funnel_status_create" in tool_names
    assert "otask_crm_funnel_status_update" in tool_names
    assert "otask_crm_funnel_status_delete" in tool_names
