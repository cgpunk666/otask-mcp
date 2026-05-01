"""oTask MCP server tools."""

from __future__ import annotations

import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

from .client import OtaskAPIError, OtaskClient
from .config import OtaskConfig
from .endpoints import search_endpoints
from .structured_logging import ensure_correlation_id, log_tool_event

mcp = FastMCP("otask")


_TOOL_PROFILE_PREFIXES: dict[str, tuple[str, ...]] = {
    "full": ("otask_",),
    "tasks-only": (
        "otask_task_",
        "otask_tasks_",
        "otask_kanban_",
        "otask_comment_",
        "otask_comments_",
        "otask_custom_field_",
        "otask_custom_fields_",
        "otask_tag_",
        "otask_task_column_",
        "otask_task_columns",
    ),
    "crm-only": ("otask_crm_",),
    "projects-only": (
        "otask_project_",
        "otask_projects_",
        "otask_board_",
        "otask_report_",
    ),
}


def _parse_csv_env_list(raw: str | None) -> set[str]:
    """Parse comma-separated env var values into a normalized tool-name set."""

    if not raw:
        return set()
    return {part.strip() for part in raw.split(",") if part.strip()}


def _matches_any_prefix(name: str, prefixes: tuple[str, ...]) -> bool:
    """Return True if tool name begins with any configured prefix."""

    return any(name.startswith(prefix) for prefix in prefixes)


def _resolve_tool_profile_selection(
    *,
    available_tool_names: set[str],
    profile_name: str,
    include_names: set[str] | None = None,
    exclude_names: set[str] | None = None,
) -> set[str]:
    """Resolve final tool-name allow-list from profile + include/exclude overrides."""

    prefixes = _TOOL_PROFILE_PREFIXES.get(profile_name)
    if prefixes is None:
        allowed = ", ".join(sorted(_TOOL_PROFILE_PREFIXES))
        raise ValueError(
            f"Unknown OTASK_TOOL_PROFILE '{profile_name}'. Allowed values: {allowed}"
        )

    selected = {name for name in available_tool_names if _matches_any_prefix(name, prefixes)}
    if include_names:
        selected |= include_names & available_tool_names
    if exclude_names:
        selected -= exclude_names
    return selected


def apply_tool_profile(
    mcp_server: FastMCP | None = None,
    *,
    profile_name: str | None = None,
    include_names: set[str] | None = None,
    exclude_names: set[str] | None = None,
) -> set[str]:
    """Filter the FastMCP tool registry in-place before server startup.

    Profile membership is prefix-based via ``_TOOL_PROFILE_PREFIXES``.
    """

    server = mcp_server or mcp
    profile_raw = profile_name if profile_name is not None else os.getenv("OTASK_TOOL_PROFILE")
    resolved_profile_name = (profile_raw or "full").strip() or "full"
    resolved_include = include_names or _parse_csv_env_list(os.getenv("OTASK_TOOL_INCLUDE"))
    resolved_exclude = exclude_names or _parse_csv_env_list(os.getenv("OTASK_TOOL_EXCLUDE"))

    tool_names = set(server._tool_manager._tools.keys())
    keep_names = _resolve_tool_profile_selection(
        available_tool_names=tool_names,
        profile_name=resolved_profile_name,
        include_names=resolved_include,
        exclude_names=resolved_exclude,
    )
    for tool_name in tool_names - keep_names:
        server.remove_tool(tool_name)
    return keep_names


def _config_factory() -> OtaskConfig:
    """Return runtime configuration loaded from the environment."""

    return OtaskConfig.from_env()


def _client_factory(config: OtaskConfig | None = None) -> OtaskClient:
    """Return an oTask API client.

    This indirection keeps MCP tool functions easy to unit test without real
    network calls by monkeypatching the factory.
    """

    return OtaskClient(config)


_DEFAULT_CLIENT_FACTORY = _client_factory
_shared_client: OtaskClient | None = None
_shared_client_key: tuple[Any, ...] | None = None


def _client_cache_key(config: OtaskConfig) -> tuple[Any, ...]:
    """Return a non-secret cache key for shared API client reuse."""

    return (
        config.base_url,
        config.user,
        bool(config.password),
        config.timeout,
        config.default_ws_slug,
        config.enable_raw_request,
    )


def _reset_shared_client() -> None:
    """Close and clear the shared oTask client.

    This is intentionally public-within-module so tests can reset shared state
    without exposing credentials or tokens.
    """

    global _shared_client, _shared_client_key
    if _shared_client is not None:
        _shared_client.close()
    _shared_client = None
    _shared_client_key = None


def _get_client(config: OtaskConfig | None = None) -> OtaskClient:
    """Return a process-shared oTask client for default runtime usage.

    Reusing one client preserves the in-memory bearer token across MCP tool
    calls and avoids repeated POST /auth/login calls. If tests monkeypatch
    ``_client_factory``, preserve the old behavior and delegate directly.
    """

    if _client_factory is not _DEFAULT_CLIENT_FACTORY:
        return _client_factory(config)

    global _shared_client, _shared_client_key
    resolved_config = config or _config_factory()
    key = _client_cache_key(resolved_config)
    if _shared_client is None or _shared_client_key != key:
        _reset_shared_client()
        _shared_client = _client_factory(resolved_config)
        _shared_client_key = key
    return _shared_client


def _compact_params(params: dict[str, Any]) -> dict[str, Any]:
    """Drop query parameters that were not provided by the caller."""

    return {key: value for key, value in params.items() if value is not None}


def _make_error(
    error: str,
    *,
    status_code: int | None = None,
    detail: dict[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Return a standardized error dict used by ALL tools.

    Returns ``{"ok": False, "error": str, "status_code": int | None,
    "detail": dict | None}`` plus any extra keyword fields.
    """

    payload: dict[str, Any] = {
        "ok": False,
        "error": error,
        "status_code": status_code,
        "detail": detail,
    }
    payload.update(extra)
    return payload


def _normalize_success(*, method: str, endpoint: str, data: Any) -> dict[str, Any]:
    """Wrap an oTask response with stable MCP metadata."""

    return {
        "ok": True,
        "method": method.upper(),
        "endpoint": endpoint,
        "data": data,
    }


_FEATURE_GATED_ENDPOINT_HINTS = (
    "/kanbans",
    "/payments",
    "/finance",
)

_FEATURE_GATED_BODY_HINTS = (
    "неизвестный тип",
    "module unavailable",
    "feature unavailable",
    "not available for your plan",
    "тариф",
)


def _is_feature_unavailable_404(*, status_code: int | None, endpoint: str, body: Any) -> bool:
    """Classify 404 responses that likely come from feature-gated modules.

    oTask can return 404 for unavailable paid modules (for example, kanban),
    which is operationally different from a missing record.
    """

    if status_code != 404:
        return False

    endpoint_text = endpoint.casefold()
    if any(hint in endpoint_text for hint in _FEATURE_GATED_ENDPOINT_HINTS):
        return True

    body_text = str(body).casefold()
    return any(hint in body_text for hint in _FEATURE_GATED_BODY_HINTS)


def _error_code_for_endpoint(status_code: int | None, endpoint: str, *, body: Any = None) -> str:
    """Map HTTP status + endpoint/body to stable MCP error codes."""

    if _is_feature_unavailable_404(status_code=status_code, endpoint=endpoint, body=body):
        return "feature_unavailable"
    if status_code == 404:
        return "not_found"
    if status_code == 422:
        return "validation_failed"
    if status_code == 429:
        return "rate_limited"
    if status_code in {401, 403}:
        return "forbidden"
    return "request_failed"


def _normalize_error(error: OtaskAPIError, *, method: str, endpoint: str) -> dict[str, Any]:
    """Wrap a normalized client error with endpoint metadata."""

    error_code = _error_code_for_endpoint(error.status_code, endpoint, body=error.body)
    message = error.message
    if error_code == "feature_unavailable":
        message = "Feature unavailable in current oTask plan/workspace"

    return _make_error(
        message,
        status_code=error.status_code,
        detail={
            "method": method.upper(),
            "endpoint": endpoint,
            "path": error.path,
            "body": error.body,
            "error_code": error_code,
        },
        method=method.upper(),
        endpoint=endpoint,
        path=error.path,
        body=error.body,
        error_code=error_code,
    )


def _missing_ws_error(*, method: str, endpoint: str) -> dict[str, Any]:
    return _make_error(
        "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured",
        detail={"method": method.upper(), "endpoint": endpoint},
        method=method.upper(),
        endpoint=endpoint,
    )


def _validation_error(*, method: str, endpoint: str, error: str, **extra: Any) -> dict[str, Any]:
    """Return a safe local validation error without contacting oTask."""

    return _make_error(
        error,
        detail={"method": method.upper(), "endpoint": endpoint},
        method=method.upper(),
        endpoint=endpoint,
        **extra,
    )


def _timeout_error(config: OtaskConfig, *, method: str, endpoint: str) -> dict[str, Any]:
    """Return a user-friendly timeout error."""

    return _make_error(
        f"oTask API request timed out after {config.timeout}s",
        detail={"method": method.upper(), "endpoint": endpoint},
        method=method.upper(),
        endpoint=endpoint,
    )


def _connect_error(config: OtaskConfig, *, method: str, endpoint: str) -> dict[str, Any]:
    """Return a user-friendly connection error."""

    return _make_error(
        f"Cannot connect to oTask API at {config.base_url}",
        detail={"method": method.upper(), "endpoint": endpoint},
        method=method.upper(),
        endpoint=endpoint,
    )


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


def _extract_ws_slug_from_endpoint(endpoint: str) -> str | None:
    """Extract workspace slug from common /ws/{slug}/ paths."""

    marker = "/ws/"
    if marker not in endpoint:
        return None
    tail = endpoint.split(marker, 1)[1]
    return tail.split("/", 1)[0] or None


def _pick_name(value: Any) -> Any:
    """Return a compact display object for nested oTask entities."""

    if not isinstance(value, dict):
        return value
    return {
        "id": value.get("id"),
        "name": value.get("name") or value.get("title") or value.get("full_name") or value.get("full_name_short"),
    }


def _extract_task_items(data: Any) -> list[dict[str, Any]]:
    """Find a task list in common oTask response shapes."""

    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if not isinstance(data, dict):
        return []

    candidate_keys = ("tasks", "items", "records", "data")
    for key in candidate_keys:
        value = data.get(key)
        if isinstance(value, list):
            items = [item for item in value if isinstance(item, dict)]
            if items:
                return items
        if isinstance(value, dict):
            nested = _extract_task_items(value)
            if nested:
                return nested
    return []


def _extract_items(data: Any, *, candidate_keys: tuple[str, ...] = ("items", "records", "data")) -> list[dict[str, Any]]:
    """Find a list of JSON objects in common oTask collection response shapes."""

    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if not isinstance(data, dict):
        return []

    for key in candidate_keys:
        value = data.get(key)
        if isinstance(value, list):
            items = [item for item in value if isinstance(item, dict)]
            if items:
                return items
        if isinstance(value, dict):
            nested = _extract_items(value, candidate_keys=candidate_keys)
            if nested:
                return nested
    return []


def _extract_response_meta(data: Any) -> dict[str, Any]:
    """Return lightweight pagination/meta fields from an oTask response."""

    if not isinstance(data, dict):
        return {}
    meta: dict[str, Any] = {}
    for key in ("meta", "links", "pagination"):
        if key in data:
            meta[key] = data[key]
    nested_data = data.get("data")
    if isinstance(nested_data, dict):
        for key in ("meta", "links", "pagination"):
            if key in nested_data and key not in meta:
                meta[key] = nested_data[key]
    return meta


def _compact_column(column: dict[str, Any]) -> dict[str, Any]:
    """Project a board/status column into identifiers needed for task creation."""

    return {
        "id": column.get("id") or column.get("task_column_id") or column.get("board_column_id"),
        "slug": column.get("slug"),
        "name": column.get("name") or column.get("title"),
        "position": column.get("position") or column.get("sort") or column.get("order"),
    }


def _extract_board_columns(board: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract columns/statuses from common board payload shapes."""

    columns: list[dict[str, Any]] = []
    for key in ("columns", "task_columns", "board_columns", "statuses", "task_statuses"):
        value = board.get(key)
        if isinstance(value, list):
            columns.extend(_compact_column(item) for item in value if isinstance(item, dict))
        elif isinstance(value, dict):
            nested_items = _extract_items(value, candidate_keys=("columns", "task_columns", "board_columns", "statuses", "items", "data"))
            columns.extend(_compact_column(item) for item in nested_items)
    return columns


def _compact_board(board: dict[str, Any]) -> dict[str, Any]:
    """Project a raw project board into fields needed for task_create."""

    return {
        "id": board.get("id") or board.get("board_id"),
        "slug": board.get("slug"),
        "name": board.get("name") or board.get("title"),
        "position": board.get("position") or board.get("sort") or board.get("order"),
        "columns": _extract_board_columns(board),
    }


def _compact_task(task: dict[str, Any]) -> dict[str, Any]:
    """Project a raw oTask task into fields agents usually need."""

    performers_raw = task.get("performers") or task.get("members") or task.get("users") or []
    if isinstance(performers_raw, dict):
        performers_iterable = [performers_raw]
    elif isinstance(performers_raw, list):
        performers_iterable = performers_raw
    else:
        performers_iterable = []
    performers = [_pick_name(item) for item in performers_iterable if item is not None]

    return {
        "id": task.get("id"),
        "slug": task.get("slug"),
        "title": task.get("name") or task.get("title"),
        "end_at": task.get("end_at"),
        "localtz_end_at": task.get("localtz_end_at"),
        "status": _pick_name(task.get("status")),
        "column": _pick_name(task.get("column") or task.get("board_column")),
        "performers": performers,
        "project": _pick_name(task.get("project")),
        "priority": _pick_name(task.get("priority")),
        "url": task.get("url") or task.get("link"),
    }


def _compact_people(value: Any) -> list[Any]:
    """Return compact display objects for one or many people-like entities."""

    if isinstance(value, dict):
        iterable = [value]
    elif isinstance(value, list):
        iterable = value
    else:
        iterable = []
    return [_pick_name(item) for item in iterable if item is not None]


def _first_present(mapping: dict[str, Any], keys: tuple[str, ...]) -> Any:
    """Return the first value whose key exists, preserving falsy values like 0."""

    for key in keys:
        if key in mapping:
            return mapping[key]
    return None


def _compact_crm_contact(contact: dict[str, Any]) -> dict[str, Any]:
    """Project a raw CRM contact into fields agents usually need."""

    return {
        "id": contact.get("id"),
        "slug": contact.get("slug"),
        "name": contact.get("name") or contact.get("title") or contact.get("full_name") or contact.get("full_name_short"),
        "email": contact.get("email"),
        "phone": contact.get("phone") or contact.get("phone_number"),
        "company": _pick_name(contact.get("company")),
        "responsible": _pick_name(contact.get("responsible") or contact.get("manager")),
        "created_at": contact.get("created_at"),
        "updated_at": contact.get("updated_at"),
        "url": contact.get("url") or contact.get("link"),
    }


def _compact_crm_company(company: dict[str, Any]) -> dict[str, Any]:
    """Project a raw CRM company into fields agents usually need."""

    return {
        "id": company.get("id"),
        "slug": company.get("slug"),
        "name": company.get("name") or company.get("title"),
        "email": company.get("email"),
        "phone": company.get("phone") or company.get("phone_number"),
        "responsible": _pick_name(company.get("responsible") or company.get("manager")),
        "created_at": company.get("created_at"),
        "updated_at": company.get("updated_at"),
        "url": company.get("url") or company.get("link"),
    }


def _compact_crm_deal(deal: dict[str, Any]) -> dict[str, Any]:
    """Project a raw CRM deal into fields agents usually need."""

    return {
        "id": deal.get("id"),
        "slug": deal.get("slug"),
        "title": deal.get("title") or deal.get("name"),
        "amount": _first_present(deal, ("amount", "budget", "price", "value")),
        "status": _pick_name(deal.get("status") or deal.get("funnel_status")),
        "funnel": _pick_name(deal.get("funnel")),
        "contact": _pick_name(deal.get("contact")),
        "company": _pick_name(deal.get("company")),
        "responsible": _pick_name(deal.get("responsible") or deal.get("manager")),
        "performers": _compact_people(deal.get("performers") or deal.get("members") or deal.get("users")),
        "created_at": deal.get("created_at"),
        "updated_at": deal.get("updated_at"),
        "closed_at": deal.get("closed_at"),
        "end_at": deal.get("end_at"),
        "url": deal.get("url") or deal.get("link"),
    }


def _do_request(
    client: OtaskClient,
    config: OtaskConfig,
    method: str,
    endpoint: str,
    *,
    tool_name: str | None = None,
    ws_slug: str | None = None,
    correlation_id: str | None = None,
    **request_kwargs: Any,
) -> tuple[Any, dict[str, Any] | None]:
    """Execute an API request, returning (data, None) on success or (None, error_dict) on failure.

    Catches OtaskAPIError, httpx.TimeoutException, and httpx.ConnectError.
    Emits one structured log line for both success and failure paths.
    """

    import time

    cid = ensure_correlation_id(correlation_id, request_kwargs.get("params"), request_kwargs.get("json"))
    started_at = time.perf_counter()
    try:
        data = client.request(method, endpoint, **request_kwargs)
    except OtaskAPIError as exc:
        duration_ms = int((time.perf_counter() - started_at) * 1000)
        normalized = _normalize_error(exc, method=method, endpoint=endpoint)
        log_tool_event(
            level="error",
            event="otask.api.request",
            tool_name=tool_name,
            path=endpoint,
            ws_slug=ws_slug,
            correlation_id=cid,
            duration_ms=duration_ms,
            status="error",
            error_code=normalized.get("error_code"),
        )
        return None, normalized
    except httpx.TimeoutException:
        duration_ms = int((time.perf_counter() - started_at) * 1000)
        timeout_err = _timeout_error(config, method=method, endpoint=endpoint)
        log_tool_event(
            level="error",
            event="otask.api.request",
            tool_name=tool_name,
            path=endpoint,
            ws_slug=ws_slug,
            correlation_id=cid,
            duration_ms=duration_ms,
            status="error",
            error_code="timeout",
        )
        return None, timeout_err
    except httpx.ConnectError:
        duration_ms = int((time.perf_counter() - started_at) * 1000)
        conn_err = _connect_error(config, method=method, endpoint=endpoint)
        log_tool_event(
            level="error",
            event="otask.api.request",
            tool_name=tool_name,
            path=endpoint,
            ws_slug=ws_slug,
            correlation_id=cid,
            duration_ms=duration_ms,
            status="error",
            error_code="connect_error",
        )
        return None, conn_err

    duration_ms = int((time.perf_counter() - started_at) * 1000)
    log_tool_event(
        level="info",
        event="otask.api.request",
        tool_name=tool_name,
        path=endpoint,
        ws_slug=ws_slug,
        correlation_id=cid,
        duration_ms=duration_ms,
        status="ok",
        error_code=None,
    )
    return data, None


def _get_json(method: str, endpoint: str, *, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Perform a GET request and return a normalized MCP tool result."""

    config = _config_factory()
    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


def _post_json(endpoint: str, *, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Perform a POST request with a JSON body and return a normalized tool result."""

    method = "POST"
    config = _config_factory()
    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        json=body or {},
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


def _compact_collection_response(
    *,
    method: str,
    endpoint: str,
    data: Any,
    items: list[dict[str, Any]],
    include_raw: bool,
) -> dict[str, Any]:
    """Return a normalized compact collection response with optional raw payload."""

    compact_data: dict[str, Any] = {
        "count": len(items),
        "items": items,
        "meta": _extract_response_meta(data),
    }
    if include_raw:
        compact_data["raw"] = data
    return _normalize_success(method=method, endpoint=endpoint, data=compact_data)


@mcp.tool()
def otask_health() -> dict[str, Any]:
    """Return a placeholder health check for the oTask MCP server."""
    return {"ok": True, "status": "ok", "service": "otask-mcp"}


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
    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err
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
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_boards_list(project_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """List boards for a project using the catalog-backed read-only endpoint."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        # Fallback: oTask API bug — /boards returns 404 for some projects.
        # Extract boards from the project summary instead.
        if err.get("status_code") == 404:
            summary_endpoint = "/api/v1/ws/{ws_slug}/projects/{project_slug}/summary".format(
                ws_slug=resolved_ws, project_slug=project_slug
            )
            proj_data, proj_err = _do_request(client, config, method, summary_endpoint)
            if proj_err is None:
                proj_obj = proj_data.get("data", proj_data) if isinstance(proj_data, dict) else proj_data
                boards = proj_obj.get("boards", []) if isinstance(proj_obj, dict) else []
                result = _normalize_success(method=method, endpoint=endpoint, data={"boards": boards})
                result["fallback"] = True
                return result
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_boards_compact_list(project_slug: str, ws_slug: str | None = None, include_raw: bool = False) -> dict[str, Any]:
    """List project boards and compact any embedded columns/statuses.

    Use this before ``otask_task_create`` to discover ``board_id`` and, when
    present in the boards payload, ``board_column_id`` without enabling raw
    requests.
    """

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        # Fallback: oTask API bug — /boards returns 404 for some projects.
        # Extract boards from the project summary instead.
        if err.get("status_code") == 404:
            summary_endpoint = "/api/v1/ws/{ws_slug}/projects/{project_slug}/summary".format(
                ws_slug=resolved_ws, project_slug=project_slug
            )
            proj_data, proj_err = _do_request(client, config, method, summary_endpoint)
            if proj_err is None:
                proj_obj = proj_data.get("data", proj_data) if isinstance(proj_data, dict) else proj_data
                boards = proj_obj.get("boards", []) if isinstance(proj_obj, dict) else []
                items = [_compact_board(board) for board in boards]
                result = _compact_collection_response(method=method, endpoint=endpoint, data=proj_data, items=items, include_raw=include_raw)
                result["fallback"] = True
                return result
        return err

    items = [_compact_board(board) for board in _extract_items(data, candidate_keys=("boards", "items", "records", "data"))]
    return _compact_collection_response(method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw)


@mcp.tool()
def otask_project_board_tasks_list(project_slug: str, board_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """List tasks for a project board using the catalog-backed read-only endpoint."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug, board_slug=board_slug)
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_tasks_list(
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
    separate_subtasks: bool | int | str | None = None,
    project: str | int | None = None,
    performer: str | int | None = None,
    tag: str | int | None = None,
    priority: str | int | None = None,
    column_value: str | int | None = None,
    status_id: int | str | None = None,
    end_at_from: str | None = None,
    end_at_to: str | None = None,
    start_at_from: str | None = None,
    start_at_to: str | None = None,
    created_at_from: str | None = None,
    created_at_to: str | None = None,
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
            "per_page": per_page,
            "separate_subtasks": separate_subtasks,
            "project": project,
            "performer": performer,
            "tag": tag,
            "priority": priority,
            "column_value": column_value,
            "status_id": status_id,
            "end_at_from": end_at_from,
            "end_at_to": end_at_to,
            "start_at_from": start_at_from,
            "start_at_to": start_at_to,
            "created_at_from": created_at_from,
            "created_at_to": created_at_to,
        }
    )
    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_tasks_compact_list(
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
    separate_subtasks: bool | int | str | None = None,
    project: str | int | None = None,
    performer: str | int | None = None,
    tag: str | int | None = None,
    priority: str | int | None = None,
    column_value: str | int | None = None,
    status_id: int | str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    start_at_from: str | None = None,
    start_at_to: str | None = None,
    created_at_from: str | None = None,
    created_at_to: str | None = None,
    include_raw: bool = False,
) -> dict[str, Any]:
    """List tasks with server-side filters and return lightweight task records.

    ``date_from`` and ``date_to`` map to oTask deadline filters
    ``end_at_from`` and ``end_at_to`` to avoid forcing agents to parse large raw
    JSON payloads locally.
    """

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
            "per_page": per_page,
            "separate_subtasks": separate_subtasks,
            "project": project,
            "performer": performer,
            "tag": tag,
            "priority": priority,
            "column_value": column_value,
            "status_id": status_id,
            "end_at_from": date_from,
            "end_at_to": date_to,
            "start_at_from": start_at_from,
            "start_at_to": start_at_to,
            "created_at_from": created_at_from,
            "created_at_to": created_at_to,
        }
    )

    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err

    items = [_compact_task(task) for task in _extract_task_items(data)]
    compact_data: dict[str, Any] = {
        "count": len(items),
        "items": items,
        "meta": _extract_response_meta(data),
    }
    if include_raw:
        compact_data["raw"] = data
    result = _normalize_success(method=method, endpoint=endpoint, data=compact_data)
    result["params"] = params
    return result


@mcp.tool()
def otask_crm_funnels_list(ws_slug: str | None = None) -> dict[str, Any]:
    """List CRM funnels in a workspace."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_funnel_statuses_list(
    ws_slug: str | None = None,
    funnel_id: int | str | None = None,
    funnel: int | str | None = None,
    include_archive: bool | int | str | None = None,
) -> dict[str, Any]:
    """List CRM funnel statuses using oTask's flexible POST filter body."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/statuses"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    body = _compact_params({"funnel_id": funnel_id, "funnel": funnel, "include_archive": include_archive})

    result = _post_json(endpoint, body=body)
    if result.get("ok") is True:
        result["params"] = body
    return result


@mcp.tool()
def otask_crm_deals_list(
    funnel: int | str,
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
    query: str | None = None,
    status_id: int | str | None = None,
) -> dict[str, Any]:
    """List raw CRM deals for a funnel with optional server-side filters."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
    body = _compact_params({"page": page, "per_page": per_page, "query": query, "status_id": status_id})

    result = _post_json(endpoint, body=body)
    if result.get("ok") is True:
        result["params"] = body
    return result


@mcp.tool()
def otask_crm_deals_compact_list(
    funnel: int | str,
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
    query: str | None = None,
    status_id: int | str | None = None,
    include_raw: bool = False,
) -> dict[str, Any]:
    """List CRM deals for a funnel and return lightweight deal records."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)
    body = _compact_params({"page": page, "per_page": per_page, "query": query, "status_id": status_id})

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)

    items = [_compact_crm_deal(deal) for deal in _extract_items(data, candidate_keys=("deals", "items", "records", "data"))]
    result = _compact_collection_response(method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw)
    result["params"] = body
    return result


@mcp.tool()
def otask_crm_contacts_list(
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
    query: str | None = None,
    include_raw: bool = False,
) -> dict[str, Any]:
    """List CRM contacts with pagination/search and return compact records."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    body = _compact_params({"page": page, "per_page": per_page, "query": query})

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)

    items = [_compact_crm_contact(contact) for contact in _extract_items(data, candidate_keys=("contacts", "items", "records", "data"))]
    result = _compact_collection_response(method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw)
    result["params"] = body
    return result


@mcp.tool()
def otask_crm_companies_list(
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
    query: str | None = None,
    include_raw: bool = False,
) -> dict[str, Any]:
    """List CRM companies with pagination/search and return compact records."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    body = _compact_params({"page": page, "per_page": per_page, "query": query})

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)

    items = [_compact_crm_company(company) for company in _extract_items(data, candidate_keys=("companies", "items", "records", "data"))]
    result = _compact_collection_response(method=method, endpoint=endpoint, data=data, items=items, include_raw=include_raw)
    result["params"] = body
    return result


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
    client = _get_client(config)
    try:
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
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, params={"query": query})
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


def _auto_discover_board_column_id(
    config: OtaskConfig, ws_slug: str, board_id: int | str
) -> int | str | None:
    """Try to fetch the first board column from the project boards endpoint.

    Returns the column id (``id`` field) of the first column found, or ``None``
    if discovery fails (non-critical — the API may still accept the task).
    """
    import logging

    logger = logging.getLogger("otask_mcp")

    try:
        client = _get_client(config)
        # Fetch all boards for the workspace; find the one matching board_id
        data = client.request("GET", f"/api/v1/ws/{ws_slug}/boards")
        boards = _extract_items(data, candidate_keys=("boards", "items", "records", "data"))
        for board in boards:
            board_id_val = board.get("id") or board.get("slug")
            if str(board_id_val) == str(board_id):
                columns = board.get("columns") or board.get("statuses") or []
                if columns and isinstance(columns, list):
                    first_col = columns[0]
                    col_id = first_col.get("id")
                    if col_id is not None:
                        logger.debug("Auto-discovered board_column_id=%s for board_id=%s", col_id, board_id)
                        return col_id
                break
    except Exception:
        logger.debug("Could not auto-discover board_column_id for board_id=%s", board_id, exc_info=True)
    return None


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
    """Create an oTask task after validating required fields locally.

    Only ``name`` is required. ``board_id``, ``board_column_id``, and
    ``end_at`` are optional — many oTask projects use simple task lists
    without kanban boards. When ``board_id`` is provided but
    ``board_column_id`` is not, the first column of the board is used
    automatically (fetched via the project boards endpoint).

    ``project_id`` accepts either a UUID string or an integer.
    """

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    # --- Validate only 'name' as required ---
    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required task create field(s): name",
            missing_fields=["name"],
        )

    # --- Auto-discover board_column_id when board_id is given without one ---
    resolved_board_column_id = board_column_id
    if board_id is not None and board_column_id is None:
        resolved_board_column_id = _auto_discover_board_column_id(
            config, resolved_ws, board_id
        )

    # --- Normalize project_id (UUID or integer) ---
    normalized_project_id = project_id
    if project_id is not None and isinstance(project_id, str):
        try:
            normalized_project_id = int(project_id)
        except ValueError:
            # Looks like a UUID — pass it through as-is
            pass

    body = _compact_params(
        {
            "name": name,
            "board_column_id": resolved_board_column_id,
            "board_id": board_id,
            "end_at": end_at,
            "comment": comment,
            "description": description,
            "priority_id": priority_id,
            "project_id": normalized_project_id,
            "custom_fields": custom_fields,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)

    result = _normalize_success(method=method, endpoint=endpoint, data=data)

    # --- Augment response with slug / URL when available ---
    if isinstance(data, dict):
        slug = data.get("slug") or data.get("data", {}).get("slug") if isinstance(data.get("data"), dict) else data.get("slug")
        if slug:
            result["task_slug"] = slug
            result["task_url"] = f"{config.base_url}/{resolved_ws}/tasks/{slug}"

    return result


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

    client = _get_client(config)
    try:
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

    client = _get_client(config)
    try:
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

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Finance tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_payments_list(
    ws_slug: str | None = None,
    project_id: int | str | None = None,
    member_id: int | str | None = None,
    category_id: int | str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
) -> dict[str, Any]:
    """List payments with optional filters (date range, project, member, category)."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/payments"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    params = _compact_params(
        {
            "project_id": project_id,
            "member_id": member_id,
            "category_id": category_id,
            "date_from": date_from,
            "date_to": date_to,
            "page": page,
            "per_page": per_page,
        }
    )
    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_payment_create(
    name: str | None = None,
    amount: float | int | str | None = None,
    type: str | None = None,
    date: str | None = None,
    project_id: int | str | None = None,
    member_id: int | str | None = None,
    category_id: int | str | None = None,
    description: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a payment."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/payments/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required payment create field(s): name",
            missing_fields=["name"],
        )

    body = _compact_params(
        {
            "name": name,
            "amount": amount,
            "type": type,
            "date": date,
            "project_id": project_id,
            "member_id": member_id,
            "category_id": category_id,
            "description": description,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_payment_update(
    payment_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
    amount: float | int | str | None = None,
    type: str | None = None,
    date: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Update a payment."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/payments/{payment_slug}/update"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, payment_slug=payment_slug)
    body = _compact_params(
        {
            "name": name,
            "amount": amount,
            "type": type,
            "date": date,
            "description": description,
        }
    )
    if not body:
        return _validation_error(method=method, endpoint=endpoint, error="Payment update body must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_payments_delete(
    payment_ids: list[int] | list[str] | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete payments (batch)."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/payments/destroy"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if not payment_ids:
        return _validation_error(method=method, endpoint=endpoint, error="payment_ids must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json={"ids": payment_ids})
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_payment_categories_list(
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """List payment categories."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/payments/categories"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_payment_category_create(
    name: str | None = None,
    type: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a payment category."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/payments/categories"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required payment category create field(s): name",
            missing_fields=["name"],
        )

    body = _compact_params({"name": name, "type": type})

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_payment_analytics(
    ws_slug: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    project_id: int | str | None = None,
) -> dict[str, Any]:
    """Get finance analytics."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/payments/analytics"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    params = _compact_params(
        {
            "date_from": date_from,
            "date_to": date_to,
            "project_id": project_id,
        }
    )
    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Storage tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_storage_browse(
    ws_slug: str | None = None,
    folder_slug: str | None = None,
) -> dict[str, Any]:
    """Browse storage (root listing or a specific folder's contents)."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    if folder_slug:
        endpoint_template = "/api/v1/ws/{ws_slug}/storages/{folder_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, folder_slug=folder_slug)
    else:
        endpoint_template = "/api/v1/ws/{ws_slug}/storages"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_storage_create_folder(
    name: str | None = None,
    ws_slug: str | None = None,
    parent_slug: str | None = None,
) -> dict[str, Any]:
    """Create a folder in storage."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/create-folder"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required storage folder create field(s): name",
            missing_fields=["name"],
        )

    body: dict[str, Any] = {"name": name}
    if parent_slug is not None:
        body["parent_id"] = parent_slug

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_storage_upload(
    file_path: str | None = None,
    ws_slug: str | None = None,
    folder_slug: str | None = None,
) -> dict[str, Any]:
    """Upload a file to storage from a local path."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    if folder_slug:
        endpoint_template = "/api/v1/ws/{ws_slug}/storages/{folder_slug}/upload"
    else:
        endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/upload"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    if folder_slug:
        endpoint = endpoint_template.format(ws_slug=resolved_ws, folder_slug=folder_slug)
    else:
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(file_path):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required storage upload field(s): file_path",
            missing_fields=["file_path"],
        )

    # Read file from local filesystem
    import os

    assert file_path is not None  # guaranteed by _is_missing check above
    expanded_path = os.path.expanduser(file_path)
    if not os.path.isfile(expanded_path):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error=f"File not found: {file_path}",
        )

    filename = os.path.basename(expanded_path)
    with open(expanded_path, "rb") as fobj:
        file_bytes = fobj.read()

    files = {"file": (filename, file_bytes)}
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, files=files)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_storage_download(
    media_slug: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Download a file from storage (returns download URL or file data)."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/{media_slug}/download"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    if _is_missing(media_slug):
        return _validation_error(
            method=method,
            endpoint=endpoint_template.format(ws_slug=resolved_ws, media_slug=""),
            error="Missing required storage download field(s): media_slug",
            missing_fields=["media_slug"],
        )
    endpoint = endpoint_template.format(ws_slug=resolved_ws, media_slug=media_slug)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_storage_rename(
    media_slug: str | None = None,
    new_name: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Rename a file or folder in storage."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/{media_slug}/editname"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)

    # Validate before formatting endpoint to avoid KeyError on media_slug
    missing: list[str] = []
    if _is_missing(media_slug):
        missing.append("media_slug")
    if _is_missing(new_name):
        missing.append("new_name")
    if missing:
        endpoint = endpoint_template.format(ws_slug=resolved_ws, media_slug=media_slug or "")
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error=f"Missing required storage rename field(s): {', '.join(missing)}",
            missing_fields=missing,
        )

    endpoint = endpoint_template.format(ws_slug=resolved_ws, media_slug=media_slug)
    body = {"name": new_name}

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_storage_delete(
    media_ids: list[int] | list[str] | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete files/folders from storage (batch)."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/destroy"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if not media_ids:
        return _validation_error(method=method, endpoint=endpoint, error="media_ids must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json={"ids": media_ids})
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# CRM Write tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_crm_contact_create(
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    company_id: int | str | None = None,
    position: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a CRM contact. ``name`` is required and maps to the API's display
    name field."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required CRM contact create field(s): name",
            missing_fields=["name"],
        )

    body = _compact_params(
        {
            "name": name,
            "email": email,
            "phone": phone,
            "company_id": company_id,
            "position": position,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_contact_update(
    contact_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    company_id: int | str | None = None,
    position: str | None = None,
) -> dict[str, Any]:
    """Update a CRM contact by slug. Pass ``name`` to update the display name."""

    method = "PATCH"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/contacts/{contact_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, contact_slug=contact_slug)
    body = _compact_params(
        {
            "name": name,
            "email": email,
            "phone": phone,
            "company_id": company_id,
            "position": position,
        }
    )
    if not body:
        return _validation_error(method=method, endpoint=endpoint, error="CRM contact update body must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_company_create(
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    website: str | None = None,
    address: str | None = None,
    description: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a CRM company. Only ``name`` is required."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/companies/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required CRM company create field(s): name",
            missing_fields=["name"],
        )

    body = _compact_params(
        {
            "name": name,
            "email": email,
            "phone": phone,
            "website": website,
            "address": address,
            "description": description,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_deal_create(
    name: str | None = None,
    funnel_id: int | str | None = None,
    status_id: int | str | None = None,
    budget: float | int | str | None = None,
    contact_id: int | str | None = None,
    company_id: int | str | None = None,
    description: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a CRM deal. ``name`` is required.

    When specifying ``funnel_id`` you **must** also provide ``status_id``
    (and vice-versa).  The ``status_id`` must be a valid stage belonging to
    the given ``funnel_id``; otherwise the API returns 404 "Этап не найден".
    """

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required CRM deal create field(s): name",
            missing_fields=["name"],
        )

    body = _compact_params(
        {
            "name": name,
            "funnel_id": funnel_id,
            "status_id": status_id,
            "budget": budget,
            "contact_id": contact_id,
            "company_id": company_id,
            "description": description,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        err = _normalize_error(exc, method=method, endpoint=endpoint)
        # Provide a helpful hint when status_id does not belong to funnel_id.
        if exc.status_code == 404 and "Этап не найден" in (exc.message or ""):
            err["error"] = (
                exc.message
                + " — verify that status_id belongs to the specified funnel_id."
            )
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_deal_get(deal_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """Fetch a single CRM deal by slug."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, deal_slug=deal_slug)
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_deal_update(
    deal_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
    funnel_id: int | str | None = None,
    status_id: int | str | None = None,
    budget: float | int | str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Update a CRM deal by slug."""

    method = "PATCH"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, deal_slug=deal_slug)
    body = _compact_params(
        {
            "name": name,
            "funnel_id": funnel_id,
            "status_id": status_id,
            "budget": budget,
            "description": description,
        }
    )
    if not body:
        return _validation_error(method=method, endpoint=endpoint, error="CRM deal update body must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Clients tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_clients_list(
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    """List clients with optional pagination and search filters."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/clients"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    params = _compact_params(
        {
            "page": page,
            "per_page": per_page,
            "search": search,
        }
    )
    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_client_create(
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    company_name: str | None = None,
    description: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a client. Only ``name`` is required."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/clients/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required client create field(s): name",
            missing_fields=["name"],
        )

    body = _compact_params(
        {
            "name": name,
            "email": email,
            "phone": phone,
            "company_name": company_name,
            "description": description,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_client_update(
    client_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    company_name: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Update a client by slug."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/clients/{client_slug}/update"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, client_slug=client_slug)
    body = _compact_params(
        {
            "name": name,
            "email": email,
            "phone": phone,
            "company_name": company_name,
            "description": description,
        }
    )
    if not body:
        return _validation_error(method=method, endpoint=endpoint, error="Client update body must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Knowledge Base tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_articles_list(ws_slug: str | None = None) -> dict[str, Any]:
    """List knowledge base articles in a workspace."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/articles"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Reports tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_report_members(
    date_from: str | None = None,
    date_to: str | None = None,
    member_ids: list[int | str] | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Generate a report by members for a given date range."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/reports/members"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params(
        {
            "date_from": date_from,
            "date_to": date_to,
            "member_ids": member_ids,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_report_projects(
    date_from: str | None = None,
    date_to: str | None = None,
    project_ids: list[int | str] | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Generate a report by projects for a given date range."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/reports/projects"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params(
        {
            "date_from": date_from,
            "date_to": date_to,
            "project_ids": project_ids,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_report_tasks(
    date_from: str | None = None,
    date_to: str | None = None,
    project_ids: list[int | str] | None = None,
    member_ids: list[int | str] | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Generate a report by tasks for a given date range."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/reports/tasks"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params(
        {
            "date_from": date_from,
            "date_to": date_to,
            "project_ids": project_ids,
            "member_ids": member_ids,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_report_subtasks(
    task_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Generate a subtask report for a specific task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/reports/tasks/{task_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json={})
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Knowledge Base write tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_article_get(
    article_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Fetch a single knowledge base article by slug."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, article_slug=article_slug)
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_article_create(
    name: str | None = None,
    content: str | None = None,
    parent_id: int | str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a knowledge base article. Only ``name`` is required."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/articles"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required article create field(s): name",
            missing_fields=["name"],
        )

    body = _compact_params(
        {
            "name": name,
            "content": content,
            "parent_id": parent_id,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_article_update(
    article_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
    content: str | None = None,
) -> dict[str, Any]:
    """Update a knowledge base article by slug. At least one of ``name`` or ``content`` is required."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}/update"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, article_slug=article_slug)
    body = _compact_params(
        {
            "name": name,
            "content": content,
        }
    )
    if not body:
        return _validation_error(method=method, endpoint=endpoint, error="Article update body must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_article_delete(
    article_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete a knowledge base article by slug."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}/delete"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, article_slug=article_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Team/Workspace tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_members_list(
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    """List workspace members (paginated)."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    params = _compact_params({"page": page, "per_page": per_page, "search": search})
    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_member_get(
    member_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Get detailed info for a workspace member."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/{member_id}/info"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, member_id=member_id)
    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_member_invite(
    emails: list[str],
    ws_slug: str | None = None,
    role_id: int | str | None = None,
) -> dict[str, Any]:
    """Invite users to a workspace by email."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/invite"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    if not emails:
        return _validation_error(method=method, endpoint=endpoint, error="emails must not be empty")
    body = _compact_params({"emails": emails, "role_id": role_id})

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_member_change_role(
    member_id: int | str,
    role_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Change a workspace member's role."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/change-role"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json={"member_id": member_id, "role_id": role_id})
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_member_remove(
    member_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Remove a member from a workspace."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/{member_id}/destroy"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, member_id=member_id)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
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


@mcp.tool()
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


@mcp.tool()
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


@mcp.tool()
def otask_task_timer_start(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """Start the timer on an oTask task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/start-timer"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_timer_stop(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """Stop the timer on an oTask task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/stop-timer"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_intervals(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """Get time tracking intervals for an oTask task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/get"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_interval_add(
    task_slug: str,
    start_at: str | None = None,
    end_at: str | None = None,
    comment: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Add a manual time interval to an oTask task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    body = _compact_params({"start_at": start_at, "end_at": end_at, "comment": comment})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_files_list(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """List files attached to an oTask task."""

    method = "PUT"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/get"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_file_upload(
    task_slug: str,
    file_path: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Upload a local file to an oTask task."""

    import mimetypes
    from pathlib import Path as _Path

    method = "PUT"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    local = _Path(file_path)
    if not local.is_file():
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error=f"File not found: {file_path}",
        )

    filename = local.name
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    file_bytes = local.read_bytes()

    client = _get_client(config)
    try:
        data = client.request(
            method,
            endpoint,
            files={"file": (filename, file_bytes, content_type)},
        )
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_calendar(
    ws_slug: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict[str, Any]:
    """Get weekly task calendar for an oTask workspace."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/calendar"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    params = _compact_params({"date_from": date_from, "date_to": date_to})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, params=params or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_delete(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
    """Delete an oTask task permanently."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/destroy"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Project CRUD tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_project_create(
    name: str | None = None,
    description: str | None = None,
    status_id: int | str | None = None,
    member_ids: list[int] | list[str] | None = None,
    board_id: int | str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a new oTask project in a workspace."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required project create field(s): name",
            missing_fields=["name"],
        )

    body = _compact_params(
        {
            "name": name,
            "description": description,
            "status_id": status_id,
            "member_ids": member_ids,
            "board_id": board_id,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_update(
    project_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Update an oTask project's name and/or description."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    body = _compact_params(
        {
            "name": name,
            "description": description,
        }
    )
    if not body:
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Project update body must not be empty",
        )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_close(
    project_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Close an oTask project."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/close"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json={})
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_delete(
    project_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete an oTask project permanently."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/destroy"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json={})
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_statistics(
    project_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Fetch statistics for an oTask project."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/statistics"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_tasks(
    project_slug: str,
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
) -> dict[str, Any]:
    """List tasks belonging to an oTask project."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    params = _compact_params(
        {
            "page": page,
            "per_page": per_page,
        }
    )
    client = _get_client(config)
    data, err = _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_summary(
    project_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Fetch a summary of an oTask project."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/summary"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_update_tags(
    project_slug: str,
    ws_slug: str | None = None,
    tag_ids: list[int] | list[str] | None = None,
) -> dict[str, Any]:
    """Update tags on an oTask project."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-tags"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    body = _compact_params(
        {
            "tag_ids": tag_ids,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Board CRUD tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_board_create(
    project_slug: str,
    name: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a new board in an oTask project."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required board create field(s): name",
            missing_fields=["name"],
        )

    body = _compact_params(
        {
            "name": name,
        }
    )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_board_update(
    project_slug: str,
    board_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """Update an oTask board's name."""

    method = "PATCH"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(
        ws_slug=resolved_ws, project_slug=project_slug, board_slug=board_slug
    )

    body = _compact_params(
        {
            "name": name,
        }
    )
    if not body:
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Board update body must not be empty",
        )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_board_delete(
    project_slug: str,
    board_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete an oTask board permanently."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(
        ws_slug=resolved_ws, project_slug=project_slug, board_slug=board_slug
    )

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_board_tasks(
    project_slug: str,
    board_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """List tasks on an oTask board."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(
        ws_slug=resolved_ws, project_slug=project_slug, board_slug=board_slug
    )

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# CRM Funnels CRUD
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_crm_funnel_create(
    name: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a new CRM funnel in a workspace."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required field: name",
            missing_fields=["name"],
        )

    body = {"name": name}
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_funnel_update(
    funnel: int | str,
    ws_slug: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """Update a CRM funnel's name."""

    method = "PATCH"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)

    body = _compact_params({"name": name})
    if not body:
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="CRM funnel update body must not be empty",
        )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_funnel_delete(
    funnel: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete a CRM funnel permanently."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# CRM Funnel Statuses CRUD
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_crm_funnel_status_create(
    funnel: int | str,
    name: str | None = None,
    ws_slug: str | None = None,
    color: str | None = None,
) -> dict[str, Any]:
    """Create a new status in a CRM funnel."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, funnel=funnel)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required field: name",
            missing_fields=["name"],
        )

    body = _compact_params({"name": name, "color": color})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_funnel_status_update(
    funnel: int | str,
    status: int | str,
    ws_slug: str | None = None,
    name: str | None = None,
    color: str | None = None,
) -> dict[str, Any]:
    """Update a CRM funnel status's name and/or color."""

    method = "PATCH"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(
        ws_slug=resolved_ws, funnel=funnel, status=status
    )

    body = _compact_params({"name": name, "color": color})
    if not body:
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="CRM funnel status update body must not be empty",
        )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_crm_funnel_status_delete(
    funnel: int | str,
    status: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete a CRM funnel status permanently."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(
        ws_slug=resolved_ws, funnel=funnel, status=status
    )

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Task Custom Fields CRUD
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_custom_fields_create(
    name: str | None = None,
    type: str | None = None,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Create a new custom field for tasks.

    ``type`` must be one of: text, number, select, multiselect, date, checkbox.
    """

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required field: name",
            missing_fields=["name"],
        )
    if _is_missing(type):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required field: type",
            missing_fields=["type"],
        )

    allowed_types = {"text", "number", "select", "multiselect", "date", "checkbox"}
    if type not in allowed_types:
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error=f"Invalid type '{type}'; must be one of: {', '.join(sorted(allowed_types))}",
        )

    body = {"name": name, "type": type}
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_custom_field_update(
    field_id: int | str,
    ws_slug: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """Update a task custom field's name."""

    method = "PUT"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, field_id=field_id)

    body = _compact_params({"name": name})
    if not body:
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Custom field update body must not be empty",
        )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_custom_field_delete(
    field_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete a task custom field permanently."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, field_id=field_id)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_custom_field_option_create(
    field_id: int | str,
    value: str | None = None,
    ws_slug: str | None = None,
    color: str | None = None,
) -> dict[str, Any]:
    """Create a new option for a select/multiselect custom field."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}/options"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, field_id=field_id)

    if _is_missing(value):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required field: value",
            missing_fields=["value"],
        )

    body = _compact_params({"value": value, "color": color})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_custom_field_option_delete(
    field_id: int | str,
    option_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete an option from a select/multiselect custom field."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}/options/{option_id}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(
        ws_slug=resolved_ws, field_id=field_id, option_id=option_id
    )

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Tags CRUD
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_tag_create(
    name: str | None = None,
    ws_slug: str | None = None,
    color: str | None = None,
    model_type: str | None = None,
) -> dict[str, Any]:
    """Create a new tag in a workspace.

    model_type is required by the oTask API. One of:
      "Task", "Project", "CrmDeal", "CrmContact", "CrmCompany", "CrmTask"
    Shorthand forms (e.g. "Task") are auto-expanded to full class paths.
    """

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tags/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required field: name",
            missing_fields=["name"],
        )

    # Expand shorthand model_type to full class path
    _MODEL_SHORTCUTS = {
        "Task": "App\\Models\\Task",
        "Project": "App\\Models\\Project",
        "CrmDeal": "App\\Models\\CrmDeal",
        "CrmContact": "App\\Models\\CrmContact",
        "CrmCompany": "App\\Models\\CrmCompany",
        "CrmTask": "App\\Models\\CrmTask",
    }
    resolved_model = _MODEL_SHORTCUTS.get(model_type or "", model_type)
    if _is_missing(resolved_model):
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Missing required field: model_type. Use one of: Task, Project, CrmDeal, CrmContact, CrmCompany, CrmTask",
            missing_fields=["model_type"],
        )

    body = _compact_params({"name": name, "color": color, "model_type": resolved_model})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_tag_update(
    tag_id: int | str,
    ws_slug: str | None = None,
    name: str | None = None,
    color: str | None = None,
) -> dict[str, Any]:
    """Update a tag's name and/or color."""

    method = "PUT"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/update"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, tag_id=tag_id)

    body = _compact_params({"name": name, "color": color})
    if not body:
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Tag update body must not be empty",
        )

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_tag_delete(
    tag_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete a tag permanently."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/destroy"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, tag_id=tag_id)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Task meta-operation tools
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_task_duplicate(
    task_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Duplicate an existing oTask task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/duplicate"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_move(
    task_slug: str,
    board_column_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Move an oTask task to a different kanban column."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    body = _compact_params({"board_column_id": board_column_id})

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_archive(
    task_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Archive an oTask task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/in-archive"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_set_parent(
    task_slug: str,
    parent_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Set the parent task for an oTask task (create subtask relationship)."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/parent"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    body = _compact_params({"parent_slug": parent_slug})

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_set_reminder(
    task_slug: str,
    remind_at: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Set a reminder on an oTask task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    body = _compact_params({"remind_at": remind_at})

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_remove_reminder(
    task_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Remove a reminder from an oTask task."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_month_calendar(
    month: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Get monthly task calendar for an oTask workspace (format: YYYY-MM)."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/month-calendar"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)
    params = _compact_params({"month": month})

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, params=params or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_kanban_list(
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """List kanban columns/stages for an oTask workspace."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/kanbans"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_kanban_tags(ws_slug: str | None = None) -> dict[str, Any]:
    """List tags available on kanban boards in a workspace."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/kanbans/tags"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_kanban_tasks(
    ws_slug: str | None = None,
    project_slug: str | None = None,
    board_slug: str | None = None,
) -> dict[str, Any]:
    """Fetch tasks for kanban board view. Requires paid plan (kanbans module)."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/kanbans/tasks"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params({"project_slug": project_slug, "board_slug": board_slug})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_tag_change_position(
    tag_id: int | str,
    position: float | int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Change the position/order of a tag in lists."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/change-position"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, tag_id=tag_id)

    body = {"position": position}
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Import / Export
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_tasks_export(
    ws_slug: str | None = None,
    project_slug: str | None = None,
    format: str | None = None,
) -> dict[str, Any]:
    """Export tasks from a workspace."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/export"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params({"project_slug": project_slug, "format": format})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_tasks_import_example(ws_slug: str | None = None) -> dict[str, Any]:
    """Download an example CSV for task import."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/example-import"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_projects_export(
    ws_slug: str | None = None,
    format: str | None = None,
) -> dict[str, Any]:
    """Export projects from a workspace."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/export"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params({"format": format})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_projects_import_example(ws_slug: str | None = None) -> dict[str, Any]:
    """Download an example CSV for project import."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/example-import"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Task advanced: columns, checklists, recurring, search, media, list views
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_task_columns(ws_slug: str | None = None) -> dict[str, Any]:
    """List task columns (custom board columns) for a workspace."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_column_create(
    name: str | None = None,
    ws_slug: str | None = None,
    color: str | None = None,
) -> dict[str, Any]:
    """Create a task board column."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    if _is_missing(name):
        return _validation_error(method=method, endpoint=endpoint, error="Missing required field: name", missing_fields=["name"])

    body = _compact_params({"name": name, "color": color})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_column_update(
    task_column_id: int | str,
    ws_slug: str | None = None,
    name: str | None = None,
    color: str | None = None,
) -> dict[str, Any]:
    """Update a task board column."""

    method = "PUT"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns/{task_column_id}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_column_id=task_column_id)

    body = _compact_params({"name": name, "color": color})
    if not body:
        return _validation_error(method=method, endpoint=endpoint, error="Update body must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_column_delete(
    task_column_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete a task board column."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns/{task_column_id}"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_column_id=task_column_id)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_checklist_change_status(
    task_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Toggle a task checklist item status."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/check/change-status"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_update_recurring(
    task_slug: str,
    ws_slug: str | None = None,
    recurring: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Set up or update recurring settings for a task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-recurring"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    body = _compact_params({"recurring": recurring} if recurring else {})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_disable_recurring(
    task_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Disable recurring for a task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/disable-recurring"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_search_within(
    task_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Search subtasks/items within a specific task."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/search"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_media_download(
    task_slug: str,
    media_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Get download info for a media attachment on a task."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/media/{media_slug}/download"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug, media_slug=media_slug)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_update_picture(
    task_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Update the cover picture for a task."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-picture"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_list_get(
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
) -> dict[str, Any]:
    """Get tasks using the detailed list endpoint (POST-based list with richer data)."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params({"page": page, "per_page": per_page})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_list_get_more(
    ws_slug: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
) -> dict[str, Any]:
    """Paginate further into the tasks list (load more)."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get-more"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params({"page": page, "per_page": per_page})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_list_get_children(
    ws_slug: str | None = None,
    task_slug: str | None = None,
) -> dict[str, Any]:
    """Get child subtasks for tasks in list view."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get-children"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params({"task_slug": task_slug})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_task_move_calendar(
    task_slug: str,
    ws_slug: str | None = None,
    date: str | None = None,
) -> dict[str, Any]:
    """Move a task to a different date on the calendar."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move-calendar"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

    body = _compact_params({"date": date})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Project Notes, Media, Applications, Payments
# ---------------------------------------------------------------------------


@mcp.tool()
def otask_project_notes(
    project_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """List notes attached to a project."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_note_create(
    project_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
    text: str | None = None,
) -> dict[str, Any]:
    """Create a note in a project."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    body = _compact_params({"name": name, "text": text})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_note_update(
    project_slug: str,
    note_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
    text: str | None = None,
) -> dict[str, Any]:
    """Update a project note."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug, note_slug=note_slug)

    body = _compact_params({"name": name, "text": text})
    if not body:
        return _validation_error(method=method, endpoint=endpoint, error="Update body must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_note_delete(
    project_slug: str,
    note_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Delete a project note."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/destroy"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug, note_slug=note_slug)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_media(
    project_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """List media files in a project."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/media"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_media_create_folder(
    project_slug: str,
    ws_slug: str | None = None,
    name: str | None = None,
    parent_id: int | str | None = None,
) -> dict[str, Any]:
    """Create a folder inside a project's media storage."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/media/create-folder"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    body = _compact_params({"name": name, "parent_id": parent_id})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_media_destroy(
    project_slug: str,
    ws_slug: str | None = None,
    media_ids: list[int | str] | None = None,
) -> dict[str, Any]:
    """Delete media items from a project."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/media/destroy"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    body = _compact_params({"ids": media_ids} if media_ids else {})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_applications(
    project_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """List applications (custom app tabs) in a project."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/applications"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_payments(
    project_slug: str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """List payments associated with a project."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/payments"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_payment_create(
    project_slug: str,
    ws_slug: str | None = None,
    amount: float | int | None = None,
    description: str | None = None,
    date: str | None = None,
) -> dict[str, Any]:
    """Create a payment in a project."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/create"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    body = _compact_params({"amount": amount, "description": description, "date": date})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_update_description(
    project_slug: str,
    ws_slug: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Update the description of a project."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    body = _compact_params({"description": description})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_project_update_pinned(
    project_slug: str,
    ws_slug: str | None = None,
    pinned: bool | int | None = None,
) -> dict[str, Any]:
    """Pin or unpin a project."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-pinned"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

    body = _compact_params({"pinned": pinned})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


# ---------------------------------------------------------------------------
# Users & Members
# ---------------------------------------------------------------------------


@mcp.tool()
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


@mcp.tool()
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


@mcp.tool()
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


@mcp.tool()
def otask_member_info(
    member_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Get detailed info about a workspace member."""

    method = "GET"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/info"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

    client = _get_client(config)
    data, err = _do_request(client, config, method, endpoint)
    if err is not None:
        return err
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_member_update(
    member_id: int | str,
    ws_slug: str | None = None,
    role_id: int | str | None = None,
) -> dict[str, Any]:
    """Update a workspace member (e.g. change role)."""

    method = "PUT"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/update"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

    body = _compact_params({"role_id": role_id})
    if not body:
        return _validation_error(method=method, endpoint=endpoint, error="Update body must not be empty")

    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_member_destroy(
    member_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Remove a member from the workspace."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/destroy"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_member_cancel_invite(
    member_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Cancel a pending workspace invitation."""

    method = "DELETE"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/cancel"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_member_accept(
    member_id: int | str,
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Accept a workspace invitation."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/accept"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_members_export(
    ws_slug: str | None = None,
) -> dict[str, Any]:
    """Export workspace members list."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/members/export"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    client = _get_client(config)
    try:
        data = client.request(method, endpoint)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_payments_export(
    ws_slug: str | None = None,
    format: str | None = None,
) -> dict[str, Any]:
    """Export payments from a workspace."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/payments/export"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params({"format": format})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=data)


@mcp.tool()
def otask_clients_export(
    ws_slug: str | None = None,
    format: str | None = None,
) -> dict[str, Any]:
    """Export clients from a workspace."""

    method = "POST"
    config = _config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    endpoint_template = "/api/v1/ws/{ws_slug}/clients/export"
    if not resolved_ws:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(ws_slug=resolved_ws)

    body = _compact_params({"format": format})
    client = _get_client(config)
    try:
        data = client.request(method, endpoint, json=body or None)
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
    client = _get_client(config)
    try:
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
    apply_tool_profile(mcp)
    mcp.run()
