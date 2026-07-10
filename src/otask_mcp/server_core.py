"""Shared runtime helpers for oTask MCP tool handlers.

Extracted from ``server.py`` so tool modules can import explicitly instead of
using the helpers=globals() service-locator pattern.
"""

from __future__ import annotations

import re
import time
import uuid
from contextlib import suppress
from typing import Any

import httpx

from .client import OtaskAPIError, OtaskClient
from .config import OtaskConfig
from .structured_logging import ensure_correlation_id, log_tool_event, mask_ws_slug
from .tracing import get_tracer
from .utils.read_cache import _make_cache_key, get_read_cache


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
    "/boards",
    "/payments",
    "/finance",
    "/clients",
)

_FEATURE_GATED_BODY_HINTS = (
    "неизвестный тип",
    "module unavailable",
    "feature unavailable",
    # Plan phrases are intentionally duplicated from _PLAN_RESTRICTED_BODY_HINTS:
    # this matcher handles 404s, while plan_restricted applies only to 403s.
    "not available for your plan",
    "тариф",
)

_PLAN_RESTRICTED_BODY_HINTS = (
    "not available for your plan",
    "тариф",
    "plan restriction",
)

# Only list tools verified in the registered tool map belong here. Deep nested
# CRM paths intentionally fall back to the generic `otask_crm_*` guidance.
_CRM_COLLECTION_LIST_TOOLS = {
    "companies": "otask_crm_companies_list",
    "contacts": "otask_crm_contacts_list",
    "funnels": "otask_crm_funnels_list",
    "tasks": "otask_crm_tasks_list",
}


def _is_plan_restricted_403(body: Any) -> bool:
    """Return plan/restriction body evidence; call only for HTTP 403 responses."""
    if body is None:
        return False
    body_text = str(body).casefold()
    return any(hint in body_text for hint in _PLAN_RESTRICTED_BODY_HINTS)

def _is_feature_unavailable_404(*, status_code: int | None, endpoint: str, body: Any) -> bool:
    """Classify 404 responses that likely come from feature-gated modules.

    oTask can return 404 for unavailable paid modules (for example, kanban),
    which is operationally different from a missing record.
    """

    if status_code != 404:
        return False

    endpoint_text = endpoint.rstrip("/").casefold()
    # Narrow collection-route matching: endpoint must end with the hint
    # (e.g. /clients not /clients/123) to avoid classifying resource
    # paths as feature-unavailable.
    for hint in _FEATURE_GATED_ENDPOINT_HINTS:
        if not endpoint_text.endswith(hint):
            continue
        # Project-scoped boards belong to a project resource. Their 404 should
        # retain project/board lookup guidance instead of claiming a plan
        # restriction solely because the path ends in ``/boards``.
        if hint == "/boards" and "/projects/" in endpoint_text:
            continue
        return True

    # This is a project resource route, not the workspace-level boards module.
    # Keep project/board lookup guidance even when the API body mentions a plan.
    if "/projects/" in endpoint_text and endpoint_text.endswith("/boards"):
        return False

    body_text = str(body).casefold()
    return any(hint in body_text for hint in _FEATURE_GATED_BODY_HINTS)

def _error_code_for_endpoint(status_code: int | None, endpoint: str, *, body: Any = None) -> str:
    """Map HTTP status + endpoint/body to stable MCP error codes."""

    if status_code == 403 and _is_plan_restricted_403(body=body):
        return "plan_restricted"
    if _is_feature_unavailable_404(status_code=status_code, endpoint=endpoint, body=body):
        return "feature_unavailable"
    if status_code == 500 and "/storages" in endpoint.casefold():
        return "upstream_error"
    if status_code == 404:
        return "not_found"
    if status_code == 422:
        return "validation_failed"
    if status_code == 429:
        return "rate_limited"
    if status_code in {401, 403}:
        return "forbidden"
    return "request_failed"

_WS_SLUG_IN_PATH = re.compile(r"/ws/([^/]+)")


def _not_found_hint_and_alternative(*, endpoint: str, error_code: str) -> tuple[str | None, str | None]:
    """Return contextual hint/alternative_tool for HTTP 404 not_found errors."""

    if error_code != "not_found":
        return None, None

    ep = endpoint.casefold()
    ws_match = _WS_SLUG_IN_PATH.search(endpoint)
    if ws_match is not None:
        ws_part = ws_match.group(1)
        if validate_ws_slug(ws_part) is not None:
            return (
                f"Invalid ws_slug {ws_part!r}: must be a workspace UUID from otask_teams_list, "
                "not the workspace display name.",
                "otask_teams_list",
            )

    if "/crm/" in ep:
        crm_part = ep.split("/crm/", 1)[-1]
        crm_resource = crm_part.split("/", 1)[0] if "/" in crm_part else crm_part
        list_tool = _CRM_COLLECTION_LIST_TOOLS.get(crm_resource)
        if list_tool is not None:
            return (
                f"CRM {crm_resource} not found. Verify identifier with {list_tool}.",
                list_tool,
            )
        return (
            f"CRM {crm_resource} not found. Verify identifier with otask_crm_* tools.",
            None,
        )

    if "/projects/" in ep:
        if "/boards" in ep or "/board" in ep:
            return (
                "Project board read endpoints may return 404 on plan-gated workspaces while boards "
                "are still auto-created on project/task create. Check _meta.board on "
                "otask_project_create / otask_task_create, or otask_help(topic='boards').",
                "otask_project_create",
            )
        return (
            "Project not found. Verify project_slug or project_id via otask_projects_list.",
            "otask_projects_list",
        )

    if "/tasks/" in ep:
        return (
            "Task not found. Verify task_slug from otask_tasks_list or otask_task_get.",
            "otask_tasks_list",
        )

    if "/document/" in ep or "/articles/" in ep:
        return (
            "Article not found. Verify slug via otask_articles_list.",
            "otask_articles_list",
        )

    if ws_match is not None:
        rest = endpoint.split("/ws/", 1)[-1]
        segments = [segment for segment in rest.split("/") if segment]
        if len(segments) <= 1:
            return (
                "Workspace not found. Use the UUID slug from otask_teams_list — not the display name.",
                "otask_teams_list",
            )

    return (
        "Resource not found. Verify identifiers with the matching list/get tool.",
        None,
    )


def _normalize_error(error: OtaskAPIError, *, method: str, endpoint: str) -> dict[str, Any]:
    """Wrap a normalized client error with endpoint metadata.

    Adds contextual ``hint`` and ``alternative_tool`` fields for common
    error codes so agents can self-correct instead of assuming MCP is broken.
    """

    error_code = _error_code_for_endpoint(error.status_code, endpoint, body=error.body)
    message = error.message
    if error_code == "plan_restricted":
        message = "Endpoint restricted by current oTask plan"
    elif error_code == "feature_unavailable":
        message = "Feature unavailable in current oTask plan/workspace"
    elif error_code == "upstream_error":
        message = "oTask API server error (upstream)"

    hint: str | None = None
    alternative_tool: str | None = None

    if error_code == "plan_restricted":
        hint = (
            "This endpoint requires a different oTask plan or subscription level. "
            "Check your workspace plan at otask_workspace_overview."
        )
        alternative_tool = "otask_workspace_overview"
    elif error.status_code == 403:
        hint = (
            "This endpoint may require owner/admin role. "
            "Try otask_workspace_overview for accessible summary."
        )
        alternative_tool = "otask_workspace_overview"
    elif error_code == "feature_unavailable" and "/clients" in endpoint:
        hint = (
            "The legacy /clients API route is unavailable in this workspace. "
            "Use CRM companies instead."
        )
        alternative_tool = "otask_crm_company"
    elif error_code == "upstream_error" and "/storages" in endpoint:
        hint = (
            "Storage endpoint returned HTTP 500 from oTask API. "
            "This is an upstream server issue, not an MCP request-mapping bug. "
            "See docs/troubleshooting.md#storage-upstream-500."
        )
    elif error.status_code == 404 and "/ws/" in endpoint:
        nf_hint, nf_alt = _not_found_hint_and_alternative(endpoint=endpoint, error_code=error_code)
        if nf_hint is not None:
            hint = nf_hint
        if nf_alt is not None:
            alternative_tool = nf_alt
    elif error.status_code == 422 and "/tasks/create" in endpoint.casefold():
        body_text = str(error.body).casefold()
        if any(token in body_text for token in ("проект", "project", "выберите")):
            hint = (
                "project_id is required when the workspace has no default project. "
                "Call otask_project_create first, then pass project_id from the response. "
                "See otask_help(topic='create-task')."
            )
            alternative_tool = "otask_project_create"
        else:
            required_hints = ("required", "обязател", "не найден")
            if any(h in body_text for h in required_hints):
                hint = (
                    "API requires specific fields. "
                    "Use otask_task_patch with merge=True for safe partial updates."
                )
                alternative_tool = "otask_task_patch"
    elif error.status_code == 422:
        body_text = str(error.body).casefold()
        required_hints = ("required", "обязател", "не найден")
        if any(h in body_text for h in required_hints):
            hint = (
                "API requires specific fields. "
                "Use otask_task_patch with merge=True for safe partial updates."
            )
            alternative_tool = "otask_task_patch"

    extra: dict[str, Any] = {}
    if hint is not None:
        extra["hint"] = hint
    if alternative_tool is not None:
        extra["alternative_tool"] = alternative_tool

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
        **extra,
    )

def validate_ws_slug(slug: str) -> str | None:
    """Return an error message when ``slug`` is not a workspace UUID, else ``None``."""

    text = slug.strip()
    if not text:
        return "ws_slug must not be empty"
    try:
        uuid.UUID(text)
    except ValueError:
        return (
            f"ws_slug must be a workspace UUID (got {text!r}). "
            "Human-readable workspace names are not accepted. "
            "Use otask_teams_list to copy the UUID slug."
        )
    return None


def _missing_ws_error(*, method: str, endpoint: str) -> dict[str, Any]:
    return _make_error(
        "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured",
        detail={"method": method.upper(), "endpoint": endpoint},
        method=method.upper(),
        endpoint=endpoint,
        error_code="missing_ws_slug",
    )


def _invalid_ws_slug_error(
    *,
    method: str,
    endpoint: str,
    slug: str,
    message: str | None = None,
) -> dict[str, Any]:
    """Return a local validation error for non-UUID workspace slugs (no HTTP)."""

    error_text = message or validate_ws_slug(slug) or (
        f"ws_slug must be a workspace UUID (got {slug!r})."
    )
    return _validation_error(
        method=method,
        endpoint=endpoint,
        error=error_text,
        error_code="invalid_ws_slug",
        hint=(
            "Copy ws_slug from otask_teams_list — not the workspace display name."
        ),
        alternative_tool="otask_teams_list",
    )


def _require_ws_slug(
    config: OtaskConfig,
    ws_slug: str | None,
    *,
    method: str,
    endpoint: str,
) -> tuple[str | None, dict[str, Any] | None]:
    """Resolve workspace slug, require presence, and validate UUID format before HTTP."""

    resolved = _resolve_ws_slug(config, ws_slug)
    if not resolved:
        return None, _missing_ws_error(method=method, endpoint=endpoint)
    validation_error = validate_ws_slug(resolved)
    if validation_error:
        return None, _invalid_ws_slug_error(
            method=method,
            endpoint=endpoint,
            slug=resolved,
            message=validation_error,
        )
    return resolved, None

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

# Workspace human-readable name → UUID slug aliases (#010).
_WORKSPACE_NAME_ALIASES: dict[str, str] = {
    "test workspace": "866076a5-0711-4045-8b42-00d5b1e6f70c",
}


def _resolve_ws_slug(config: OtaskConfig, ws_slug: str | None) -> str | None:
    """Use explicit workspace slug, or fall back to OTASK_DEFAULT_WS_SLUG.

    For missing/invalid slug handling before HTTP, prefer ``_require_ws_slug``.

    Accepts workspace name aliases (e.g. ``"test workspace"`` → UUID) in addition
    to raw UUIDs.  Callers that need to see whether an alias was applied can
    inspect ``_check_ws_slug_alias``.
    """

    if ws_slug:
        slug_lower = ws_slug.strip().casefold()
        if slug_lower in _WORKSPACE_NAME_ALIASES:
            return _WORKSPACE_NAME_ALIASES[slug_lower]
    return ws_slug or config.default_ws_slug


def _check_ws_slug_alias(raw_slug: str | None) -> str | None:
    """Return the workspace display name that ``raw_slug`` was aliased from, or ``None``."""
    if not raw_slug:
        return None
    slug_lower = raw_slug.strip().casefold()
    if slug_lower in _WORKSPACE_NAME_ALIASES:
        return raw_slug.strip()
    return None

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


def _extract_compact_pagination(data: Any) -> dict[str, Any]:
    """Extract normalized pagination keys from common oTask response/meta shapes."""

    if not isinstance(data, dict):
        return {}

    pools: list[dict[str, Any]] = [data]
    nested_data = data.get("data")
    if isinstance(nested_data, dict):
        pools.append(nested_data)

    for pool in tuple(pools):
        meta = pool.get("meta")
        if isinstance(meta, dict):
            pools.append(meta)
        pagination = pool.get("pagination")
        if isinstance(pagination, dict):
            pools.append(pagination)

    aliases: dict[str, tuple[str, ...]] = {
        "page": ("page", "current_page"),
        "per_page": ("per_page", "page_size"),
        "total": ("total", "total_count", "count"),
        "last_page": ("last_page", "pages", "total_pages"),
        "has_more": ("has_more", "has_next", "more"),
    }

    normalized: dict[str, Any] = {}
    for out_key, candidates in aliases.items():
        for pool in pools:
            for candidate in candidates:
                if candidate in pool:
                    normalized[out_key] = pool[candidate]
                    break
            if out_key in normalized:
                break

    links = data.get("links")
    if "has_more" not in normalized and isinstance(links, dict) and "next" in links:
        normalized["has_more"] = links.get("next") is not None

    return normalized

def _coerce_compact_ref(value: Any) -> dict[str, Any] | None:
    """Return ``{'id', 'name'}`` for dict/str/int values, else ``None``."""

    if value is None:
        return None
    if isinstance(value, dict):
        compact = _pick_name(value)
        if isinstance(compact, dict) and (compact.get("id") is not None or compact.get("name")):
            return compact
        return None
    if isinstance(value, (str, int)):
        return {"id": None, "name": str(value)}
    return None


def _first_compact_ref(task: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any] | None:
    """Return first compact ref available under one of ``keys``."""

    for key in keys:
        if key in task:
            compact = _coerce_compact_ref(task.get(key))
            if compact is not None:
                return compact
    return None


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

    status = _first_compact_ref(task, ("status", "task_status", "board_status", "stage", "state"))
    column = _first_compact_ref(
        task,
        (
            "column",
            "board_column",
            "task_column",
            "kanban_column",
            "column_value",
            "column_name",
            "status_column",
        ),
    )

    return {
        "id": task.get("id"),
        "slug": task.get("slug"),
        "title": task.get("name") or task.get("title"),
        "end_at": task.get("end_at"),
        "localtz_end_at": task.get("localtz_end_at"),
        "board_column_id": task.get("board_column_id"),
        "status": status,
        "column": column,
        "column_name": column.get("name") if isinstance(column, dict) else task.get("column_name"),
        "status_name": status.get("name") if isinstance(status, dict) else None,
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

async def _do_request(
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

    cid = ensure_correlation_id(correlation_id, request_kwargs.get("params"), request_kwargs.get("json"))
    ws_in_path = _extract_ws_slug_from_endpoint(endpoint)
    if ws_in_path is not None:
        validation_error = validate_ws_slug(ws_in_path)
        if validation_error:
            return None, _invalid_ws_slug_error(
                method=method,
                endpoint=endpoint,
                slug=ws_in_path,
                message=validation_error,
            )

    started_at = time.perf_counter()
    tracer = get_tracer()
    try:
        with tracer.start_as_current_span(
            "otask.api.request",
            attributes={
                "http.method": method,
                "http.route": endpoint,
                "ws.slug": mask_ws_slug(ws_slug),
                "tool.name": tool_name or "",
                "correlation.id": cid,
            },
        ) as span:
            data = await client.request(method, endpoint, **request_kwargs)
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
    with suppress(Exception):
        span.set_attribute("http.status_code", 200)
        span.set_attribute("duration_ms", duration_ms)
    return data, None

async def _post_json(endpoint: str, *, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Perform a POST request with a JSON body and return a normalized tool result."""

    from otask_mcp import server as _runtime

    method = "POST"
    config = _runtime._config_factory()
    client = _runtime._get_client(config)
    data, err = await _do_request(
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
    }
    if include_raw:
        compact_data["raw"] = data
    result = _normalize_success(method=method, endpoint=endpoint, data=compact_data)
    meta = _extract_response_meta(data)
    if meta:
        result["_meta"] = meta
    return result


async def _cached_list_call(
    tool_name: str,
    ws_slug: str,
    params: dict[str, Any],
    fetch_coro: Any,
) -> dict[str, Any]:
    """Fetch a list result through the read cache, adding cache metadata.

    If the result is served from cache, ``_meta.cached`` is set to ``true``
    and ``_meta.cache_age_seconds`` indicates the age.
    """
    cache = get_read_cache()
    key = _make_cache_key(tool_name, ws_slug, params or {})
    cached = await cache.get(key)
    if cached is not None:
        value, age = cached
        if isinstance(value, dict):
            value.setdefault("_meta", {})
            value["_meta"]["cached"] = True
            value["_meta"]["cache_age_seconds"] = round(age, 1)
        return value
    result = await fetch_coro()
    if isinstance(result, dict) and result.get("ok") is not False:
        await cache.set(key, result)
    return result


async def _invalidate_cache_for_domain(domain: str) -> int:
    """Invalidate cache entries for a domain (project, member, crm_funnel, team)."""
    from .utils.read_cache import _CACHE_DOMAIN_MAP, get_read_cache

    cache = get_read_cache()
    tools = _CACHE_DOMAIN_MAP.get(domain, [])
    count = 0
    for tool in tools:
        count += await cache.invalidate(tool)
    return count
