"""Accounts/team/workspace-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from ..context import ToolContext
from ..server_core import (
    _cached_list_call,
    _compact_params,
    _do_request,
    _is_missing,
    _missing_ws_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)


def _extract_teams_from_payload(data: Any) -> list[dict[str, Any]]:
    """Normalize teams/workspace list from /api/v1/teams response shapes."""
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict) and isinstance(data.get("data"), list):
        return [item for item in data["data"] if isinstance(item, dict)]
    if isinstance(data, dict) and isinstance(data.get("data"), dict):
        inner = data["data"]
        teams = inner.get("teams")
        if isinstance(teams, list):
            return [item for item in teams if isinstance(item, dict)]
    return []


def _compact_team_entry(team: dict[str, Any]) -> dict[str, Any]:
    """Agent-oriented workspace row: id, slug, name only (drops role.groups bloat)."""
    entry: dict[str, Any] = {}
    if team.get("id") is not None:
        entry["id"] = team["id"]
    slug = team.get("slug") or team.get("uuid")
    if slug:
        entry["slug"] = str(slug)
    name = team.get("name")
    if name is not None:
        entry["name"] = str(name)
    return entry


def _compact_teams_payload(data: Any) -> Any:
    """Shrink teams API payload for agent discovery (<5 KB typical)."""
    compact_rows = [_compact_team_entry(team) for team in _extract_teams_from_payload(data)]
    if isinstance(data, dict):
        if isinstance(data.get("data"), list):
            return {**data, "data": compact_rows, "compact": True}
        if isinstance(data.get("data"), dict):
            inner = dict(data["data"])
            if "teams" in inner:
                inner["teams"] = compact_rows
            else:
                inner["teams"] = compact_rows
            return {**data, "data": inner, "compact": True}
        return {"teams": compact_rows, "compact": True}
    if isinstance(data, list):
        return compact_rows
    return compact_rows


def register_accounts_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register accounts-domain tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)



    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_teams_list(compact: bool = False) -> dict[str, Any]:
        """List oTask teams/workspaces available to the authenticated user.

        Set ``compact=True`` (recommended for agents) to return only ``id``,
        ``slug``, and ``name`` per workspace — omits heavy nested fields such as
        ``role.groups`` and keeps responses under ~5 KB.

        Note: Results are cached for 120s. Use ``otask_cache_invalidate``
        to force a fresh fetch.
        """

        method = "GET"
        config = ctx.config_factory()
        endpoint = "/api/v1/teams"

        async def _fetch() -> dict[str, Any]:
            client = ctx.get_client(config)
            data, err = await _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            if compact:
                data = _compact_teams_payload(data)
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        return await _cached_list_call("otask_teams_list", "", {"compact": compact}, _fetch)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_workspace_resolve(
        query: str,
    ) -> dict[str, Any]:
        """Resolve a workspace slug by human-readable name.

        Searches available teams/workspaces. Returns the matching workspace
        with its UUID slug, name, and match confidence.
        Use this when you know a workspace name but not its UUID slug.

        Supports an alias map: e.g. ``"test workspace"`` → ``"Argument"`` (the
        real API name).
        """

        method = "GET"
        config = ctx.config_factory()
        endpoint = "/api/v1/teams"

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err

        workspaces = _extract_teams_from_payload(data)

        # Build candidate list with slug and name
        candidates: list[dict[str, str]] = []
        for ws in workspaces:
            slug = ws.get("slug") or ws.get("uuid") or ""
            name = ws.get("name") or ""
            if slug:
                candidates.append({"slug": str(slug), "name": str(name)})

        # ── Workspace name alias map ──────────────────────────────────
        _WS_NAME_ALIASES: dict[str, str] = {
            "test workspace": "Argument",
        }

        # Ranked matching
        q_lower = query.lower()
        aliased_from: str = ""

        # Check alias map first
        resolved_name = _WS_NAME_ALIASES.get(q_lower)
        if resolved_name is not None:
            aliased_from = query
            q_lower = resolved_name.lower()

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
                ** (
                    {"_meta": {"aliased_from": aliased_from}}
                    if aliased_from
                    else {}
                ),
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
            ** (
                {"_meta": {"aliased_from": aliased_from}}
                if aliased_from
                else {}
            ),
        }

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_roles_list(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List roles in a workspace."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/roles"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_role_create(
        name: str,
        ws_slug: str | None = None,
        permissions: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a new role in a workspace."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/roles/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        if _is_missing(name):
            return _validation_error(method=method, endpoint=endpoint, error="name is required", missing_fields=["name"])
        body = _compact_params({"name": name, "permissions": permissions})

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_role_update(
        role_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        permissions: list[str] | None = None,
    ) -> dict[str, Any]:
        """Update a workspace role by slug."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/roles/{role_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, role_slug=role_slug)
        body = _compact_params({"name": name, "permissions": permissions})
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Role update body must not be empty")
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_role_delete(
        role_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a workspace role permanently."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/roles/{role_slug}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, role_slug=role_slug)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_workspace_statistics(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get workspace statistics.

        Returns aggregated workspace stats (tasks, members, projects, etc.).
        May return 403 for non-admin users — requires owner/admin role.
        If 403, try otask_workspace_overview for an accessible summary.
        """

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/statistics"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_user_get() -> dict[str, Any]:
        """Get current authenticated user profile."""

        method = "GET"
        config = ctx.config_factory()
        endpoint = "/api/v1/users"

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_user_update_settings(
        settings: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update current user settings (notification preferences, etc)."""

        method = "POST"
        config = ctx.config_factory()
        endpoint = "/api/v1/users/update-settings"

        body = _compact_params(settings or {})
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body or None)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_user_update(
        name: str | None = None,
        email: str | None = None,
    ) -> dict[str, Any]:
        """Update current user profile.

        ``name`` is mapped to API ``first_name`` / ``last_name`` (split on first space).
        """

        method = "POST"
        config = ctx.config_factory()
        endpoint = "/api/v1/users/update"

        from ..tools._member_resolver import build_user_profile_update_body

        try:
            body = build_user_profile_update_body(name=name, email=email)
        except ValueError as exc:
            return _validation_error(method=method, endpoint=endpoint, error=str(exc), field="name")
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Update body must not be empty")

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return {
        "otask_teams_list": otask_teams_list,
        "otask_workspace_resolve": otask_workspace_resolve,
        "otask_roles_list": otask_roles_list,
        "otask_role_create": otask_role_create,
        "otask_role_update": otask_role_update,
        "otask_role_delete": otask_role_delete,
        "otask_workspace_statistics": otask_workspace_statistics,
        "otask_user_get": otask_user_get,
        "otask_user_update_settings": otask_user_update_settings,
        "otask_user_update": otask_user_update,
    }
