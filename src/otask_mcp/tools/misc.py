"""Miscellaneous MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..endpoints import search_endpoints
from mcp.types import ToolAnnotations as _TA

# ── Help topics for the otask_help tool ──────────────────────────────────────

HELP_TOPICS: dict[str, dict[str, Any]] = {
    "assign-performer": {
        "summary": "Assign a performer to a task using their user_id.",
        "tools": [
            "otask_task_patch",
            "otask_task_create",
            "otask_members_list",
            "otask_member_resolve",
        ],
        "example": "otask_task_patch(task_slug='my-task', performers=[123], merge=True)",
        "tips": [
            "Use otask_member_resolve to find user_id by name/email.",
            "performers is an array of user_id integers.",
            "With merge=True (default), other fields are preserved.",
        ],
    },
    "create-subtask": {
        "summary": "Create a subtask and link it to a parent task.",
        "tools": ["otask_task_create", "otask_task_set_parent"],
        "example": (
            "1. otask_task_create(name='Sub-item', project_id='...')\n"
            "2. otask_task_set_parent(task_slug='sub-item', parent_slug='parent-task')"
        ),
        "tips": [
            "Create the child task first, then link with set_parent.",
            "set_parent accepts parent_slug or parent_id (resolves slug to id automatically).",
            "Use otask_task_tree to view the full subtask hierarchy.",
        ],
    },
    "update-task": {
        "summary": "Safely update task fields without resetting others.",
        "tools": ["otask_task_patch", "otask_task_update"],
        "example": "otask_task_patch(task_slug='my-task', priority_id=3, merge=True)",
        "tips": [
            "Prefer otask_task_patch with merge=True for partial updates.",
            "otask_task_update requires a full JSON body and may reset unset fields.",
            "priority_id: 1=low, 2=medium, 3=high, 4=critical.",
        ],
    },
    "create-project": {
        "summary": "Create a new project with optional board.",
        "tools": [
            "otask_project_create",
            "otask_board_create",
            "otask_project_boards_list",
        ],
        "example": "otask_project_create(name='My Project', description='...')",
        "tips": [
            "project_id can be UUID or integer.",
            "Use otask_project_boards_compact_list to discover board_id and column_id.",
        ],
    },
    "manage-priorities": {
        "summary": "Set and understand task/project priorities.",
        "tools": [
            "otask_task_patch",
            "otask_task_create",
            "otask_workspace_overview",
        ],
        "example": "otask_task_patch(task_slug='urgent-task', priority_id=4)",
        "tips": [
            "Task priorities: 1=low, 2=medium, 3=high, 4=critical.",
            "Project priorities: 100=low, 200=medium, 300=high.",
            "See reference_data in otask_workspace_overview for full list.",
        ],
    },
    "payments": {
        "summary": "List, create, and analyze payments.",
        "tools": [
            "otask_payments_list",
            "otask_payment_create",
            "otask_payment_categories_list",
            "otask_payment_analytics",
        ],
        "example": "otask_payments_list(date_from='2026-01-01', date_to='2026-05-31')",
        "tips": [
            "Payment types: 100=income, 200=expense.",
            "Use date_from/date_to to scope results.",
            "otask_payment_categories_list returns category IDs for filtering.",
        ],
    },
    "articles": {
        "summary": "Create and manage knowledge base articles.",
        "tools": [
            "otask_article_create",
            "otask_article_update",
            "otask_article_get",
            "otask_articles_list",
        ],
        "example": "otask_article_create(name='Guide', content='# Hello\\nWorld...')",
        "tips": [
            "The 'name' parameter maps to API field 'title'.",
            "Content supports markdown.",
        ],
    },
    "crm-deal": {
        "summary": "Manage CRM deals through funnel stages.",
        "tools": [
            "otask_crm_deal_create",
            "otask_crm_deals_list",
            "otask_crm_funnel_statuses_list",
            "otask_crm_funnels_list",
        ],
        "example": "otask_crm_deal_create(name='New Deal', funnel_id=1, status_id=1)",
        "tips": [
            "Always specify both funnel_id and status_id together.",
            "Use otask_crm_funnel_statuses_list to discover valid status_id values.",
        ],
    },
    "boards": {
        "summary": "Work with kanban boards and columns.",
        "tools": [
            "otask_board_snapshot",
            "otask_project_boards_compact_list",
            "otask_task_move",
            "otask_task_columns",
        ],
        "example": "otask_board_snapshot(project='my-project', board='main')",
        "tips": [
            "Use otask_project_boards_compact_list to find board_id and column IDs.",
            "otask_task_move to change task column (stage).",
            "otask_board_snapshot gives full board state in one call.",
        ],
    },
    "members": {
        "summary": "Find and manage workspace members.",
        "tools": [
            "otask_member_resolve",
            "otask_members_list",
            "otask_member_invite",
        ],
        "example": "otask_member_resolve(query='John')",
        "tips": [
            "otask_member_resolve returns user_id needed for task performers.",
            "Accepts name, email, slug, or numeric id.",
        ],
    },
    "tasks-overview": {
        "summary": "Get a quick overview of tasks across workspace.",
        "tools": [
            "otask_workspace_overview",
            "otask_tasks_digest",
            "otask_tasks_for_member",
        ],
        "example": "otask_tasks_digest(performer='John')",
        "tips": [
            "otask_workspace_overview for high-level summary with reference_data.",
            "otask_tasks_digest for overdue/unassigned/review/stale slices.",
            "otask_tasks_for_member for all tasks of a specific person.",
        ],
    },
    "workspace-setup": {
        "summary": "Configure workspace connection and defaults.",
        "tools": ["otask_teams_list", "otask_workspace_overview", "otask_auth_status"],
        "example": "otask_teams_list()",
        "tips": [
            "Set OTASK_DEFAULT_WS_SLUG env var to avoid passing ws_slug every call.",
            "Use UUID slug (not human name) for workspace.",
            "otask_teams_list shows available workspaces with their slugs.",
        ],
    },
}


def register_misc_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register misc tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)


    OtaskAPIError = helpers["OtaskAPIError"]

    def _compact_params(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_params"](*args, **kwargs)

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _get_client(*args: Any, **kwargs: Any) -> Any:
        return helpers["_get_client"](*args, **kwargs)

    def _is_absolute_or_protocol_relative_path(*args: Any, **kwargs: Any) -> Any:
        return helpers["_is_absolute_or_protocol_relative_path"](*args, **kwargs)

    def _make_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_make_error"](*args, **kwargs)

    def _missing_ws_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_missing_ws_error"](*args, **kwargs)

    def _normalize_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_error"](*args, **kwargs)

    def _normalize_success(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_success"](*args, **kwargs)

    def _resolve_ws_slug(*args: Any, **kwargs: Any) -> Any:
        return helpers["_resolve_ws_slug"](*args, **kwargs)

    def _validation_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_validation_error"](*args, **kwargs)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_health() -> dict[str, Any]:
        """Return a placeholder health check for the oTask MCP server."""

        return {"ok": True, "status": "ok", "service": "otask-mcp"}

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_auth_status() -> dict[str, Any]:
        """Report oTask auth/configuration status without exposing secrets."""

        config = _config_factory()
        endpoint = "/api/v1/auth/login"
        method = "POST"
        status: dict[str, Any] = {
            "credentials_configured": config.has_credentials,
            "default_ws_slug_configured": bool(config.default_ws_slug),
            "base_url_configured": bool(config.base_url),
        }
        if not config.has_credentials:
            return _make_error(
                "OTASK_USER and OTASK_PASSWORD are required for authenticated requests",
                detail={"method": method, "endpoint": endpoint, "data": status},
                method=method,
                endpoint=endpoint,
                data=status,
            )

        client = _get_client(config)
        if getattr(client, "token", None):
            status.update({"authenticated": True, "token_reused": True})
            return _normalize_success(method=method, endpoint=endpoint, data=status)
        try:
            body = client.login()
        except OtaskAPIError as exc:
            payload = _normalize_error(exc, method=method, endpoint=endpoint)
            payload["data"] = status
            return payload

        # Never return login tokens or credentials from the status tool.
        safe_login_fields = {
            key: value
            for key, value in body.items()
            if key not in {"token", "access_token", "refresh_token"}
        }
        status.update({"authenticated": True, "login": safe_login_fields})
        return _normalize_success(method=method, endpoint=endpoint, data=status)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_global_search(query: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Search globally inside an oTask workspace."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/global-search"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, params={"query": query})
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    def otask_raw_request(
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
    ) -> dict[str, Any]:
        """Send a guarded generic oTask API request for endpoints not yet modeled as tools.

        This escape hatch is disabled unless ``OTASK_ENABLE_RAW_REQUEST=1``. It only
        accepts relative ``/api/v1/`` paths and a small HTTP method allowlist. File
        uploads are intentionally unsupported.
        """

        method_upper = (method or "").upper()
        endpoint = path
        config = _config_factory()
        if not config.enable_raw_request:
            return _validation_error(
                method=method_upper or "GET",
                endpoint=endpoint,
                error="otask_raw_request is disabled; set OTASK_ENABLE_RAW_REQUEST=1 to enable it",
            )

        allowed_methods = {"GET", "POST", "PUT", "PATCH", "DELETE"}
        if method_upper not in allowed_methods:
            return _validation_error(
                method=method_upper or "GET",
                endpoint=endpoint,
                error="Unsupported raw request method; allowed methods: DELETE, GET, PATCH, POST, PUT",
            )

        if (
            not isinstance(path, str)
            or _is_absolute_or_protocol_relative_path(path)
            or not path.startswith("/api/v1/")
        ):
            return _validation_error(
                method=method_upper,
                endpoint=endpoint,
                error="Raw request path must be a relative /api/v1/ path; absolute and protocol-relative URLs are not allowed",
            )

        request_params = _compact_params(params or {})
        client = _get_client(config)
        try:
            data = client.request(method_upper, path, params=request_params or None, json=json_body, auth=True)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method_upper, endpoint=path)
        return _normalize_success(method=method_upper, endpoint=path, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_endpoint_search(
        query: str, section: str | None = None, limit: int = 20
    ) -> dict[str, Any]:
        """Search the local extracted oTask endpoint catalog without credentials or network."""

        data = search_endpoints(query=query, section=section, limit=limit)
        return _normalize_success(method="LOCAL", endpoint="otask_endpoints.json", data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_help(topic: str) -> dict[str, Any]:
        """Get usage guidance for common oTask workflows.

        Returns a summary, relevant tool names, example call, and tips.

        **Topics**: assign-performer, create-subtask, update-task, create-project,
        manage-priorities, payments, articles, crm-deal, boards, members,
        tasks-overview, workspace-setup, all
        """

        normalized = topic.lower().strip().replace(" ", "-")

        if normalized == "all":
            return {
                "topic": "all",
                "guide": {
                    name: {"summary": entry["summary"], "tools": entry["tools"]}
                    for name, entry in HELP_TOPICS.items()
                },
                "available_topics": list(HELP_TOPICS.keys()),
            }

        # Exact match
        if normalized in HELP_TOPICS:
            return {
                "topic": normalized,
                "guide": HELP_TOPICS[normalized],
                "available_topics": list(HELP_TOPICS.keys()),
            }

        # Fuzzy substring match
        for key in HELP_TOPICS:
            if normalized in key or key in normalized:
                return {
                    "topic": key,
                    "guide": HELP_TOPICS[key],
                    "available_topics": list(HELP_TOPICS.keys()),
                }

        # No match
        return {
            "topic": topic,
            "guide": None,
            "available_topics": list(HELP_TOPICS.keys()),
        }

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj)
        and (
            name == "otask_health"
            or name == "otask_auth_status"
            or name == "otask_global_search"
            or name == "otask_raw_request"
            or name == "otask_endpoint_search"
            or name == "otask_help"
        )
    }
    return exported