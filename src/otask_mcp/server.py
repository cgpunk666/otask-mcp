"""oTask MCP server tools."""

from __future__ import annotations

import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

from .client import OtaskAPIError, OtaskClient
from .config import OtaskConfig
from .structured_logging import ensure_correlation_id, log_tool_event
from .tool_inventory import classify_domain, expand_domains
from .tool_inventory import domain_tag as _domain_tag
from .tools.clients import register_clients_tools
from .tools.crm import register_crm_tools
from .tools.articles import register_articles_tools
from .tools.accounts import register_accounts_tools
from .tools.members import register_members_tools
from .tools.finance import register_finance_tools
from .tools.storage import register_storage_tools
from .tools.projects import register_projects_tools
from .tools.tasks import register_task_tools
from .tools.misc import register_misc_tools
from .tools._pagination import paginate_all as _paginate_all  # noqa: F401 — accessed via globals()
from .tools.compact_output import apply_compact_output as _apply_compact_output  # noqa: F401 — accessed via globals()
from .tools.consolidated_crm import register_consolidated_crm_tools
from .tools.consolidated_simple import register_consolidated_simple_tools
from .tools.consolidated_finance_members import register_consolidated_finance_members_tools
from .tools.discovery import register_discovery_tools
from .tools.scenarios import register_scenarios_tools
from .tools.workspace_tools import register_workspace_tools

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
    "ops": (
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
        "otask_project_",
        "otask_projects_",
        "otask_board_",
        "otask_member_",
        "otask_members_",
        "otask_report_",
    ),
    "consolidated": ("otask_",),  # Same as full, but _CONSOLIDATED_REPLACED tools are excluded
    "meta": (
        "otask_tool_search",
        "otask_tool_schema",
        "otask_schema_summary",
        "otask_call",
        "otask_help",
    ),
}

_CORE_TOOLS: frozenset[str] = frozenset({
    # Task read
    "otask_task_get",
    "otask_tasks_list",
    "otask_tasks_compact_list",
    "otask_tasks_for_member",
    "otask_task_tree",
    "otask_tasks_digest",
    "otask_task_calendar",
    "otask_task_month_calendar",
    # Task write
    "otask_task_create",
    "otask_task_create_subtask",
    "otask_task_patch",
    "otask_task_update",
    "otask_task_delete",
    "otask_task_move",
    "otask_task_set_parent",
    "otask_task_timer_start",
    "otask_task_timer_stop",
    # Comments
    "otask_comment_add",
    "otask_comments_list",
    # Projects
    "otask_project_get",
    "otask_projects_list",
    "otask_project_tasks",
    "otask_board_snapshot",
    # Members
    "otask_member_resolve",
    "otask_members_list",
    # Overview
    "otask_workspace_overview",
    "otask_workspace_resolve",
    # Tags
    "otask_tag_create",
    "otask_tag_update",
    # Search
    "otask_global_search",
})

# Names of tools that are replaced by consolidated versions when profile=consolidated
_CONSOLIDATED_REPLACED: frozenset[str] = frozenset({
    # articles
    "otask_articles_list", "otask_article_get", "otask_article_create", "otask_article_update", "otask_article_delete",
    # storage
    "otask_storage_browse", "otask_storage_create_folder", "otask_storage_upload", "otask_storage_download", "otask_storage_rename", "otask_storage_delete",
    # tags
    "otask_tag_create", "otask_tag_update", "otask_tag_delete", "otask_tag_change_position",
    # finance
    "otask_payments_list", "otask_payment_create", "otask_payment_update", "otask_payments_delete",
    "otask_payment_categories_list", "otask_payment_category_create", "otask_payment_analytics",
    "otask_payments_export", "otask_payments_summary",
    # members
    "otask_members_list", "otask_member_get", "otask_member_info", "otask_member_invite",
    "otask_member_cancel_invite", "otask_member_accept", "otask_member_change_role",
    "otask_member_remove", "otask_member_destroy", "otask_member_update", "otask_members_export", "otask_member_resolve",
    # crm
    "otask_crm_companies_list", "otask_crm_company_create", "otask_crm_company_update",
    "otask_crm_contacts_list", "otask_crm_contact_create", "otask_crm_contact_update",
    "otask_crm_deals_list", "otask_crm_deals_compact_list", "otask_crm_deal_get", "otask_crm_deal_create", "otask_crm_deal_update", "otask_crm_deal_delete",
    "otask_crm_funnels_list", "otask_crm_funnel_create", "otask_crm_funnel_update", "otask_crm_funnel_delete",
    "otask_crm_funnel_statuses_list", "otask_crm_funnel_status_create", "otask_crm_funnel_status_update", "otask_crm_funnel_status_delete",
})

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

    if profile_name == "core":
        selected = available_tool_names & _CORE_TOOLS
    else:
        prefixes = _TOOL_PROFILE_PREFIXES.get(profile_name)
        if prefixes is None:
            allowed_values = sorted(set(_TOOL_PROFILE_PREFIXES) | {"core"})
            allowed = ", ".join(allowed_values)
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

    Profile membership is prefix-based via ``_TOOL_PROFILE_PREFIXES``,
    except for the ``core`` profile which uses an explicit tool-name allowlist.
    """

    server = mcp_server or mcp
    profile_raw = profile_name if profile_name is not None else os.getenv("OTASK_TOOL_PROFILE")
    resolved_profile_name = (profile_raw or "meta").strip() or "meta"
    resolved_include = include_names or _parse_csv_env_list(os.getenv("OTASK_TOOL_INCLUDE"))
    resolved_exclude = exclude_names or _parse_csv_env_list(os.getenv("OTASK_TOOL_EXCLUDE"))

    tool_names = set(server._tool_manager._tools.keys())

    # Apply domain tags to all tool descriptions before filtering
    for tool_name in list(server._tool_manager._tools.keys()):
        tool = server._tool_manager._tools[tool_name]
        tag = _domain_tag(tool_name)
        current_desc = tool.description or ""
        if not current_desc.startswith("["):
            tool.description = f"{tag} {current_desc}"

    # Truncate descriptions if OTASK_SHORT_DESCRIPTIONS=1
    if os.getenv("OTASK_SHORT_DESCRIPTIONS") == "1":
        for tool_name in list(server._tool_manager._tools.keys()):
            tool = server._tool_manager._tools[tool_name]
            desc = tool.description or ""
            # Keep domain tag prefix (e.g. "[tasks/read] ")
            tag_prefix = ""
            rest = desc
            if desc.startswith("["):
                bracket_end = desc.find("] ")
                if bracket_end != -1:
                    tag_prefix = desc[:bracket_end + 2]
                    rest = desc[bracket_end + 2:]
            # Truncate to first sentence (period+space, newline, or 150 chars)
            first_line = rest.split("\n")[0]
            if ". " in first_line:
                first_sentence = first_line.split(". ")[0] + "."
            else:
                first_sentence = first_line
            if len(first_sentence) > 150:
                first_sentence = first_sentence[:147] + "..."
            tool.description = tag_prefix + first_sentence

    keep_names = _resolve_tool_profile_selection(
        available_tool_names=tool_names,
        profile_name=resolved_profile_name,
        include_names=resolved_include,
        exclude_names=resolved_exclude,
    )

    # Consolidated profile: exclude individual tools replaced by consolidated versions
    if resolved_profile_name == "consolidated":
        keep_names -= _CONSOLIDATED_REPLACED

    # New: domain-based filtering via OTASK_TOOL_DOMAINS env var
    domains_raw = os.getenv("OTASK_TOOL_DOMAINS")
    if domains_raw and resolved_profile_name == "full":
        user_domains = {d.strip() for d in domains_raw.split(",") if d.strip()}
        allowed = expand_domains(user_domains)
        keep_names = {n for n in keep_names if classify_domain(n) in allowed}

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
    "/clients",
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

def _normalize_error(error: OtaskAPIError, *, method: str, endpoint: str) -> dict[str, Any]:
    """Wrap a normalized client error with endpoint metadata.

    Adds contextual ``hint`` and ``alternative_tool`` fields for common
    error codes so agents can self-correct instead of assuming MCP is broken.
    """

    error_code = _error_code_for_endpoint(error.status_code, endpoint, body=error.body)
    message = error.message
    if error_code == "feature_unavailable":
        message = "Feature unavailable in current oTask plan/workspace"
    elif error_code == "upstream_error":
        message = "oTask API server error (upstream)"

    hint: str | None = None
    alternative_tool: str | None = None

    if error.status_code == 403:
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
    elif error.status_code == 404 and "/ws/" in endpoint and error_code == "not_found":
        hint = (
            "Workspace not found. Use UUID slug (not human name). "
            "Check otask_teams_list for available slugs."
        )
        alternative_tool = "otask_teams_list"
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
        "status": status,
        "column": column,
        "column_name": column.get("name") if isinstance(column, dict) else None,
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



# ---------------------------------------------------------------------------
# Finance tools
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Storage tools
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Clients tools
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Reports tools
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Team/Workspace tools
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Board CRUD tools
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Task Custom Fields CRUD
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Task advanced: columns, checklists, recurring, search, media, list views
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Users & Members
# ---------------------------------------------------------------------------

_TASK_TOOL_EXPORTS = register_task_tools(mcp, helpers=globals())
globals().update(_TASK_TOOL_EXPORTS)

_MISC_TOOL_EXPORTS = register_misc_tools(mcp, helpers=globals())
globals().update(_MISC_TOOL_EXPORTS)

_CRM_TOOL_EXPORTS = register_crm_tools(mcp, helpers=globals())
globals().update(_CRM_TOOL_EXPORTS)

_PROJECTS_TOOL_EXPORTS = register_projects_tools(mcp, helpers=globals())
globals().update(_PROJECTS_TOOL_EXPORTS)
_ARTICLES_TOOL_EXPORTS = register_articles_tools(mcp, helpers=globals())
globals().update(_ARTICLES_TOOL_EXPORTS)
_ACCOUNTS_TOOL_EXPORTS = register_accounts_tools(mcp, helpers=globals())
globals().update(_ACCOUNTS_TOOL_EXPORTS)
_CLIENTS_TOOL_EXPORTS = register_clients_tools(mcp, helpers=globals())
globals().update(_CLIENTS_TOOL_EXPORTS)
_MEMBERS_TOOL_EXPORTS = register_members_tools(mcp, helpers=globals())
globals().update(_MEMBERS_TOOL_EXPORTS)
_FINANCE_TOOL_EXPORTS = register_finance_tools(mcp, helpers=globals())
globals().update(_FINANCE_TOOL_EXPORTS)
_STORAGE_TOOL_EXPORTS = register_storage_tools(mcp, helpers=globals())
globals().update(_STORAGE_TOOL_EXPORTS)

_WORKSPACE_TOOL_EXPORTS = register_workspace_tools(mcp, helpers=globals())
globals().update(_WORKSPACE_TOOL_EXPORTS)

register_consolidated_crm_tools(mcp, helpers=globals())
register_consolidated_simple_tools(mcp, helpers=globals())
register_consolidated_finance_members_tools(mcp, helpers=globals())

_SCENARIOS_TOOL_EXPORTS = register_scenarios_tools(mcp)
globals().update(_SCENARIOS_TOOL_EXPORTS)

# Meta-profile discovery tools (always registered for otask_tool_search/build-inventory)
# Suppress duplicate-tool warning: otask_help exists in both misc.py and discovery.py;
# the discovery.py version (registered last) takes precedence.
mcp._tool_manager.warn_on_duplicate_tools = False
_DISCOVERY_TOOL_EXPORTS = register_discovery_tools(mcp, helpers=globals())
mcp._tool_manager.warn_on_duplicate_tools = True
globals().update(_DISCOVERY_TOOL_EXPORTS)

# Snapshot of ALL registered tools BEFORE profile filtering.
# Used by otask_call to transparently proxy hidden tools (non-dangerous only).
_FULL_TOOL_REGISTRY: dict[str, Any] = {}

def main() -> None:
    """Run the MCP server using stdio transport."""
    global _FULL_TOOL_REGISTRY
    _FULL_TOOL_REGISTRY = dict(mcp._tool_manager._tools)
    apply_tool_profile(mcp)
    mcp.run()