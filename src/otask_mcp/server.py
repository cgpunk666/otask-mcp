"""oTask MCP server tools."""

from __future__ import annotations

import hashlib
import os
import sys
from contextlib import asynccontextmanager
from typing import Any

from mcp.server.fastmcp import FastMCP

from .client import OtaskClient
from .config import OtaskConfig
from .context import ToolContext, build_tool_context
from .prompts import register_mcp_prompts
from .request_auth import http_auth_mode, register_health_routes, wrap_otask_bearer_app
from .server_core import (
    _do_request,
    _extract_ws_slug_from_endpoint,
    _normalize_success,
)
from .tool_inventory import classify_domain, expand_domains
from .tool_inventory import domain_tag as _domain_tag
from .tools._article_markup import SERVER_INSTRUCTIONS_KB_MARKUP
from .tools._pagination import paginate_all as _paginate_all  # noqa: F401 — accessed via globals()
from .tools._task_completion import SERVER_INSTRUCTIONS_TASK_COMPLETION
from .tools._task_description_markup import SERVER_INSTRUCTIONS_TASK_DESCRIPTION
from .tools.accounts import register_accounts_tools
from .tools.agent_playbook import register_agent_playbook_tools
from .tools.articles import register_articles_tools
from .tools.calendar import register_calendar_tools
from .tools.clients import register_clients_tools
from .tools.compact_output import (
    apply_compact_output as _apply_compact_output,  # noqa: F401 — accessed via globals()
)
from .tools.consolidated_crm import register_consolidated_crm_tools
from .tools.consolidated_finance_members import register_consolidated_finance_members_tools
from .tools.consolidated_simple import register_consolidated_simple_tools
from .tools.crm import register_crm_tools
from .tools.crm_tasks import register_crm_tasks_tools
from .tools.discovery import register_discovery_tools
from .tools.finance import register_finance_tools
from .tools.members import register_members_tools
from .tools.misc import register_misc_tools
from .tools.post160_gaps import register_post160_ctx_tools
from .tools.projects import register_projects_tools
from .tools.scenarios import register_scenarios_tools
from .tools.storage import register_storage_tools
from .tools.tasks import register_task_tools
from .tools.workspace_tools import register_workspace_tools


@asynccontextmanager
async def _otask_lifespan(_app: FastMCP):
    """Close the shared HTTP client when the MCP server shuts down."""

    try:
        yield
    finally:
        await _reset_shared_client_async()


mcp = FastMCP(
    "otask",
    instructions=f"{SERVER_INSTRUCTIONS_TASK_COMPLETION} {SERVER_INSTRUCTIONS_KB_MARKUP} {SERVER_INSTRUCTIONS_TASK_DESCRIPTION}",
    lifespan=_otask_lifespan,
)
_TOOL_CTX: ToolContext = build_tool_context(runtime_module=sys.modules[__name__])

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
        "otask_list_prompts",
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
    "otask_task_archive",
    "otask_task_unarchive",
    "otask_task_timer_start",
    "otask_task_timer_stop",
    # Comments
    "otask_comment_add",
    "otask_task_comment_add",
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
    # Playbook
    "otask_agent_playbook",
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
    "otask_crm_companies_list", "otask_crm_company_get", "otask_crm_company_create", "otask_crm_company_update",
    "otask_crm_company_delete",
    "otask_crm_contacts_list", "otask_crm_contact_get", "otask_crm_contact_create", "otask_crm_contact_update",
    "otask_crm_contact_delete",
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

def _token_cache_fingerprint(api_token: str | None) -> str | None:
    """Non-reversible short fingerprint for client cache isolation."""

    if not api_token:
        return None
    return hashlib.sha256(api_token.encode("utf-8")).hexdigest()[:16]


def _client_cache_key(config: OtaskConfig) -> tuple[Any, ...]:
    """Return a non-secret cache key for shared API client reuse."""

    return (
        config.base_url,
        config.user,
        bool(config.password),
        _token_cache_fingerprint(config.api_token),
        config.timeout,
        config.default_ws_slug,
        config.enable_raw_request,
    )

async def _reset_shared_client_async() -> None:
    """Close and clear the shared oTask client (async)."""

    global _shared_client, _shared_client_key
    if _shared_client is not None:
        await _shared_client.close()
    _shared_client = None
    _shared_client_key = None


def _reset_shared_client() -> None:
    """Sync test helper — schedules async client teardown when a loop is running."""

    global _shared_client, _shared_client_key
    if _shared_client is None:
        _shared_client_key = None
        return
    client = _shared_client
    _shared_client = None
    _shared_client_key = None
    import asyncio
    import inspect

    close_result = client.close()
    if inspect.isawaitable(close_result):
        try:
            loop = asyncio.get_running_loop()
            _close_task = loop.create_task(close_result)
            _close_task.add_done_callback(lambda _task: None)
        except RuntimeError:
            asyncio.run(close_result)

def _get_client(config: OtaskConfig | None = None) -> OtaskClient:
    """Return a process-shared oTask client for default runtime usage.

    The shared client is cached globally (``_shared_client``) keyed by
    non-secret config fields.  Reusing one client preserves the in-memory
    bearer token across MCP tool calls and avoids repeated
    ``POST /auth/login`` requests.

    .. important::

       **Rate-limit awareness.**  The oTask auth endpoint has a 20 req/min
       limit.  Every fresh ``OtaskClient`` instance performs its own login,
       so creating many short-lived clients (e.g. one per test or per tool
       call) can quickly exhaust this limit.  Always use ``_get_client()``
       in production paths and, in tests, share a single client or mock the
       transport layer rather than constructing ``OtaskClient`` directly.

    If tests monkeypatch ``_client_factory``, this function delegates to
    the overridden factory directly (bypassing the shared cache).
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


async def _get_json(method: str, endpoint: str, *, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Perform a GET request and return a normalized MCP tool result."""

    config = _config_factory()
    client = _get_client(config)
    data, err = await _do_request(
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

_TASK_TOOL_EXPORTS = register_task_tools(mcp, ctx=_TOOL_CTX)
globals().update(_TASK_TOOL_EXPORTS)

_MISC_TOOL_EXPORTS = register_misc_tools(mcp, ctx=_TOOL_CTX)
globals().update(_MISC_TOOL_EXPORTS)

_CRM_TOOL_EXPORTS = register_crm_tools(mcp, ctx=_TOOL_CTX)
globals().update(_CRM_TOOL_EXPORTS)

_CRM_TASKS_TOOL_EXPORTS = register_crm_tasks_tools(mcp, ctx=_TOOL_CTX)
globals().update(_CRM_TASKS_TOOL_EXPORTS)

_CALENDAR_TOOL_EXPORTS = register_calendar_tools(mcp, ctx=_TOOL_CTX)
globals().update(_CALENDAR_TOOL_EXPORTS)

_PROJECTS_TOOL_EXPORTS = register_projects_tools(mcp, ctx=_TOOL_CTX)
globals().update(_PROJECTS_TOOL_EXPORTS)
_ARTICLES_TOOL_EXPORTS = register_articles_tools(mcp, ctx=_TOOL_CTX)
globals().update(_ARTICLES_TOOL_EXPORTS)
_ACCOUNTS_TOOL_EXPORTS = register_accounts_tools(mcp, ctx=_TOOL_CTX)
globals().update(_ACCOUNTS_TOOL_EXPORTS)
_CLIENTS_TOOL_EXPORTS = register_clients_tools(mcp, ctx=_TOOL_CTX)
globals().update(_CLIENTS_TOOL_EXPORTS)
_MEMBERS_TOOL_EXPORTS = register_members_tools(mcp, ctx=_TOOL_CTX)
globals().update(_MEMBERS_TOOL_EXPORTS)
_FINANCE_TOOL_EXPORTS = register_finance_tools(mcp, ctx=_TOOL_CTX)
globals().update(_FINANCE_TOOL_EXPORTS)
_STORAGE_TOOL_EXPORTS = register_storage_tools(mcp, ctx=_TOOL_CTX)
globals().update(_STORAGE_TOOL_EXPORTS)

_WORKSPACE_TOOL_EXPORTS = register_workspace_tools(mcp, ctx=_TOOL_CTX)
globals().update(_WORKSPACE_TOOL_EXPORTS)

_POST160_CTX_EXPORTS = register_post160_ctx_tools(mcp, ctx=_TOOL_CTX)
globals().update(_POST160_CTX_EXPORTS)

register_consolidated_crm_tools(mcp, ctx=_TOOL_CTX)
register_consolidated_simple_tools(mcp, ctx=_TOOL_CTX)
register_consolidated_finance_members_tools(mcp, ctx=_TOOL_CTX)

_SCENARIOS_TOOL_EXPORTS = register_scenarios_tools(mcp)
globals().update(_SCENARIOS_TOOL_EXPORTS)

_AGENT_PLAYBOOK_EXPORTS = register_agent_playbook_tools(mcp, ctx=_TOOL_CTX)
globals().update(_AGENT_PLAYBOOK_EXPORTS)

# Meta-profile discovery tools (always registered for otask_tool_search/build-inventory)
register_mcp_prompts(mcp)

_DISCOVERY_TOOL_EXPORTS = register_discovery_tools(mcp, ctx=_TOOL_CTX)
globals().update(_DISCOVERY_TOOL_EXPORTS)

# Snapshot of ALL registered tools BEFORE profile filtering.
# Used by otask_call to proxy hidden tools; destructive calls need confirm_destructive.
# Populated eagerly so otask_tool_search always has the full registry available,
# even when the server is started via mcp dev (which skips main()).
_FULL_TOOL_REGISTRY: dict[str, Any] = dict(mcp._tool_manager._tools)

# ── outputSchema and examples for top tools (C3+C4) ────────────────────

_OUTPUT_SCHEMAS: dict[str, dict[str, Any]] = {
    "otask_tasks_list": {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {"type": "array", "items": {"type": "object"}},
            "pagination": {"type": "object"},
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    },
    "otask_task_get": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object"}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_task_create": {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {"type": "object", "properties": {"id": {"type": "integer"}, "slug": {"type": "string"}, "name": {"type": "string"}}},
            "_meta": {"type": "object", "properties": {"board": {"type": "object"}, "project_slug": {"type": "string"}}},
        },
        "required": ["ok", "data"],
    },
    "otask_task_patch": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object"}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_task_tree": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object", "properties": {"tree": {"type": "array"}, "counts": {"type": "object"}}}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_project_create": {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {"type": "object", "properties": {"id": {"type": "integer"}, "slug": {"type": "string"}, "name": {"type": "string"}}},
            "_meta": {"type": "object", "properties": {"board": {"type": "object"}, "project_slug": {"type": "string"}, "project_id": {"type": "integer"}}},
        },
        "required": ["ok", "data"],
    },
    "otask_projects_list": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "array", "items": {"type": "object"}}, "pagination": {"type": "object"}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_payment_create": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object", "properties": {"id": {"type": "integer"}, "slug": {"type": "string"}}}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_payments_list": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "array", "items": {"type": "object"}}, "pagination": {"type": "object"}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_crm_deal_create": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object", "properties": {"id": {"type": "integer"}, "slug": {"type": "string"}, "name": {"type": "string"}}}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_crm_deal_get": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object"}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_crm_companies_list": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "array", "items": {"type": "object"}}, "pagination": {"type": "object"}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_crm_funnels_list": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "array", "items": {"type": "object"}}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_members_list": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "array", "items": {"type": "object"}}, "pagination": {"type": "object"}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_member_resolve": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object", "properties": {"id": {"type": "integer"}, "slug": {"type": "string"}, "name": {"type": "string"}}}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_teams_list": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "array", "items": {"type": "object", "properties": {"id": {"type": "integer"}, "slug": {"type": "string"}, "name": {"type": "string"}}}}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_auth_status": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "credentials_configured": {"type": "boolean"}, "auth_mode": {"type": "string"}, "_meta": {"type": "object"}},
        "required": ["ok"],
    },
    "otask_workspace_resolve": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object", "properties": {"slug": {"type": "string"}, "name": {"type": "string"}, "match_confidence": {"type": "number"}}}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_workspace_overview": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object", "properties": {"projects_count": {"type": "integer"}, "tasks_count": {"type": "integer"}, "members_count": {"type": "integer"}}}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
    "otask_comment_add": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "data": {"type": "object", "properties": {"id": {"type": "integer"}, "comment": {"type": "string"}}}, "_meta": {"type": "object"}},
        "required": ["ok", "data"],
    },
}

_EXAMPLE_WS_SLUG = "866076a5-0711-4045-8b42-00d5b1e6f70c"

_TOOLS_WITH_WS_SLUG_EXAMPLE: frozenset[str] = frozenset({
    "otask_task_create",
    "otask_task_patch",
    "otask_tasks_list",
    "otask_project_create",
    "otask_projects_list",
    "otask_payment_create",
    "otask_payments_list",
    "otask_crm_deal_create",
    "otask_crm_companies_list",
    "otask_crm_funnels_list",
    "otask_members_list",
    "otask_member_resolve",
    "otask_workspace_overview",
    "otask_comment_add",
    "otask_task_get",
})


def _enrich_tool_schemas() -> None:
    """Post-registration: add outputSchema and examples to top tools."""
    tools = mcp._tool_manager._tools
    for tool_name in list(tools.keys()):
        tool = tools[tool_name]

        # Add outputSchema via fn_metadata (FastMCP uses fn_metadata.output_schema)
        if tool_name in _OUTPUT_SCHEMAS:
            if hasattr(tool, "fn_metadata") and hasattr(tool.fn_metadata, "output_schema"):
                tool.fn_metadata.output_schema = _OUTPUT_SCHEMAS[tool_name]

        # Add ws_slug example
        if tool_name in _TOOLS_WITH_WS_SLUG_EXAMPLE and hasattr(tool, "inputSchema"):
            schema = tool.inputSchema
            props = schema.get("properties", {}) if schema else {}
            if "ws_slug" in props:
                props["ws_slug"]["examples"] = [_EXAMPLE_WS_SLUG]
                desc = props["ws_slug"].get("description", "")
                if "UUID from otask_teams_list" not in desc:
                    props["ws_slug"]["description"] = (desc + " (UUID from otask_teams_list)").strip()


def bootstrap_mcp_server() -> OtaskConfig:
    """Register tools, apply profile filter, and log startup metadata."""

    global _FULL_TOOL_REGISTRY
    import logging

    logger = logging.getLogger("otask_mcp")

    config = _config_factory()
    profile = os.getenv("OTASK_TOOL_PROFILE", "meta")
    profile_count = len(mcp._tool_manager._tools)

    if http_auth_mode() != "pass_through" and not config.has_credentials:
        logger.warning(
            "otask-mcp starting without credentials — all tools will return 401. "
            "Set OTASK_API_TOKEN or OTASK_USER+OTASK_PASSWORD."
        )

    _enrich_tool_schemas()
    _FULL_TOOL_REGISTRY = dict(mcp._tool_manager._tools)
    apply_tool_profile(mcp)

    filtered = len(mcp._tool_manager._tools)
    creds_label = "pass_through"
    if http_auth_mode() != "pass_through":
        creds_label = (
            "api_token"
            if config.uses_api_token
            else ("login" if config.has_credentials else "NONE")
        )
    logger.info(
        "otask-mcp v%s starting (profile=%s, tools=%d→%d, ws=%s, creds=%s, auth=%s)",
        __import__("otask_mcp").__version__,
        profile,
        profile_count,
        filtered,
        config.default_ws_slug or "unset",
        creds_label,
        http_auth_mode(),
    )
    return config


def configure_http_server(mcp_server: FastMCP | None = None) -> None:
    """Apply host/port/stateless and transport security from env."""

    from mcp.server.transport_security import TransportSecuritySettings

    server = mcp_server or mcp
    server.settings.host = os.getenv("MCP_HOST", "0.0.0.0")
    server.settings.port = int(os.getenv("MCP_PORT", "8000"))
    server.settings.stateless_http = os.getenv("MCP_STATELESS_HTTP", "1") == "1"

    allowed_hosts_raw = os.getenv("MCP_ALLOWED_HOSTS", "").strip()
    allowed_origins_raw = os.getenv("MCP_ALLOWED_ORIGINS", "").strip()
    if allowed_hosts_raw or allowed_origins_raw:
        hosts = [part.strip() for part in allowed_hosts_raw.split(",") if part.strip()]
        origins = [part.strip() for part in allowed_origins_raw.split(",") if part.strip()]
        server.settings.transport_security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=hosts,
            allowed_origins=origins,
        )
    elif server.settings.host not in ("127.0.0.1", "localhost", "::1"):
        server.settings.transport_security = TransportSecuritySettings(
            enable_dns_rebinding_protection=False,
        )


def build_http_asgi_app(*, require_bearer: bool = True):
    """Return Streamable HTTP ASGI app with health routes and bearer middleware."""

    bootstrap_mcp_server()
    configure_http_server(mcp)
    register_health_routes(mcp)
    app = mcp.streamable_http_app()
    if http_auth_mode() == "pass_through":
        return wrap_otask_bearer_app(app, require_bearer=require_bearer)
    return app


def main() -> None:
    """Run the MCP server (stdio by default, streamable-http when env says so)."""
    import logging

    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())

    transport = os.getenv("OTASK_MCP_TRANSPORT", "stdio").strip().lower()
    if transport == "streamable-http":
        main_http()
        return

    bootstrap_mcp_server()
    mcp.run()


def main_http() -> None:
    """Run MCP over Streamable HTTP (uvicorn)."""

    import logging

    import uvicorn

    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
    app = build_http_asgi_app()
    host = os.getenv("MCP_HOST", "0.0.0.0")
    port = int(os.getenv("MCP_PORT", "8000"))
    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level=os.getenv("LOG_LEVEL", "info").lower(),
    )