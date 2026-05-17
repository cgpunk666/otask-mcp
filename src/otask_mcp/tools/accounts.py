"""Accounts/team/workspace-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA


def register_accounts_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register accounts-domain tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)


    OtaskAPIError = helpers["OtaskAPIError"]

    def _compact_params(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_params"](*args, **kwargs)

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _do_request(*args: Any, **kwargs: Any) -> Any:
        return helpers["_do_request"](*args, **kwargs)

    def _get_client(*args: Any, **kwargs: Any) -> Any:
        return helpers["_get_client"](*args, **kwargs)

    def _is_missing(*args: Any, **kwargs: Any) -> Any:
        return helpers["_is_missing"](*args, **kwargs)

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
    def otask_teams_list() -> dict[str, Any]:
        """List oTask teams available to the authenticated user."""


        method = "GET"
        config = _config_factory()
        endpoint = "/api/v1/teams"

        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_workspace_resolve(
        query: str,
    ) -> dict[str, Any]:
        """Resolve a workspace slug by human-readable name.

        Searches available teams/workspaces. Returns the matching workspace
        with its UUID slug, name, and match confidence.
        Use this when you know a workspace name but not its UUID slug.
        """

        method = "GET"
        config = _config_factory()
        endpoint = "/api/v1/teams"

        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err

        # Extract workspace list from response
        workspaces: list[dict[str, Any]]
        if isinstance(data, list):
            workspaces = data
        elif isinstance(data, dict) and "data" in data and isinstance(data["data"], list):
            workspaces = data["data"]
        elif isinstance(data, dict) and "data" in data and isinstance(data["data"], dict):
            # Handle nested data.data.teams structure
            inner = data["data"]
            if "teams" in inner and isinstance(inner["teams"], list):
                workspaces = inner["teams"]
            else:
                workspaces = []
        else:
            workspaces = []

        # Build candidate list with slug and name
        candidates: list[dict[str, str]] = []
        for ws in workspaces:
            slug = ws.get("slug") or ws.get("uuid") or ""
            name = ws.get("name") or ""
            if slug:
                candidates.append({"slug": str(slug), "name": str(name)})

        # Ranked matching
        q_lower = query.lower()
        ranked: list[dict[str, Any]] = []
        for c in candidates:
            n_lower = c["name"].lower()
            if n_lower == q_lower:
                ranked.append({**c, "matched_by": "exact", "_rank": 3})
            elif n_lower.startswith(q_lower):
                ranked.append({**c, "matched_by": "prefix", "_rank": 2})
            elif q_lower in n_lower:
                ranked.append({**c, "matched_by": "contains", "_rank": 1})

        ranked.sort(key=lambda x: x["_rank"], reverse=True)

        # Strip internal rank before returning
        top_matches = [{k: v for k, v in m.items() if k != "_rank"} for m in ranked[:5]]
        available = [{"slug": c["slug"], "name": c["name"]} for c in candidates]

        if not ranked:
            return {
                "ok": False,
                "error": f"No workspace matching '{query}'",
                "available": available,
            }

        best = top_matches[0]
        return {
            "ok": True,
            "resolved": {
                "slug": best["slug"],
                "name": best["name"],
                "matched_by": best["matched_by"],
            },
            "matches": top_matches,
            "ambiguous": len(ranked) > 1,
            "available": available,
        }

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_roles_list(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List roles in a workspace."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/roles"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    def otask_role_create(
        name: str,
        ws_slug: str | None = None,
        permissions: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a new role in a workspace."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/roles/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        if _is_missing(name):
            return _validation_error(method=method, endpoint=endpoint, error="name is required", missing_fields=["name"])
        body = _compact_params({"name": name, "permissions": permissions})

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_workspace_statistics(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get workspace statistics.

        Returns aggregated workspace stats (tasks, members, projects, etc.).
        May return 403 for non-admin users — requires owner/admin role.
        If 403, try otask_workspace_overview for an accessible summary.
        """

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/statistics"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_user_get() -> dict[str, Any]:
        """Get current authenticated user profile."""

        method = "GET"
        config = _config_factory()
        endpoint = "/api/v1/users"

        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_user_update_settings(
        settings: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update current user settings (notification preferences, etc)."""

        method = "POST"
        config = _config_factory()
        endpoint = "/api/v1/users/update-settings"

        body = _compact_params(settings or {})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_user_update(
        name: str | None = None,
        email: str | None = None,
    ) -> dict[str, Any]:
        """Update current user profile.

        ``name`` is mapped to API ``first_name`` / ``last_name`` (split on first space).
        """

        method = "POST"
        config = _config_factory()
        endpoint = "/api/v1/users/update"

        from ..tools._member_resolver import build_user_profile_update_body

        try:
            body = build_user_profile_update_body(name=name, email=email)
        except ValueError as exc:
            return _validation_error(method=method, endpoint=endpoint, error=str(exc), field="name")
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Update body must not be empty")

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return {
        "otask_teams_list": otask_teams_list,
        "otask_workspace_resolve": otask_workspace_resolve,
        "otask_roles_list": otask_roles_list,
        "otask_role_create": otask_role_create,
        "otask_workspace_statistics": otask_workspace_statistics,
        "otask_user_get": otask_user_get,
        "otask_user_update_settings": otask_user_update_settings,
        "otask_user_update": otask_user_update,
    }
