"""oTask MCP server tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from .client import OtaskAPIError, OtaskClient
from .config import OtaskConfig
from .endpoints import search_endpoints

mcp = FastMCP("otask")


def _config_factory() -> OtaskConfig:
    """Return runtime configuration loaded from the environment."""

    return OtaskConfig.from_env()


def _client_factory(config: OtaskConfig | None = None) -> OtaskClient:
    """Return an oTask API client.

    This indirection keeps MCP tool functions easy to unit test without real
    network calls by monkeypatching the factory.
    """

    return OtaskClient(config)


def _compact_params(params: dict[str, Any]) -> dict[str, Any]:
    """Drop query parameters that were not provided by the caller."""

    return {key: value for key, value in params.items() if value is not None}


def _normalize_success(*, method: str, endpoint: str, data: Any) -> dict[str, Any]:
    """Wrap an oTask response with stable MCP metadata."""

    return {
        "ok": True,
        "method": method.upper(),
        "endpoint": endpoint,
        "data": data,
    }


def _normalize_error(error: OtaskAPIError, *, method: str, endpoint: str) -> dict[str, Any]:
    """Wrap a normalized client error with endpoint metadata."""

    payload = error.to_dict()
    payload.setdefault("method", method.upper())
    payload["endpoint"] = endpoint
    return payload


def _missing_ws_error(*, method: str, endpoint: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error": "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured",
        "method": method.upper(),
        "endpoint": endpoint,
    }


def _validation_error(*, method: str, endpoint: str, error: str, **extra: Any) -> dict[str, Any]:
    """Return a safe local validation error without contacting oTask."""

    payload: dict[str, Any] = {
        "ok": False,
        "error": error,
        "method": method.upper(),
        "endpoint": endpoint,
    }
    payload.update(extra)
    return payload


def _is_missing(value: Any) -> bool:
    """Treat None and blank strings as missing, while preserving falsy IDs like 0."""

    return value is None or (isinstance(value, str) and not value.strip())


def _is_absolute_or_protocol_relative_path(path: str) -> bool:
    """Return whether a raw path attempts to escape the configured base URL."""

    lowered = path.strip().lower()
    return lowered.startswith(("http://", "https://", "//"))


def _resolve_ws_slug(config: OtaskConfig, ws_slug: str | None) -> str | None:
    """Use explicit workspace slug, or fall back to OTASK_DEFAULT_WS_SLUG."""

    return ws_slug or config.default_ws_slug


def _get_json(method: str, endpoint: str, *, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Perform a GET request and return a normalized MCP tool result."""

    config = _config_factory()
    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint, params=params)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_health() -> dict[str, Any]:
    """Return a placeholder health check for the oTask MCP server."""
    return {"status": "ok", "service": "otask-mcp"}


@mcp.tool()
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
        return {
            "ok": False,
            "method": method,
            "endpoint": endpoint,
            "error": "OTASK_USER and OTASK_PASSWORD are required for authenticated requests",
            "data": status,
        }

    client = _client_factory(config)
    try:
        with client:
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


@mcp.tool()
def otask_teams_list() -> dict[str, Any]:
    """List oTask teams available to the authenticated user."""

    endpoint = "/api/v1/teams"
    return _get_json("GET", endpoint)


@mcp.tool()
def otask_projects_list(
    ws_slug: str | None = None,
    status_id: int | str | None = None,
    sort_field: str | None = None,
    sort_type: str | None = None,
    query: str | None = None,
    is_regular: bool | int | str | None = None,
    tag_ids: str | list[int] | list[str] | None = None,
    member_ids: str | list[int] | list[str] | None = None,
    company_ids: str | list[int] | list[str] | None = None,
    page: int | None = None,
    per_page: int | None = None,
) -> dict[str, Any]:
    """List projects in a workspace with optional filters."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/panel/projects"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    params = _compact_params(
        {
            "status_id": status_id,
            "sort_field": sort_field,
            "sort_type": sort_type,
            "query": query,
            "is_regular": is_regular,
            "tag_ids": tag_ids,
            "member_ids": member_ids,
            "company_ids": company_ids,
            "page": page,
            "per_page": per_page,
        }
    )
    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint, params=params)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_get(project_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """Fetch an oTask project summary by slug."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/summary"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)
    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_tasks_list(
    ws_slug: str | None = None,
    page: int | None = None,
    separate_subtasks: bool | int | str | None = None,
    project: str | int | None = None,
    performer: str | int | None = None,
    tag: str | int | None = None,
    priority: str | int | None = None,
    column_value: str | int | None = None,
) -> dict[str, Any]:
    """List tasks in a workspace with optional filters."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    params = _compact_params(
        {
            "page": page,
            "separate_subtasks": separate_subtasks,
            "project": project,
            "performer": performer,
            "tag": tag,
            "priority": priority,
            "column_value": column_value,
        }
    )
    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint, params=params)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_get(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """Fetch an oTask task by slug."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_global_search(query: str, ws_slug: str | None = None) -> dict[str, Any]:
    """Search globally inside an oTask workspace."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/global-search"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint, params={"query": query})
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_create(
    name: str | None = None,
    board_column_id: int | str | None = None,
    board_id: int | str | None = None,
    end_at: str | None = None,
    ws_slug: str | None = None,
    comment: str | None = None,
    description: str | None = None,
    priority_id: int | str | None = None,
    project_id: int | str | None = None,
    custom_fields: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    """Create an oTask task after validating required fields locally."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params(
        {
            "name": name,
            "board_column_id": board_column_id,
            "board_id": board_id,
            "end_at": end_at,
            "comment": comment,
            "description": description,
            "priority_id": priority_id,
            "project_id": project_id,
            "custom_fields": custom_fields,
        }
    )
    missing_fields = [field for field in ("name", "board_column_id", "board_id", "end_at") if _is_missing(body.get(field))]
    if missing_fields:
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required task create field(s): " + ", ".join(missing_fields),
            missing_fields=missing_fields,
        )

    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_update(task_slug: str, json_body: dict[str, Any] | None = None, ws_slug: str | None = None) -> dict[str, Any]:
    """Update an oTask task with a caller-provided JSON body; empty bodies are rejected."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    body = _compact_params(json_body or {})
    if not body:
        return _validation_error(method=method, endpoint=endpoint, error="Task update body must not be empty")

    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_comments_list(
    task_slug: str,
    ws_slug: str | None = None,
    excepit_ids: list[int] | list[str] | str | None = None,
    comment_id: int | str | None = None,
) -> dict[str, Any]:
    """List comments for a task. The API field is spelled ``excepit_ids`` in oTask docs."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/get"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    body = _compact_params({"excepit_ids": excepit_ids, "comment_id": comment_id})

    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_comment_add(
    task_slug: str,
    comment: str | None = None,
    ws_slug: str | None = None,
    parent_id: int | str | None = None,
) -> dict[str, Any]:
    """Add a text comment to a task. File upload is intentionally not implemented in v1."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/store"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    if _is_missing(comment):
        return _validation_error(method=method, endpoint=endpoint, error="comment must not be empty")
    body = _compact_params({"comment": comment, "parent_id": parent_id})

    client = _client_factory(config)
    try:
        with client:
            data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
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

    if not isinstance(path, str) or _is_absolute_or_protocol_relative_path(path) or not path.startswith("/api/v1/"):
        return _validation_error(
            method=method_upper,
            endpoint=endpoint,
            error="Raw request path must be a relative /api/v1/ path; absolute and protocol-relative URLs are not allowed",
        )

    request_params = _compact_params(params or {})
    client = _client_factory(config)
    try:
        with client:
            data = client.request(method_upper, path, params=request_params or None, json=json_body, auth=True)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method_upper, endpoint=path)
    return _normalize_success(method=method_upper, endpoint=path, data=data)


@mcp.tool()
def otask_endpoint_search(query: str, section: str | None = None, limit: int = 20) -> dict[str, Any]:
    """Search the local extracted oTask endpoint catalog without credentials or network."""

    data = search_endpoints(query=query, section=section, limit=limit)
    return _normalize_success(method="LOCAL", endpoint="otask_endpoints.json", data=data)


def main() -> None:
    """Run the MCP server using stdio transport."""
    mcp.run()
