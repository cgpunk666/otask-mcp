"""Deterministic inventory/classification for oTask MCP tools.

This module is pure-static: it parses source files and never performs network
calls.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOOL_PROFILE_PREFIXES: dict[str, tuple[str, ...]] = {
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
    "consolidated": ("otask_",),  # Same as full, but _CONSOLIDATED_REPLACED is excluded
    "meta": (
        "otask_tool_search",
        "otask_tool_schema",
        "otask_schema_summary",
        "otask_call",
        "otask_call_batch",
        "otask_help",
        "otask_list_prompts",
    ),
}

_CORE_TOOLS: frozenset[str] = frozenset({
    "otask_task_get",
    "otask_tasks_list",
    "otask_tasks_compact_list",
    "otask_tasks_for_member",
    "otask_task_tree",
    "otask_tasks_digest",
    "otask_task_calendar",
    "otask_task_month_calendar",
    "otask_task_create",
    "otask_task_create_subtask",
    "otask_task_patch",
    "otask_task_complete",
    "otask_task_update",
    "otask_task_delete",
    "otask_task_move",
    "otask_task_set_parent",
    "otask_task_timer_start",
    "otask_task_timer_stop",
    "otask_comment_add",
    "otask_comments_list",
    "otask_project_get",
    "otask_projects_list",
    "otask_project_tasks",
    "otask_board_snapshot",
    "otask_member_resolve",
    "otask_members_list",
    "otask_workspace_overview",
    "otask_workspace_resolve",
    "otask_tag_create",
    "otask_tag_update",
    "otask_global_search",
})

DOMAIN_PREFIXES: list[tuple[str, str]] = [
    ("crm", "otask_crm_"),
    ("projects", "otask_project_"),
    ("projects", "otask_projects_"),
    ("projects", "otask_board_"),
    ("tasks", "otask_task_"),
    ("tasks", "otask_tasks_"),
    ("tasks", "otask_kanban_"),
    ("comments", "otask_comment_"),
    ("comments", "otask_comments_"),
    ("custom-fields", "otask_custom_field_"),
    ("custom-fields", "otask_custom_fields_"),
    ("tags", "otask_tag_"),
    ("tasks", "otask_task_column_"),
    ("tasks", "otask_task_columns"),
    ("knowledge-base", "otask_article_"),
    ("knowledge-base", "otask_articles_"),
    ("clients", "otask_client_"),
    ("clients", "otask_clients_"),
    ("members", "otask_member_"),
    ("members", "otask_members_"),
    ("roles", "otask_role_"),
    ("roles", "otask_roles_"),
    ("reporting", "otask_report_"),
    ("finance", "otask_payment_"),
    ("finance", "otask_payments_"),
    ("storage", "otask_storage_"),
    ("workspace", "otask_workspace_"),
    ("users", "otask_user_"),
    ("metadata", "otask_endpoint_"),
]

SPECIAL_DOMAIN: dict[str, str] = {
    "otask_auth_status": "auth",
    "otask_global_search": "search",
    "otask_health": "system",
    "otask_raw_request": "escape-hatch",
    "otask_teams_list": "workspace",
    "otask_workspace_resolve": "workspace",
    "otask_help": "system",
    "otask_tool_search": "discovery",
    "otask_tool_schema": "discovery",
    "otask_schema_summary": "discovery",
    "otask_call": "discovery",
    "otask_call_batch": "discovery",
    "otask_list_prompts": "discovery",
}

WRITE_SUFFIXES: tuple[str, ...] = (
    "_create", "_update", "_delete", "_destroy", "_remove", "_cancel",
    "_invite", "_accept", "_change_role", "_add", "_start", "_stop",
    "_move", "_archive", "_duplicate", "_set_parent", "_set_reminder",
    "_remove_reminder", "_disable_recurring", "_update_recurring",
    "_update_picture", "_file_upload", "_download", "_upload", "_rename",
    "_create_folder", "_submit", "_patch",
)

# Mapping from user-facing domain names to internal domain tags
# used by classify_domain(). System domains are always included.
DOMAIN_TOOL_MAP: dict[str, frozenset[str]] = {
    "tasks": frozenset({"tasks", "comments", "kanban", "tags", "custom-fields"}),
    "projects": frozenset({"projects", "boards"}),
    "crm": frozenset({"crm"}),
    "members": frozenset({"members", "roles"}),
    "finance": frozenset({"finance"}),
    "storage": frozenset({"storage"}),
    "articles": frozenset({"knowledge-base"}),
    "clients": frozenset({"clients"}),
}

# Domains that are always included regardless of OTASK_TOOL_DOMAINS
SYSTEM_DOMAINS: frozenset[str] = frozenset({
    "workspace", "users", "auth", "system", "metadata", "search",
    "escape-hatch", "reporting", "uncategorized",
})


@dataclass(frozen=True)
class InventoryRow:
    tool: str
    domain: str
    profiles: tuple[str, ...]


def _is_tool_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(
        isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "tool"
        for dec in node.decorator_list
    )


def extract_tool_names(server_source: str) -> list[str]:
    """Return ``@*.tool()`` function names in source order (top-level or nested)."""

    tree = ast.parse(server_source)
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_tool_function(node):
            names.append(node.name)
    return names


def classify_domain(tool_name: str) -> str:
    """Classify a tool into one deterministic domain bucket."""

    if tool_name in SPECIAL_DOMAIN:
        return SPECIAL_DOMAIN[tool_name]
    for domain, prefix in DOMAIN_PREFIXES:
        if tool_name.startswith(prefix):
            return domain
    return "uncategorized"


def expand_domains(user_domains: set[str]) -> set[str]:
    """Expand user-facing domain names (tasks, crm) to internal domain tags."""
    expanded = set(SYSTEM_DOMAINS)
    for d in user_domains:
        mapped = DOMAIN_TOOL_MAP.get(d)
        if mapped is not None:
            expanded |= mapped
        else:
            expanded.add(d)  # pass through unknowns for forward compat
    return expanded


def domains_for_tool(tool_name: str, allowed_domains: set[str]) -> bool:
    """Return True if tool belongs to one of the allowed domains."""
    tool_domain = classify_domain(tool_name)
    return tool_domain in allowed_domains


def classify_profiles(tool_name: str) -> tuple[str, ...]:
    """Return sorted tuple of matching profile names."""

    matches = [
        profile
        for profile, prefixes in TOOL_PROFILE_PREFIXES.items()
        if any(tool_name.startswith(prefix) for prefix in prefixes)
    ]
    if tool_name in _CORE_TOOLS:
        matches.append("core")
    return tuple(sorted(matches))


def classify_operation(tool_name: str) -> str:
    """Return 'write' or 'read' based on tool name suffix."""

    if tool_name.endswith(WRITE_SUFFIXES):
        return "write"
    return "read"


PLAN_GATED_TOOLS: frozenset[str] = frozenset({
    "otask_clients_list",
    "otask_workspace_statistics",
    "otask_project_boards_list",
    "otask_project_boards_compact_list",
    "otask_boards_compact_list",
    "otask_project_board_columns_list",
    "otask_board_columns_list",
})


def is_plan_gated_tool(tool_name: str) -> bool:
    """Return True when a tool may return plan-gated 403/404 on some workspaces."""

    return tool_name in PLAN_GATED_TOOLS


def domain_tag(tool_name: str) -> str:
    """Return a tag like '[tasks/read]' for a tool."""

    domain = classify_domain(tool_name)
    operation = classify_operation(tool_name)
    tag = f"[{domain}/{operation}]"
    if is_plan_gated_tool(tool_name):
        return f"{tag} [restricted/plan-gated]"
    return tag


def build_inventory(tool_names: list[str]) -> dict[str, Any]:
    """Build machine-readable inventory report."""

    rows = [
        InventoryRow(tool=name, domain=classify_domain(name), profiles=classify_profiles(name))
        for name in sorted(tool_names)
    ]

    domain_counts: dict[str, int] = {}
    profile_counts: dict[str, int] = {name: 0 for name in sorted(TOOL_PROFILE_PREFIXES)}
    profile_counts["core"] = 0
    for row in rows:
        domain_counts[row.domain] = domain_counts.get(row.domain, 0) + 1
        for profile in row.profiles:
            profile_counts[profile] = profile_counts.get(profile, 0) + 1

    return {
        "meta": {
            "source": "src/otask_mcp/server.py",
            "classification": {
                "domain_strategy": "exact-name overrides then first-prefix match",
                "profile_strategy": "all matching prefix groups",
            },
        },
        "totals": {
            "tools": len(rows),
            "domains": len(domain_counts),
        },
        "domains": {k: domain_counts[k] for k in sorted(domain_counts)},
        "profiles": {k: profile_counts[k] for k in sorted(profile_counts)},
        "tools": [
            {"name": row.tool, "domain": row.domain, "profiles": list(row.profiles)}
            for row in rows
        ],
    }


def render_inventory_markdown(report: dict[str, Any]) -> str:
    """Render a concise markdown artifact from inventory JSON."""

    lines: list[str] = ["# oTask MCP Tool Inventory", ""]
    totals = report["totals"]
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Total tools: {totals['tools']}")
    lines.append(f"- Domain buckets: {totals['domains']}")
    lines.append("")

    lines.append("## Domain counts")
    lines.append("")
    for domain, count in report["domains"].items():
        lines.append(f"- {domain}: {count}")
    lines.append("")

    lines.append("## Profile counts")
    lines.append("")
    for profile, count in report["profiles"].items():
        lines.append(f"- {profile}: {count}")
    lines.append("")

    lines.append("## Tools")
    lines.append("")
    for row in report["tools"]:
        profiles = ", ".join(row["profiles"]) if row["profiles"] else "-"
        lines.append(f"- `{row['name']}` — domain: `{row['domain']}`; profiles: `{profiles}`")

    return "\n".join(lines) + "\n"


def build_inventory_from_server_path(server_path: Path) -> dict[str, Any]:
    """Build inventory by scanning server.py plus modular tool files.

    Split-wave compatibility: during migration from a monolithic server.py to
    ``src/otask_mcp/tools/*.py``, this keeps inventory totals stable and
    deterministic.
    """

    source_paths: list[Path] = [server_path]
    tools_dir = server_path.parent / "tools"
    if tools_dir.is_dir():
        source_paths.extend(sorted(path for path in tools_dir.glob("*.py") if path.name != "__init__.py"))

    tool_names: list[str] = []
    for path in source_paths:
        source = path.read_text(encoding="utf-8")
        tool_names.extend(extract_tool_names(source))

    report = build_inventory(tool_names)
    report["meta"]["source"] = [str(path) for path in source_paths]
    return report
