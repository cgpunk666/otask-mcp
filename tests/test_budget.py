"""CI token-budget guard for oTask MCP tool profiles.

Measures tool count, total schema chars, total description chars, and total
parameter description chars for key profiles with short descriptions enabled.

Fails CI if any metric exceeds its threshold.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# ---------------------------------------------------------------------------
# Thresholds — recalibrated post-1.6.0 gaps (measured 2026-06-03, 274 tools full / 214 consolidated exposed)
# core+short:          34 tools / ~28k schema chars (v1.6.0: 30 + headroom for core allowlist growth)
# consolidated+short: 231 tools = 291 total − 60 _CONSOLIDATED_REPLACED.
#   The +6 from the previous 225 budget comes from Wave 0A/B gap-closure
#   additions that lack consolidated equivalents: article_children,
#   article_duplicate, crm_company_duplicate, crm_contact_duplicate,
#   crm_deal_duplicate, crm_deals_bulk_delete, crm_funnel_duplicate,
#   crm_funnel_get, crm_tasks_columns, project_application_*,
#   project_tasks_bulk_destroy, storage_media_download_generate,
#   task_duplicate, and several other intentionally standalone tools.
#   No consolidated tool covers these edge actions — raising budget to
#   reflect the true artifact count is correct per product intent.
# ---------------------------------------------------------------------------
BUDGET = {
    "core+short": {
        "max_tools": 34,
        "max_schema_chars": 28_000,
        "max_desc_chars": 12_000,
        "max_param_chars": 12_000,
    },
    "consolidated+short": {
        "max_tools": 231,  # Wave 0A/B gap closure: 6 intentional standalone additions
        "max_schema_chars": 102_000,
        "max_desc_chars": 14_000,
        "max_param_chars": 10_000,
    },
}


def _compute_param_chars(schema: dict[str, Any]) -> int:
    """Sum title/description lengths of all leaf parameters in a JSON schema object."""
    if not isinstance(schema, dict):
        return 0
    total = 0
    props = schema.get("properties", {})
    if isinstance(props, dict):
        for prop_name, prop_schema in props.items():
            if isinstance(prop_schema, dict):
                # FastMCP uses 'title' for parameter names;
                # also check 'description' for libraries that use it
                title = prop_schema.get("title", "")
                desc = prop_schema.get("description", "")
                if isinstance(title, str):
                    total += len(title)
                if isinstance(desc, str):
                    total += len(desc)
                # Recurse into nested objects
                if prop_schema.get("type") == "object":
                    total += _compute_param_chars(prop_schema)
    # Also check array items
    items = schema.get("items")
    if isinstance(items, dict):
        items_props = items.get("properties", {})
        if isinstance(items_props, dict):
            for prop_schema in items_props.values():
                if isinstance(prop_schema, dict):
                    title = prop_schema.get("title", "")
                    desc = prop_schema.get("description", "")
                    if isinstance(title, str):
                        total += len(title)
                    if isinstance(desc, str):
                        total += len(desc)
    return total


def _simulate_short_description(desc: str) -> str:
    """Truncate description the same way apply_tool_profile does for OTASK_SHORT_DESCRIPTIONS=1."""
    tag_prefix = ""
    rest = desc
    if desc.startswith("["):
        bracket_end = desc.find("] ")
        if bracket_end != -1:
            tag_prefix = desc[: bracket_end + 2]
            rest = desc[bracket_end + 2 :]
    first_line = rest.split("\n")[0]
    if ". " in first_line:
        first_sentence = first_line.split(". ")[0] + "."
    else:
        first_sentence = first_line
    if len(first_sentence) > 150:
        first_sentence = first_sentence[:147] + "..."
    return tag_prefix + first_sentence


def _compute_budget_metrics(
    tool_dict: dict[str, Any],
    keep_names: set[str],
    *,
    short: bool = False,
) -> dict[str, Any]:
    """Measure tool count, schema chars, desc chars, param chars for a set of tool names."""
    tools = {name: tool_dict[name] for name in keep_names if name in tool_dict}

    tool_count = len(tools)
    total_schema_chars = 0
    total_desc_chars = 0
    total_param_chars = 0

    for name, tool in sorted(tools.items()):
        # Schema chars: the full JSON schema as a JSON string
        params = getattr(tool, "parameters", None) or {}
        schema_json = json.dumps(params, ensure_ascii=False, separators=(",", ":"))
        total_schema_chars += len(schema_json)

        # Desc chars: domain-tagged description (simulated)
        desc = getattr(tool, "description", None) or ""
        if short:
            desc = _simulate_short_description(desc)
        total_desc_chars += len(desc)

        # Param chars: sum of all parameter description strings in the schema
        total_param_chars += _compute_param_chars(params)

    return {
        "tool_count": tool_count,
        "total_schema_chars": total_schema_chars,
        "total_desc_chars": total_desc_chars,
        "total_param_chars": total_param_chars,
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_core_short_budget() -> None:
    """core+short must stay within CI budget thresholds."""
    from otask_mcp.server import (
        _domain_tag,
        _resolve_tool_profile_selection,
        mcp,
    )

    # Build domain-tagged descriptions (as apply_tool_profile does at startup)
    tool_dict = dict(mcp._tool_manager._tools)
    for name, tool in tool_dict.items():
        desc = tool.description or ""
        if not desc.startswith("["):
            tag = _domain_tag(name)
            tool.description = f"{tag} {desc}"

    # Resolve core profile
    all_names = set(tool_dict.keys())
    keep = _resolve_tool_profile_selection(
        available_tool_names=all_names,
        profile_name="core",
    )

    metrics = _compute_budget_metrics(tool_dict, keep, short=True)
    budget = BUDGET["core+short"]

    assert metrics["tool_count"] <= budget["max_tools"], (
        f"core+short tool count {metrics['tool_count']} > {budget['max_tools']}"
    )
    assert metrics["total_schema_chars"] <= budget["max_schema_chars"], (
        f"core+short schema chars {metrics['total_schema_chars']} > {budget['max_schema_chars']}"
    )
    assert metrics["total_desc_chars"] <= budget["max_desc_chars"], (
        f"core+short desc chars {metrics['total_desc_chars']} > {budget['max_desc_chars']}"
    )
    assert metrics["total_param_chars"] <= budget["max_param_chars"], (
        f"core+short param chars {metrics['total_param_chars']} > {budget['max_param_chars']}"
    )


def test_consolidated_short_budget() -> None:
    """consolidated+short must stay within CI budget thresholds."""
    from otask_mcp.server import (
        _CONSOLIDATED_REPLACED,
        _TOOL_PROFILE_PREFIXES,
        _domain_tag,
        _matches_any_prefix,
        mcp,
    )

    # Build domain-tagged descriptions
    tool_dict = dict(mcp._tool_manager._tools)
    for name, tool in tool_dict.items():
        desc = tool.description or ""
        if not desc.startswith("["):
            tag = _domain_tag(name)
            tool.description = f"{tag} {desc}"

    # Resolve consolidated profile
    all_names = set(tool_dict.keys())
    prefixes = _TOOL_PROFILE_PREFIXES["consolidated"]
    keep = {n for n in all_names if _matches_any_prefix(n, prefixes)}
    keep -= _CONSOLIDATED_REPLACED

    metrics = _compute_budget_metrics(tool_dict, keep, short=True)
    budget = BUDGET["consolidated+short"]

    assert metrics["tool_count"] <= budget["max_tools"], (
        f"consolidated+short tool count {metrics['tool_count']} > {budget['max_tools']}"
    )
    assert metrics["total_schema_chars"] <= budget["max_schema_chars"], (
        f"consolidated+short schema chars {metrics['total_schema_chars']} > {budget['max_schema_chars']}"
    )
    assert metrics["total_desc_chars"] <= budget["max_desc_chars"], (
        f"consolidated+short desc chars {metrics['total_desc_chars']} > {budget['max_desc_chars']}"
    )
    assert metrics["total_param_chars"] <= budget["max_param_chars"], (
        f"consolidated+short param chars {metrics['total_param_chars']} > {budget['max_param_chars']}"
    )


def test_budget_reports_actual_metrics() -> None:
    """Sanity: metrics are sensible (non-zero, within order-of-magnitude)."""
    from otask_mcp.server import _domain_tag, mcp

    tool_dict = dict(mcp._tool_manager._tools)
    for name, tool in tool_dict.items():
        desc = tool.description or ""
        if not desc.startswith("["):
            tag = _domain_tag(name)
            tool.description = f"{tag} {desc}"

    metrics = _compute_budget_metrics(tool_dict, set(tool_dict.keys()), short=False)

    assert metrics["tool_count"] > 100, f"Expected >100 tools, got {metrics['tool_count']}"
    assert metrics["total_schema_chars"] > 50_000, "Schema chars unexpectedly low"
    assert metrics["total_desc_chars"] > 20_000, "Desc chars unexpectedly low"
