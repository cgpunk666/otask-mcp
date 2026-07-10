#!/usr/bin/env python3
"""Generate JSON Schema output schemas for oTask write tools + top-50 read tools.

Reads the full tool registry from the oTask MCP server, classifies each tool
by domain and operation type, and produces a deterministic JSON Schema dict
for every write tool and the top-50 highest-signal read tools.

The generated schemas follow the existing ``_OUTPUT_SCHEMAS`` pattern:
    {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": { ... },
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }

Usage:
    python scripts/generate_output_schemas.py
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path
from typing import Any

# ── Try importing the server to read _FULL_TOOL_REGISTRY ──────────────
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

try:
    from otask_mcp.server import _FULL_TOOL_REGISTRY

    ALL_TOOLS: dict[str, Any] = dict(_FULL_TOOL_REGISTRY)
except ImportError as exc:
    print(f"ERROR: Could not import oTask server: {exc}", file=sys.stderr)
    sys.exit(1)

# ── Write vs read classification ──────────────────────────────────────

_WRITE_TOKENS: frozenset[str] = frozenset({
    "create",
    "update",
    "patch",
    "delete",
    "destroy",
    "complete",
    "add",
    "remove",
    "attach",
    "detach",
    "set",
    "upload",
    "move",
    "archive",
    "unarchive",
    "duplicate",
    "start",
    "stop",
    "invite",
    "accept",
    "cancel",
    "import",
    "export",
    "rename",
    "change",
    "reorder",
    "write",
    "disable",
    "close",
    "restore",
})

# Tools that look like writes but are actually read-only (e.g. *import_example dry-runs)
_READ_ONLY_OVERRIDES: frozenset[str] = frozenset({
    "otask_clients_import_example",
    "otask_projects_import_example",
    "otask_payments_import_example",
    "otask_tasks_import_example",
    "otask_cache_invalidate",
})


def _is_write_tool(name: str) -> bool:
    """Determine if a tool name represents a write/state-mutating operation."""
    if name in _READ_ONLY_OVERRIDES:
        return False

    stem = name.removeprefix("otask_")
    parts = stem.split("_")

    # Consolidated tools with "action" param are writes if they can be
    consolidated_writes = {"otask_article", "otask_storage", "otask_tag",
                           "otask_crm_company", "otask_crm_contact", "otask_crm_deal",
                           "otask_payment", "otask_member"}
    if name in consolidated_writes:
        return True

    # Check if any part is a write token
    return any(part in _WRITE_TOKENS for part in parts)


# ── Read tool priority ranking ────────────────────────────────────────

_READ_PRIORITY: dict[str, int] = {
    # Highest-value read tools (list/get for core domains)
    "otask_tasks_list": 100,
    "otask_tasks_compact_list": 99,
    "otask_task_get": 98,
    "otask_task_tree": 97,
    "otask_projects_list": 96,
    "otask_project_get": 95,
    "otask_project_summary": 94,
    "otask_members_list": 93,
    "otask_member_get": 92,
    "otask_member_resolve": 91,
    "otask_crm_deals_list": 90,
    "otask_crm_deals_compact_list": 89,
    "otask_crm_deal_get": 88,
    "otask_crm_companies_list": 87,
    "otask_crm_company_get": 86,
    "otask_crm_contacts_list": 85,
    "otask_crm_contact_get": 84,
    "otask_crm_funnels_list": 83,
    "otask_crm_funnel_get": 82,
    "otask_crm_funnel_statuses_list": 81,
    "otask_payments_list": 80,
    "otask_payment_analytics": 79,
    "otask_payment_categories_list": 78,
    "otask_payment_category_get": 77,
    "otask_articles_list": 76,
    "otask_article_get": 75,
    "otask_teams_list": 74,
    "otask_workspace_overview": 73,
    "otask_workspace_resolve": 72,
    "otask_workspace_statistics": 71,
    "otask_tags_list": 70,
    "otask_kanban_list": 69,
    "otask_kanban_tags": 68,
    "otask_kanban_tasks": 67,
    "otask_board_snapshot": 66,
    "otask_roles_list": 65,
    "otask_clients_list": 64,
    "otask_global_search": 63,
    "otask_tool_search": 62,
    "otask_tool_schema": 61,
    "otask_schema_summary": 60,
    "otask_health": 59,
    "otask_auth_status": 58,
    "otask_mcp_version": 57,
    "otask_workspace_cleanup": 56,
    "otask_crm_tasks_list": 55,
    "otask_crm_tasks_list_view": 54,
    "otask_crm_tasks_columns": 53,
    "otask_custom_fields_list": 52,
    "otask_cache_invalidate": 51,
    "otask_calendar_weekly": 50,
    "otask_calendar_month_days": 49,
    "otask_comments_list": 48,
    "otask_task_tags_list": 47,
    "otask_task_intervals": 46,
    "otask_task_files_list": 45,
    "otask_review_queue": 44,
    "otask_workload": 43,
    "otask_projects_import_example": 42,
    "otask_clients_import_example": 41,
    "otask_tasks_import_example": 40,
    "otask_payments_import_example": 39,
    "otask_endpoint_search": 38,
}


def _read_priority(name: str) -> int:
    return _READ_PRIORITY.get(name, 0)


# ── Schema builders ───────────────────────────────────────────────────

def _base_schema(data_schema: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": data_schema,
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }


def _create_schema(name: str) -> dict[str, Any]:
    """Schema for *_create tools."""
    stem = name.removeprefix("otask_")

    # Determine domain-specific data properties
    if stem.startswith("task_") or stem == "task":
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
            "name": {"type": "string"},
            "project_id": {"type": ["integer", "null"]},
        }
    elif stem.startswith("project_") or stem == "project":
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
            "name": {"type": "string"},
            "board_id": {"type": ["integer", "null"]},
        }
    elif "payment" in stem:
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
            "name": {"type": "string"},
            "amount": {"type": "number"},
        }
    elif "crm_deal" in stem or "deal" in stem:
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
            "name": {"type": "string"},
        }
    elif "crm_company" in stem or "company" in stem or "crm_contact" in stem or "contact" in stem:
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": ["string", "null"]},
            "name": {"type": "string"},
        }
    elif "crm_funnel" in stem or "funnel" in stem or "crm_task" in stem:
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
            "name": {"type": "string"},
        }
    elif "article" in stem:
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
            "title": {"type": "string"},
        }
    elif "client" in stem:
        data_props = {
            "id": {"type": "integer"},
            "name": {"type": "string"},
        }
    elif "role" in stem or "board" in stem:
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
            "name": {"type": "string"},
        }
    elif "folder" in stem:
        data_props = {
            "slug": {"type": "string"},
            "name": {"type": "string"},
        }
    elif "custom_field" in stem or "custom_fields" in stem:
        data_props = {
            "id": {"type": "integer"},
            "name": {"type": "string"},
            "type": {"type": "string"},
        }
    elif "workspace" in stem:
        data_props = {
            "slug": {"type": "string"},
            "name": {"type": "string"},
        }
    elif "note" in stem:
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
        }
    elif "storage" in stem or "media" in stem:
        data_props = {
            "slug": {"type": "string"},
            "name": {"type": "string"},
        }
    else:
        data_props = {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
            "name": {"type": "string"},
        }

    return _base_schema({
        "type": "object",
        "properties": data_props,
    })


def _update_schema(name: str) -> dict[str, Any]:
    """Schema for *_update / *_patch tools (response is updated object)."""
    return _base_schema({"type": "object"})


def _delete_schema(name: str) -> dict[str, Any]:
    """Schema for *_delete / *_destroy tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "deleted": {"type": "boolean"},
        },
    })


def _complete_schema(name: str) -> dict[str, Any]:
    """Schema for *_complete tools."""
    return _base_schema({"type": "object"})


def _add_schema(name: str) -> dict[str, Any]:
    """Schema for *_add / *_attach tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "id": {"type": ["integer", "string"]},
        },
    })


def _remove_schema(name: str) -> dict[str, Any]:
    """Schema for *_remove / *_detach tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
        },
    })


def _move_schema(name: str) -> dict[str, Any]:
    """Schema for *_move tools."""
    return _base_schema({"type": "object"})


def _archive_schema(name: str) -> dict[str, Any]:
    """Schema for *_archive / *_unarchive tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "archived": {"type": "boolean"},
        },
    })


def _upload_schema(name: str) -> dict[str, Any]:
    """Schema for *_upload tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "file": {"type": "object"},
        },
    })


def _import_schema(name: str) -> dict[str, Any]:
    """Schema for *_import tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "imported": {"type": "integer"},
        },
    })


def _export_schema(name: str) -> dict[str, Any]:
    """Schema for *_export tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {"type": "array", "items": {"type": "object"}},
        },
    })


def _duplicate_schema(name: str) -> dict[str, Any]:
    """Schema for *_duplicate tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "id": {"type": "integer"},
            "slug": {"type": "string"},
        },
    })


def _set_schema(name: str) -> dict[str, Any]:
    """Schema for *_set tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
        },
    })


def _change_schema(name: str) -> dict[str, Any]:
    """Schema for *_change_* tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
        },
    })


def _timer_schema(name: str) -> dict[str, Any]:
    """Schema for timer start/stop tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "timer": {"type": "object"},
        },
    })


def _invite_schema(name: str) -> dict[str, Any]:
    """Schema for *_invite / *_accept / *_cancel tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "id": {"type": "integer"},
            "status": {"type": "string"},
        },
    })


def _rename_schema(name: str) -> dict[str, Any]:
    """Schema for *_rename tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "name": {"type": "string"},
        },
    })


def _start_stop_schema(name: str) -> dict[str, Any]:
    """Schema for start/stop tools (timers, etc.)."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
        },
    })


def _reorder_schema(name: str) -> dict[str, Any]:
    """Schema for *_reorder / *_change_position tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
        },
    })


def _consolidated_write_schema(name: str) -> dict[str, Any]:
    """Schema for consolidated action-dispatched write tools."""
    return _base_schema({
        "type": "object",
        "properties": {
            "id": {"type": ["integer", "null"]},
            "slug": {"type": ["string", "null"]},
        },
    })


def _list_schema(name: str) -> dict[str, Any]:
    """Schema for *_list tools (read)."""
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {
                "type": "array",
                "items": {"type": "object"},
            },
            "pagination": {"type": "object"},
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }


def _get_schema(name: str) -> dict[str, Any]:
    """Schema for *_get / *_info tools (read)."""
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {"type": "object"},
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }


def _resolve_schema(name: str) -> dict[str, Any]:
    """Schema for *_resolve tools (read)."""
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "slug": {"type": "string"},
                    "name": {"type": "string"},
                    "match_confidence": {"type": "number"},
                },
            },
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }


def _search_schema(name: str) -> dict[str, Any]:
    """Schema for *_search tools (read)."""
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {
                "type": "object",
                "properties": {
                    "results": {"type": "array", "items": {"type": "object"}},
                    "total": {"type": "integer"},
                },
            },
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }


def _overview_schema(name: str) -> dict[str, Any]:
    """Schema for *_overview / *_summary / *_statistics tools (read)."""
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {"type": "object"},
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }


def _health_schema(name: str) -> dict[str, Any]:
    """Schema for health/status tools (read)."""
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "version": {"type": "string"},
            "_meta": {"type": "object"},
        },
        "required": ["ok"],
    }


def _snapshot_schema(name: str) -> dict[str, Any]:
    """Schema for *_snapshot tools (read)."""
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {"type": "object"},
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }


def _tool_discovery_schema(name: str) -> dict[str, Any]:
    """Schema for discovery tools (otask_tool_search, etc.).

    Returns a schema matching the actual flat-field runtime return of
    each meta-tool, NOT a generic {ok, data} envelope.
    """
    # otask_tool_search returns flat {query, filters, count, tools, auto_expanded}
    if name == "otask_tool_search":
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "filters": {"type": "object"},
                "count": {"type": "integer"},
                "tools": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "auto_expanded": {"type": "boolean"},
            },
            "required": ["query", "filters", "count", "tools", "auto_expanded"],
        }
    # otask_tool_schema returns flat {tool_name, description, domain, action, parameters, exposed, ...}
    if name == "otask_tool_schema":
        return {
            "type": "object",
            "properties": {
                "tool_name": {"type": "string"},
                "description": {"type": "string"},
                "domain": {"type": "string"},
                "action": {"type": "string"},
                "parameters": {"type": "object"},
                "exposed": {"type": "boolean"},
                "invoke_via": {"type": "string"},
                "schema_hint": {"type": "string"},
                "properties": {"type": "object"},
                "required": {"type": "array", "items": {"type": "string"}},
                "_meta": {"type": "object"},
                "ok": {"type": "boolean"},
                "error": {"type": "string"},
                "remediation": {"type": "string"},
            },
            # Both success and unknown-tool error paths include domain/action.
            # anyOf keeps rich success fields mandatory without rejecting a
            # structured error emitted by _validation_error.
            "required": ["domain", "action"],
            "anyOf": [
                {
                    "required": [
                        "tool_name", "description", "domain", "action",
                        "parameters", "exposed",
                    ]
                },
                {"required": ["ok", "error", "domain", "action"]},
            ],
        }
    # otask_schema_summary returns flat {tool_name, domain, action, summary, required_params, ...}
    if name == "otask_schema_summary":
        return {
            "type": "object",
            "properties": {
                "tool_name": {"type": "string"},
                "domain": {"type": "string"},
                "action": {"type": "string"},
                "summary": {"type": "string"},
                "required_params": {"type": "array", "items": {"type": "string"}},
                "optional_params": {"type": "array", "items": {"type": "string"}},
                "example_args": {"type": "object"},
                "exposed": {"type": "boolean"},
                "invoke_via": {"type": "string"},
                "schema_hint": {"type": "string"},
                "_meta": {"type": "object"},
                "ok": {"type": "boolean"},
                "error": {"type": "string"},
                "remediation": {"type": "string"},
            },
            "required": ["domain", "action"],
            "anyOf": [
                {
                    "required": [
                        "tool_name", "domain", "action", "summary",
                        "required_params", "optional_params", "example_args",
                        "exposed",
                    ]
                },
                {"required": ["ok", "error", "domain", "action"]},
            ],
        }
    # Generic fallback: {ok, data, _meta} for other discovery tools (otask_call, etc.)
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {"type": "object"},
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }


def _cache_invalidate_schema(name: str) -> dict[str, Any]:
    """Schema for cache_invalidate."""
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "cleared": {"type": "integer"},
            "all": {"type": "boolean"},
        },
        "required": ["ok"],
    }


# ── Schema dispatch ───────────────────────────────────────────────────

def _build_write_schema(name: str) -> dict[str, Any]:
    """Build an output schema for a write tool based on its name pattern."""
    stem = name.removeprefix("otask_")

    # Consolidated multi-action tools
    if name in ("otask_crm_company", "otask_crm_contact", "otask_crm_deal",
                "otask_article", "otask_storage", "otask_tag",
                "otask_payment", "otask_member"):
        return _consolidated_write_schema(name)

    # Match operation type from suffix tokens
    if stem.endswith("_create") or "_create_" in stem:
        return _create_schema(name)
    if stem.endswith("_update") or "_update_" in stem:
        return _update_schema(name)
    if stem.endswith("_patch"):
        return _update_schema(name)
    if stem.endswith("_delete") or stem.endswith("_destroy"):
        return _delete_schema(name)
    if stem.endswith("_bulk_delete") or stem.endswith("_bulk_destroy"):
        return _delete_schema(name)
    if stem.endswith("_complete"):
        return _complete_schema(name)
    if stem.endswith("_add") or stem.endswith("_attach"):
        return _add_schema(name)
    if stem.endswith("_remove") or stem.endswith("_detach"):
        return _remove_schema(name)
    if stem.endswith("_move"):
        return _move_schema(name)
    if stem.endswith("_archive"):
        return _archive_schema(name)
    if stem.endswith("_unarchive"):
        return _archive_schema(name)
    if stem.endswith("_upload"):
        return _upload_schema(name)
    if stem.endswith("_import"):
        return _import_schema(name)
    if stem.endswith("_export"):
        return _export_schema(name)
    if stem.endswith("_duplicate"):
        return _duplicate_schema(name)
    if stem.endswith("_set"):
        return _set_schema(name)
    if "_change_" in stem:
        return _change_schema(name)
    if stem.endswith("_invite"):
        return _invite_schema(name)
    if stem.endswith("_accept"):
        return _invite_schema(name)
    if stem.endswith("_cancel"):
        return _invite_schema(name)
    if stem.endswith("_cancel_invite"):
        return _invite_schema(name)
    if stem.endswith("_rename"):
        return _rename_schema(name)
    if stem.endswith("_start"):
        return _start_stop_schema(name)
    if stem.endswith("_stop"):
        return _start_stop_schema(name)
    if stem.endswith("_reorder"):
        return _reorder_schema(name)
    if stem.endswith("_change_position"):
        return _reorder_schema(name)
    if stem.endswith("_start_timer"):
        return _timer_schema(name)
    if stem.endswith("_stop_timer"):
        return _timer_schema(name)

    # Fallback for other write tools
    return _base_schema({"type": "object"})


def _build_read_schema(name: str) -> dict[str, Any]:
    """Build an output schema for a read tool based on its name pattern."""
    stem = name.removeprefix("otask_")

    if name in ("otask_health", "otask_auth_status"):
        return _health_schema(name)
    if name == "otask_cache_invalidate":
        return _cache_invalidate_schema(name)
    # Must precede generic *_search/*_summary routing: these three meta-tools
    # return flat registry fields rather than the standard {ok, data} envelope.
    if stem in ("tool_search", "tool_schema", "schema_summary"):
        return _tool_discovery_schema(name)
    if stem.endswith("_list") or "_list" in stem:
        return _list_schema(name)
    if stem.endswith("_get"):
        return _get_schema(name)
    if stem.endswith("_info"):
        return _get_schema(name)
    if stem.endswith("_resolve"):
        return _resolve_schema(name)
    if stem.endswith("_search"):
        return _search_schema(name)
    if stem.endswith("_overview"):
        return _overview_schema(name)
    if stem.endswith("_summary"):
        return _overview_schema(name)
    if stem.endswith("_statistics"):
        return _overview_schema(name)
    if stem.endswith("_snapshot"):
        return _snapshot_schema(name)
    if stem.endswith("_tree"):
        return _get_schema(name)
    if stem.endswith("_status"):
        return _health_schema(name)
    if stem == "mcp_version":
        return _health_schema(name)
    if stem == "endpoint_search":
        return _search_schema(name)
    if stem in ("tool_search", "tool_schema", "schema_summary", "list_prompts"):
        return _tool_discovery_schema(name)
    if stem == "call":
        return _tool_discovery_schema(name)
    if stem == "call_batch":
        return _tool_discovery_schema(name)
    if stem == "blogwatcher_prompts":
        return _tool_discovery_schema(name)

    # Calendar tools
    if stem.startswith("calendar_") or ("calendar" in stem):
        return _list_schema(name)

    # Board/task columns (read-only)
    if ("columns" in stem or "tags" in stem) and not _is_write_tool(name):
        return _list_schema(name)

    # Fallback for other read tools
    return {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "data": {"type": "object"},
            "_meta": {"type": "object"},
        },
        "required": ["ok", "data"],
    }


# ── Main ──────────────────────────────────────────────────────────────

def generate() -> dict[str, dict[str, Any]]:
    """Generate output schemas for write tools + top-50 read tools.

    Returns:
        Ordered dict of {tool_name: output_schema}. Keys are sorted
        alphabetically for deterministic output.

    Reports to stderr how many schemas were generated and what was skipped.
    """
    tool_names = sorted(ALL_TOOLS.keys())
    result: dict[str, dict[str, Any]] = {}

    write_tools: list[str] = []
    read_tools: list[str] = []

    for name in tool_names:
        if _is_write_tool(name):
            write_tools.append(name)
        else:
            read_tools.append(name)

    # Generate schemas for all write tools
    for name in write_tools:
        result[name] = _build_write_schema(name)

    # Top-50 read tools by priority
    read_tools_sorted = sorted(
        read_tools,
        key=lambda n: (-_read_priority(n), n),
    )
    top_read = read_tools_sorted[:50]

    for name in top_read:
        result[name] = _build_read_schema(name)

    skipped = len(read_tools) - len(top_read)

    # Sort result for deterministic output
    result = dict(sorted(result.items()))

    print(
        f"Generated schemas for {len(result)} tools "
        f"({len(write_tools)} write + {len(top_read)} top-read), "
        f"skipped {skipped} low-priority read tools.",
        file=sys.stderr,
    )

    return result


def generate_python_file(output_path: str | Path) -> None:
    """Write a Python file containing the generated schemas.

    The output file defines ``_OUTPUT_SCHEMAS: dict[str, dict[str, Any]]``
    matching the existing pattern in server.py.
    """
    schemas = generate()
    output = Path(output_path)

    lines = [
        "# This file is auto-generated by scripts/generate_output_schemas.py.",
        "# Do not edit manually.",
        "",
        "from __future__ import annotations",
        "",
        "from typing import Any",
        "",
        "",
        "_OUTPUT_SCHEMAS: dict[str, dict[str, Any]] = {",
    ]

    for name, schema in schemas.items():
        schema_json = json.dumps(schema, indent=4, ensure_ascii=False)
        # Indent each line of the JSON for the dict entry
        indented = textwrap.indent(schema_json, "    ")
        lines.append(f'    "{name}": {indented},')

    lines.append("}")
    lines.append("")

    output.write_text("\n".join(lines))
    print(f"Wrote {len(schemas)} schemas to {output}", file=sys.stderr)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate output schemas for oTask MCP tools."
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Write Python file to this path (default: print report to stderr).",
    )
    args = parser.parse_args()

    if args.output:
        generate_python_file(args.output)
    else:
        schemas = generate()
        print(f"Total schemas generated: {len(schemas)}")
        print(f"Tool names: {', '.join(schemas.keys())}")
