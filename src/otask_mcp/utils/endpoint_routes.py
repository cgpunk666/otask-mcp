"""Centralized tool-name → API endpoint routing table.

Maps every oTask MCP tool to its HTTP method and upstream endpoint template.
All templates use Python ``str.format`` syntax with ``{ws_slug}`` and optional
entity-specific placeholders (``{project_slug}``, ``{task_slug}``, etc.).

Provides:
- ``TOOL_ENDPOINT_MAP`` — dict[tool_name, (method, endpoint_template)]
- ``resolve_endpoint(tool_name)`` — lookup helper
- ``format_endpoint(tool_name, ws_slug, **params)`` — format template with params
"""

from __future__ import annotations

from typing import Any

# ── Tool name → (HTTP method, endpoint template) ─────────────────────────────

TOOL_ENDPOINT_MAP: dict[str, tuple[str, str]] = {
    # ── Discovery / Meta ──────────────────────────────────────────────────
    "otask_teams_list": ("GET", "/api/v1/teams"),
    "otask_workspace_overview": ("POST", "/api/v1/ws/{ws_slug}"),
    "otask_global_search": ("GET", "/api/v1/ws/{ws_slug}/global-search"),
    "otask_auth_status": ("GET", "/api/v1/auth/status"),
    # ── Tasks ─────────────────────────────────────────────────────────────
    "otask_tasks_list": ("GET", "/api/v1/ws/{ws_slug}/tasks"),
    "otask_tasks_compact_list": ("GET", "/api/v1/ws/{ws_slug}/tasks"),
    "otask_task_get": ("GET", "/api/v1/ws/{ws_slug}/tasks/{task_slug}"),
    "otask_task_create": ("POST", "/api/v1/ws/{ws_slug}/tasks/create"),
    "otask_task_create_subtask": ("POST", "/api/v1/ws/{ws_slug}/tasks/create-subtask"),
    "otask_task_update": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"),
    "otask_task_patch": ("PATCH", "/api/v1/ws/{ws_slug}/tasks/{task_slug}"),
    "otask_task_delete": ("DELETE", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/destroy"),
    "otask_task_move": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move"),
    "otask_task_set_reminder": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"),
    "otask_task_remove_reminder": ("DELETE", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"),
    "otask_task_tree": ("GET", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/tree"),
    "otask_task_set_parent": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/parent"),
    "otask_comment_add": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/store"),
    "otask_comments_list": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/get"),
    "otask_task_comment_update": ("PATCH", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/update"),
    "otask_task_comment_delete": ("DELETE", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/destroy"),
    "otask_task_tags_update": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"),
    "otask_task_complete": ("PATCH", "/api/v1/ws/{ws_slug}/tasks/{task_slug}"),
    "otask_task_checklist_change_status": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/checklist/{checklist_id}"),
    "otask_task_archive": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/in-archive"),
    "otask_tasks_digest": ("GET", "/api/v1/ws/{ws_slug}/tasks"),
    "otask_tasks_for_member": ("GET", "/api/v1/ws/{ws_slug}/tasks"),
    "otask_tasks_export": ("POST", "/api/v1/ws/{ws_slug}/tasks/export"),
    "otask_tasks_import_example": ("POST", "/api/v1/ws/{ws_slug}/tasks/example-import"),
    "otask_tasks_import": ("POST", "/api/v1/ws/{ws_slug}/tasks/import"),
    "otask_task_columns": ("GET", "/api/v1/ws/{ws_slug}/tasks/task-columns"),
    "otask_task_column_create": ("POST", "/api/v1/ws/{ws_slug}/tasks/columns"),
    "otask_task_column_update": ("PUT", "/api/v1/ws/{ws_slug}/tasks/columns/{task_column_id}"),
    "otask_task_column_delete": ("DELETE", "/api/v1/ws/{ws_slug}/tasks/columns/{task_column_id}"),
    "otask_task_list_get": ("POST", "/api/v1/ws/{ws_slug}/tasks/list/get"),
    "otask_task_list_get_more": ("POST", "/api/v1/ws/{ws_slug}/tasks/list/get-more"),
    "otask_task_list_get_children": ("POST", "/api/v1/ws/{ws_slug}/tasks/list/get-children"),
    "otask_task_month_calendar": ("GET", "/api/v1/ws/{ws_slug}/tasks/month-calendar"),
    "otask_custom_field_values_list": ("GET", "/api/v1/ws/{ws_slug}/custom-field-values"),
    "otask_task_custom_field_values_list": ("GET", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-field-values"),
    "otask_task_custom_fields_update": ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-field-values/update"),
    "otask_kanban_tasks_list": ("POST", "/api/v1/ws/{ws_slug}/kanbans/tasks"),
    "otask_kanban_tags_list": ("GET", "/api/v1/ws/{ws_slug}/kanbans/tags"),
    "otask_tag_create": ("POST", "/api/v1/ws/{ws_slug}/tags/create"),
    "otask_tag_update": ("PUT", "/api/v1/ws/{ws_slug}/tags/{tag_id}/update"),
    "otask_tag_delete": ("DELETE", "/api/v1/ws/{ws_slug}/tags/{tag_id}/destroy"),
    "otask_tag_change_position": ("POST", "/api/v1/ws/{ws_slug}/tags/{tag_id}/change-position"),
    "otask_custom_fields_list": ("GET", "/api/v1/ws/{ws_slug}/custom-fields"),
    "otask_custom_field_create": ("POST", "/api/v1/ws/{ws_slug}/custom-fields/create"),
    # ── Projects ──────────────────────────────────────────────────────────
    "otask_projects_list": ("GET", "/api/v1/ws/{ws_slug}/panel/projects"),
    "otask_project_get": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/summary"),
    "otask_project_folders_list": ("GET", "/api/v1/ws/{ws_slug}/folders"),
    "otask_project_boards_list": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"),
    "otask_project_boards_compact_list": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"),
    "otask_project_board_columns_list": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"),
    "otask_project_board_tasks_list": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"),
    "otask_board_snapshot": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"),
    "otask_report_members": ("POST", "/api/v1/ws/{ws_slug}/reports/members"),
    "otask_report_projects": ("POST", "/api/v1/ws/{ws_slug}/reports/projects"),
    "otask_report_tasks": ("POST", "/api/v1/ws/{ws_slug}/reports/tasks"),
    "otask_report_subtasks": ("POST", "/api/v1/ws/{ws_slug}/reports/tasks/{task_slug}"),
    "otask_project_create": ("POST", "/api/v1/ws/{ws_slug}/projects/create"),
    "otask_project_patch": ("PATCH", "/api/v1/ws/{ws_slug}/projects/{project_slug}"),
    "otask_project_update": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description"),
    "otask_project_close": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/close"),
    "otask_project_delete": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/destroy"),
    "otask_project_statistics": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/statistics"),
    "otask_project_tasks": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks"),
    "otask_project_summary": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/summary"),
    "otask_project_update_tags": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-tags"),
    "otask_board_create": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"),
    "otask_board_update": ("PATCH", "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"),
    "otask_board_delete": ("DELETE", "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"),
    "otask_board_tasks": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"),
    "otask_projects_export": ("POST", "/api/v1/ws/{ws_slug}/projects/export"),
    "otask_projects_import_example": ("POST", "/api/v1/ws/{ws_slug}/projects/example-import"),
    "otask_project_notes": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes"),
    "otask_project_note_create": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/create"),
    "otask_project_note_update": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update"),
    "otask_project_note_delete": ("DELETE", "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/destroy"),
    "otask_project_media": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/media"),
    "otask_project_media_create_folder": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/media/create-folder"),
    "otask_project_media_destroy": ("DELETE", "/api/v1/ws/{ws_slug}/projects/{project_slug}/media/destroy"),
    "otask_project_applications": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/applications"),
    "otask_project_payments": ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/payments"),
    "otask_project_payment_create": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/create"),
    "otask_project_update_description": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description"),
    "otask_project_update_pinned": ("POST", "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-pinned"),
    # ── Finance ────────────────────────────────────────────────────────────
    "otask_payments_list": ("GET", "/api/v1/ws/{ws_slug}/payments"),
    "otask_payment_create": ("POST", "/api/v1/ws/{ws_slug}/payments/create"),
    "otask_payment_update": ("POST", "/api/v1/ws/{ws_slug}/payments/{payment_slug}/update"),
    "otask_payments_delete": ("DELETE", "/api/v1/ws/{ws_slug}/payments/destroy"),
    "otask_payment_categories_list": ("GET", "/api/v1/ws/{ws_slug}/payments/categories"),
    "otask_payment_category_create": ("POST", "/api/v1/ws/{ws_slug}/payments/categories"),
    "otask_payment_category_get": ("GET", "/api/v1/ws/{ws_slug}/payments/categories/{category}"),
    "otask_payment_category_update": ("PATCH", "/api/v1/ws/{ws_slug}/payments/categories/{category}"),
    "otask_payment_category_delete": ("DELETE", "/api/v1/ws/{ws_slug}/payments/categories/{category}"),
    "otask_payments_import": ("POST", "/api/v1/ws/{ws_slug}/payments/import"),
    "otask_payments_import_example": ("POST", "/api/v1/ws/{ws_slug}/payments/example-import"),
    "otask_payment_analytics": ("GET", "/api/v1/ws/{ws_slug}/payments/analytics"),
    "otask_payments_export": ("POST", "/api/v1/ws/{ws_slug}/payments/export"),
    "otask_payments_summary": ("GET", "/api/v1/ws/{ws_slug}/payments"),
    # ── CRM ────────────────────────────────────────────────────────────────
    "otask_crm_funnels_list": ("GET", "/api/v1/ws/{ws_slug}/crm/funnels"),
    "otask_crm_funnel_get": ("GET", "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"),
    "otask_crm_funnel_create": ("POST", "/api/v1/ws/{ws_slug}/crm/funnels"),
    "otask_crm_funnel_update": ("PATCH", "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"),
    "otask_crm_funnel_delete": ("DELETE", "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"),
    "otask_crm_funnel_duplicate": ("POST", "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/duplicate"),
    "otask_crm_funnel_status_create": ("POST", "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses"),
    "otask_crm_funnel_status_update": ("PATCH", "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"),
    "otask_crm_funnel_status_delete": ("DELETE", "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"),
    "otask_crm_funnel_statuses_list": ("POST", "/api/v1/ws/{ws_slug}/crm/funnels/statuses"),
    "otask_crm_deals_list": ("POST", "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"),
    "otask_crm_deals_compact_list": ("POST", "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"),
    "otask_crm_deal_get": ("GET", "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"),
    "otask_crm_deal_create": ("POST", "/api/v1/ws/{ws_slug}/crm/deals"),
    "otask_crm_deal_update": ("PATCH", "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"),
    "otask_crm_deal_delete": ("DELETE", "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"),
    "otask_crm_companies_list": ("POST", "/api/v1/ws/{ws_slug}/crm/companies"),
    "otask_crm_company_get": ("GET", "/api/v1/ws/{ws_slug}/crm/companies/{company_slug}"),
    "otask_crm_company_create": ("POST", "/api/v1/ws/{ws_slug}/crm/companies/create"),
    "otask_crm_company_update": ("PATCH", "/api/v1/ws/{ws_slug}/crm/companies/{company_slug}"),
    "otask_crm_company_delete": ("DELETE", "/api/v1/ws/{ws_slug}/crm/companies/{company_slug}/destroy"),
    "otask_crm_contacts_list": ("POST", "/api/v1/ws/{ws_slug}/crm/contacts"),
    "otask_crm_contact_get": ("GET", "/api/v1/ws/{ws_slug}/crm/contacts/{contact_slug}"),
    "otask_crm_contact_create": ("POST", "/api/v1/ws/{ws_slug}/crm/contacts/create"),
    "otask_crm_contact_update": ("PATCH", "/api/v1/ws/{ws_slug}/crm/contacts/{contact_slug}"),
    "otask_crm_contact_delete": ("DELETE", "/api/v1/ws/{ws_slug}/crm/contacts/{contact_slug}/destroy"),
    "otask_crm_custom_field_values_list": ("POST", "/api/v1/ws/{ws_slug}/crm/custom-field-values"),
    "otask_crm_custom_field_values_get": ("GET", "/api/v1/ws/{ws_slug}/crm/{entity_type}/{entity_slug}/custom-field-values"),
    "otask_crm_custom_field_values_update": ("POST", "/api/v1/ws/{ws_slug}/crm/{entity_type}/{entity_slug}/custom-field-values/update"),
    # ── CRM Tasks ─────────────────────────────────────────────────────
    "otask_crm_tasks_list": ("POST", "/api/v1/ws/{ws_slug}/crm/tasks"),
    "otask_crm_tasks_list_view": ("POST", "/api/v1/ws/{ws_slug}/crm/tasks/list"),
    "otask_crm_tasks_bulk_delete": ("DELETE", "/api/v1/ws/{ws_slug}/crm/tasks"),
    "otask_crm_task_get": ("GET", "/api/v1/ws/{ws_slug}/crm/tasks/{task}"),
    "otask_crm_task_update": ("PATCH", "/api/v1/ws/{ws_slug}/crm/tasks/{task}"),
    "otask_crm_task_duplicate": ("POST", "/api/v1/ws/{ws_slug}/crm/tasks/{task}/duplicate"),
    "otask_crm_task_delete": ("DELETE", "/api/v1/ws/{ws_slug}/crm/tasks/{task}"),
    # ── Members ────────────────────────────────────────────────────────────
    "otask_members_list": ("GET", "/api/v1/ws/{ws_slug}/members"),
    "otask_member_get": ("GET", "/api/v1/ws/{ws_slug}/members/{member_slug}/info"),
    "otask_member_info": ("GET", "/api/v1/ws/{ws_slug}/members/{member_id}/info"),
    "otask_member_resolve": ("GET", "/api/v1/ws/{ws_slug}/members"),
    "otask_member_invite": ("POST", "/api/v1/ws/{ws_slug}/members/invite"),
    "otask_member_change_role": ("POST", "/api/v1/ws/{ws_slug}/members/change-role"),
    "otask_member_accept": ("POST", "/api/v1/ws/{ws_slug}/members/{member_id}/accept"),
    "otask_member_cancel": ("DELETE", "/api/v1/ws/{ws_slug}/members/{member_id}/cancel"),
    "otask_member_update": ("PUT", "/api/v1/ws/{ws_slug}/members/{member_slug}/update"),
    "otask_member_delete": ("DELETE", "/api/v1/ws/{ws_slug}/members/{member_slug}/destroy"),
    "otask_member_remove": ("DELETE", "/api/v1/ws/{ws_slug}/members/{member_slug}/destroy"),
    "otask_roles_list": ("GET", "/api/v1/ws/{ws_slug}/roles"),
    "otask_role_get": ("GET", "/api/v1/ws/{ws_slug}/roles/{role_slug}"),
    "otask_role_create": ("POST", "/api/v1/ws/{ws_slug}/roles/create"),
    "otask_role_update": ("PUT", "/api/v1/ws/{ws_slug}/roles/{role_slug}/update"),
    "otask_role_delete": ("DELETE", "/api/v1/ws/{ws_slug}/roles/{role_slug}/destroy"),
    # ── Articles / KB ──────────────────────────────────────────────────────
    "otask_articles_list": ("GET", "/api/v1/ws/{ws_slug}/articles"),
    "otask_article_get": ("GET", "/api/v1/ws/{ws_slug}/articles/{article_slug}"),
    "otask_article_create": ("POST", "/api/v1/ws/{ws_slug}/articles"),
    "otask_article_update": ("POST", "/api/v1/ws/{ws_slug}/articles/{article_slug}/update"),
    "otask_article_delete": ("DELETE", "/api/v1/ws/{ws_slug}/articles/{article_slug}/delete"),
    # ── Clients ────────────────────────────────────────────────────────────
    "otask_clients_list": ("GET", "/api/v1/ws/{ws_slug}/clients"),
    "otask_client_get": ("GET", "/api/v1/ws/{ws_slug}/clients/{client_slug}"),
    "otask_client_create": ("POST", "/api/v1/ws/{ws_slug}/clients/create"),
    "otask_client_update": ("POST", "/api/v1/ws/{ws_slug}/clients/{client_slug}/update"),
    "otask_client_delete": ("DELETE", "/api/v1/ws/{ws_slug}/clients/{client_slug}/destroy"),
    # ── Storage ────────────────────────────────────────────────────────────
    "otask_storage_browse": ("GET", "/api/v1/ws/{ws_slug}/storages"),
    "otask_storage_browse_folder": ("GET", "/api/v1/ws/{ws_slug}/storages/{folder_slug}"),
    "otask_storage_create_folder": ("POST", "/api/v1/ws/{ws_slug}/storages/media/create-folder"),
    "otask_storage_upload": ("POST", "/api/v1/ws/{ws_slug}/storages/media/upload"),
    "otask_storage_delete": ("DELETE", "/api/v1/ws/{ws_slug}/storages/media/destroy"),
    "otask_storage_move": ("POST", "/api/v1/ws/{ws_slug}/storages/move"),
    "otask_storage_rename": ("POST", "/api/v1/ws/{ws_slug}/storages/media/{media_slug}/editname"),
    "otask_storage_download": ("GET", "/api/v1/ws/{ws_slug}/storages/media/{media_slug}/download"),
    "otask_storage_folder_body": ("GET", "/api/v1/ws/{ws_slug}/storages/{folder_slug}"),
    # ── Workspace ──────────────────────────────────────────────────────────
    "otask_workspace_create": ("POST", "/api/v1/ws/create"),
    "otask_workspace_update": ("POST", "/api/v1/ws/{ws_slug}/update"),
    "otask_workspace_destroy": ("DELETE", "/api/v1/ws/{ws_slug}/destroy"),
    "otask_workspace_statistics": ("GET", "/api/v1/ws/{ws_slug}/statistics"),
    "otask_workspace_settings": ("GET", "/api/v1/ws/{ws_slug}/settings"),
    "otask_workspace_cleanup": ("LOCAL", "/api/v1/ws/{ws_slug}/cleanup"),
    "otask_payments_envelopes_list": ("GET", "/api/v1/ws/{ws_slug}/payments-envelopes"),
    "otask_payments_envelope_create": ("POST", "/api/v1/ws/{ws_slug}/payments-envelopes/create"),
    "otask_payments_envelope_update": ("PATCH", "/api/v1/ws/{ws_slug}/payments-envelopes/{envelope_slug}"),
    "otask_payments_envelope_delete": ("DELETE", "/api/v1/ws/{ws_slug}/payments-envelopes/{envelope_slug}/destroy"),
    # ── Miscellaneous ──────────────────────────────────────────────────────
    "otask_cache_invalidate": ("LOCAL", "otask_cache_invalidate"),
    "otask_health": ("GET", "/api/v1/health"),
    # ── User / Account ─────────────────────────────────────────────────────
    "otask_account_update": ("PATCH", "/api/v1/account"),
    "otask_account_get": ("GET", "/api/v1/account"),
}


def resolve_endpoint(tool_name: str) -> tuple[str, str] | None:
    """Look up the (HTTP method, endpoint template) for *tool_name*.

    Returns ``None`` when the tool is not in the routing table.
    """
    return TOOL_ENDPOINT_MAP.get(tool_name)


def format_endpoint(tool_name: str, ws_slug: str, **params: Any) -> str | None:
    """Format the endpoint template for *tool_name* with concrete values.

    *ws_slug* is always injected. Optional *params* fill entity placeholders
    (``project_slug``, ``task_slug``, ``payment_slug``, etc.).

    Returns ``None`` when the tool is not mapped.
    """
    entry = TOOL_ENDPOINT_MAP.get(tool_name)
    if entry is None:
        return None
    _method, template = entry
    fmt_args: dict[str, Any] = {"ws_slug": ws_slug, **params}
    try:
        return template.format(**fmt_args)
    except KeyError:
        return template
