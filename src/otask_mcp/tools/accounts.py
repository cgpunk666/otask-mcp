"""Accounts/team/workspace-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP


def register_accounts_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register accounts-domain tools on the provided FastMCP instance."""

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

    @mcp_server.tool()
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

    @mcp_server.tool()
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

    @mcp_server.tool()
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

    @mcp_server.tool()
    def otask_workspace_statistics(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get workspace statistics."""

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

    @mcp_server.tool()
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

    @mcp_server.tool()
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

    @mcp_server.tool()
    def otask_user_update(
        name: str | None = None,
        email: str | None = None,
    ) -> dict[str, Any]:
        """Update current user profile (name, email)."""

        method = "POST"
        config = _config_factory()
        endpoint = "/api/v1/users/update"

        body = _compact_params({"name": name, "email": email})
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
        "otask_roles_list": otask_roles_list,
        "otask_role_create": otask_role_create,
        "otask_workspace_statistics": otask_workspace_statistics,
        "otask_user_get": otask_user_get,
        "otask_user_update_settings": otask_user_update_settings,
        "otask_user_update": otask_user_update,
    }
