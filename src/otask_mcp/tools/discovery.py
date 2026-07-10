"""Meta-profile discovery tools for oTask MCP.

Provides ``otask_help``, ``otask_tool_search``, ``otask_tool_schema``,
``otask_schema_summary``, and ``otask_call`` — a compact set of meta-tools
that let agents discover and invoke oTask functionality without loading the
full 160+ tool catalog.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from mcp.server.fastmcp import FastMCP

from otask_mcp.tools._annotations import _ann

from ..context import ToolContext
from ..endpoints import search_endpoints
from ..progress import report_if_available
from ..prompts_markup import MARKUP_PROMPT_NAMES, markup_prompt_text
from ..server_core import (
    _validation_error,
)
from ..tool_inventory import (
    classify_domain,
    classify_operation,
    domain_tag,
    is_plan_gated_tool,
)
from ..tracing import get_tracer
from ._destructive_preview import (
    execute_otask_call as _execute_otask_call,
)
from .compact_output import compact_api_response

# ── Schema cache (in-memory, survives across calls within same process) ──────
_SCHEMA_CACHE: dict[str, dict[str, Any]] = {}
_SCHEMA_CACHE_MAXSIZE = 200

# ── Search auto-expand: domain synonyms for 0-result recovery ────────────────
# _RU_EN is lazy-imported from ._ru_en_map only when otask_tool_search is called
# and Russian-language tokens are detected.

# Max tools returned after RU translation / synonym expansion (noisy broad matches).
_SEARCH_MAX_RESULTS_RU = 30

# Sort tier: lower sorts earlier (higher priority).
_RELEVANCE_KIND_ORDER: dict[str, int] = {
    "exact_name": 0,
    "name_start": 1,
    "name_contains": 2,
    "word_match": 3,
    "desc_contains": 4,
    "weak": 5,
    "no_query": 6,
}

# ── Consolidated query config: hints + priority tools for discovery search ──
# Single source of truth replacing the previous _QUERY_NAME_HINTS,
# _QUERY_PRIORITY_TOOLS, and _SINGLE_TOKEN_PRIORITY_TOOLS dicts.
# Each entry may have:
#   "hints"    — tool-name substrings for broader matching (_QUERY_NAME_HINTS)
#   "priority" — specific tool names to promote in results (_QUERY_PRIORITY_TOOLS)
# Entries with priority but no _single_token_only flag apply to multi-token queries.
_QUERY_CONFIG: dict[str, dict[str, Any]] = {
    "performer": {
        "hints": ("member", "members", "performer"),
        "priority": ("otask_member_resolve", "otask_members_list", "otask_task_patch"),
    },
    "performers": {
        "hints": ("member", "members", "performer"),
        "priority": ("otask_member_resolve", "otask_members_list", "otask_task_patch"),
    },
    "member": {
        "hints": ("member", "members"),
        "priority": ("otask_member_resolve", "otask_members_list", "otask_task_patch"),
    },
    "members": {
        "hints": ("member", "members"),
    },
    "client": {
        "hints": ("client", "crm", "company"),
    },
    "clients": {
        "hints": ("client", "crm", "company"),
    },
    "company": {
        "hints": ("company", "crm", "client"),
    },
    "companies": {
        "hints": ("company", "crm", "client"),
    },
    "view": {
        "hints": ("view", "display", "show"),
        "priority": ("otask_tasks_list", "otask_projects_list", "otask_crm_deals_list"),
    },
    "add": {
        "hints": ("add", "create", "comment"),
    },
    "complete": {
        "priority": ("otask_task_complete", "otask_task_patch", "otask_task_checklist_change_status"),
    },
    "done": {
        "priority": ("otask_task_complete", "otask_task_patch"),
    },
    "completed": {
        "priority": ("otask_task_complete", "otask_task_patch"),
    },
    "create": {
        "priority": ("otask_task_create", "otask_project_create", "otask_crm_deal_create"),
    },
    "delete": {
        "priority": ("otask_task_delete", "otask_payments_delete", "otask_crm_deal_delete"),
    },
    "payment": {
        "priority": ("otask_payment_create", "otask_payments_list", "otask_payments_delete"),
    },
    # Single-token-only priorities (only promoted on bare single-token queries)
    "task": {
        "priority": ("otask_task_create", "otask_tasks_list", "otask_task_get"),
        "_single_token_only": True,
    },
    "tasks": {
        "priority": ("otask_tasks_list", "otask_task_create", "otask_task_get"),
        "_single_token_only": True,
    },
}

# Derived dicts for backward compatibility with existing helper functions.
_QUERY_NAME_HINTS: dict[str, tuple[str, ...]] = {
    k: v["hints"] for k, v in _QUERY_CONFIG.items() if "hints" in v
}
_QUERY_PRIORITY_TOOLS: dict[str, tuple[str, ...]] = {
    k: v["priority"]
    for k, v in _QUERY_CONFIG.items()
    if "priority" in v and not v.get("_single_token_only")
}
_SINGLE_TOKEN_PRIORITY_TOOLS: dict[str, tuple[str, ...]] = {
    k: v["priority"]
    for k, v in _QUERY_CONFIG.items()
    if "priority" in v and v.get("_single_token_only")
}

# User-facing search categories (distinct from classify_domain internal tags)
_SEARCH_CATEGORIES: frozenset[str] = frozenset({
    "tasks",
    "projects",
    "finance",
    "crm",
    "storage",
    "articles",
    "members",
    "workspace",
    "discovery",
})

_SEARCH_SYNONYMS: dict[str, list[str]] = {
    "tasks": ["projects", "boards"],
    "projects": ["tasks", "boards"],
    "crm": ["clients", "contacts"],
    "members": ["accounts", "users"],
    "finance": ["payments", "budget"],
    "clients": ["crm", "companies"],
    "storage": ["files", "documents"],
    "articles": ["wiki", "knowledge"],
    # Russian → English fallbacks
    "задачи": ["tasks"],
    "проекты": ["projects"],
    "клиенты": ["crm", "clients"],
    "сотрудники": ["members"],
    "финансы": ["finance"],
    "платежи": ["finance", "payments"],
    "сделки": ["crm", "deals"],
    "контакты": ["crm", "contacts"],
    "файлы": ["storage"],
    "доски": ["boards"],
    "отчёты": ["reports"],
    "статьи": ["articles"],
    "склад": ["storage"],
}


def _classify_search_category(tool_name: str) -> str:
    """Map a tool name to a user-facing search category.

    Categories are coarser than ``classify_domain`` internal tags and are used
    by the ``category`` filter on ``otask_tool_search``.
    """

    if tool_name.startswith(("otask_task", "otask_tasks", "otask_kanban")):
        return "tasks"
    if tool_name.startswith(
        ("otask_comment", "otask_comments", "otask_tag", "otask_custom_field")
    ):
        return "tasks"
    if tool_name.startswith(("otask_task_column", "otask_task_columns")):
        return "tasks"
    if tool_name.startswith(("otask_project", "otask_projects", "otask_board")):
        return "projects"
    if tool_name.startswith(("otask_payment", "otask_payments")):
        return "finance"
    if tool_name.startswith(
        (
            "otask_crm_deal",
            "otask_crm_deals",
            "otask_crm_company",
            "otask_crm_companies",
            "otask_crm_contact",
            "otask_crm_contacts",
            "otask_crm_funnel",
        )
    ):
        return "crm"
    if tool_name.startswith("otask_storage"):
        return "storage"
    if tool_name.startswith(("otask_article", "otask_articles")):
        return "articles"
    if tool_name.startswith(
        ("otask_member", "otask_members", "otask_role", "otask_roles", "otask_team")
    ):
        return "members"
    if tool_name.startswith("otask_workspace"):
        return "workspace"
    if tool_name.startswith(
        (
            "otask_schema",
            "otask_tool",
            "otask_help",
            "otask_call",
        )
    ):
        return "discovery"
    if tool_name in ("otask_teams_list",):
        return "workspace"
    return "discovery" if classify_domain(tool_name) == "discovery" else "workspace"


def _extract_required_params(tool_obj: Any) -> list[str]:
    """Return required parameter names from a tool's JSON schema."""
    params = getattr(tool_obj, "parameters", None)
    if not params or not isinstance(params, dict):
        return []
    required: list[str] = params.get("required", []) or []
    properties = params.get("properties", {}) or {}
    if not isinstance(properties, dict):
        return list(required)
    return [p for p in required if p in properties]

def _canonical_help_topic(value: str) -> str:
    """Normalize help topic input for lookup (spaces/underscores/hyphens equivalent)."""

    return re.sub(r"[\s_-]+", "-", (value or "").lower().strip())


# ── Help topics (on-demand loaded from help_topics/ directory) ──────────────
# Each topic is a separate file under help_topics/ to avoid loading hundreds of
# lines of markdown on every tool call. Topics are loaded only when otask_help
# is actually called.

_HELP_TOPIC_NAMES: tuple[str, ...] = (
    "getting_started",
    "ws_slug",
    "assign-performer",
    "create-subtask",
    "create-task",
    "update-task",
    "task-description",
    "kb-links",
    "complete-task",
    "create-project",
    "manage-priorities",
    "payments",
    "articles",
    "crm-deal",
    "crm-delete",
    "boards",
    "performance",
    "members",
    "tasks-overview",
    "workspace-setup",
    "all-topics",
)


def _load_help_topic(topic_name: str) -> dict[str, Any] | None:
    """Load a single help topic from its file under help_topics/.

    Returns None when the topic does not exist.
    """
    import importlib.util
    import os

    # Hyphenated names (e.g. "all-topics") → underscore module names (e.g. "all_topics")
    module_name = topic_name.replace("-", "_")
    filepath = os.path.join(
        os.path.dirname(__file__),
        "help_topics",
        f"{module_name}.py",
    )
    if not os.path.isfile(filepath):
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            f"otask_mcp.tools.help_topics.{module_name}", filepath
        )
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.load()
    except Exception:
        return None


def _load_all_help_topics() -> dict[str, dict[str, Any]]:
    """Load every help topic into a single dict (used for 'all' and index views)."""
    result: dict[str, dict[str, Any]] = {}
    for name in _HELP_TOPIC_NAMES:
        entry = _load_help_topic(name)
        if entry is not None:
            result[name] = entry
    return result


def _resolve_help_topic(topic: str) -> str | None:
    """Return the topic name for *topic*, or None when unknown."""
    normalized = _canonical_help_topic(topic)
    if not normalized:
        return None

    # Build canonical mapping from known topic names
    canonical_keys = {_canonical_help_topic(key): key for key in _HELP_TOPIC_NAMES}

    if normalized in canonical_keys:
        return canonical_keys[normalized]

    for canonical_key, original_key in canonical_keys.items():
        if normalized in canonical_key or canonical_key in normalized:
            return original_key

    return None

# ── Relevance scoring helpers ────────────────────────────────────────────────

def _tokenize_query(value: str) -> list[str]:
    """Tokenize free-text queries into lowercase search tokens."""
    return [tok for tok in re.findall(r"\w+", (value or "").casefold()) if tok]


def _translate_ru_query(query: str) -> tuple[str, bool]:
    """Replace known Russian tokens with English equivalents for tool-name search."""

    # Lazy-import RU→EN map — only loaded when otask_tool_search is called
    # with Russian-language tokens.
    from ._ru_en_map import _RU_EN  # lazy import

    tokens = _tokenize_query(query)
    if not tokens:
        return query, False

    translated: list[str] = []
    expanded = False
    for tok in tokens:
        en = _RU_EN.get(tok)
        if en:
            translated.append(en)
            expanded = True
        else:
            translated.append(tok)
    return " ".join(translated), expanded


def _token_matches_tool(tok: str, tool_name: str, description: str) -> bool:
    """Return True when *tok* matches tool name, description, or name hints."""
    hay_name_raw = tool_name.casefold()
    hay_name_split = hay_name_raw.replace("_", " ")
    hay_desc = description.casefold()
    if tok in hay_name_raw or tok in hay_name_split or tok in hay_desc:
        return True
    for hint in _QUERY_NAME_HINTS.get(tok, ()):
        if hint in hay_name_raw or hint in hay_name_split:
            return True
    return False


def _matches_query_tokens(query: str, tool_name: str, description: str) -> bool:
    """Match query tokens against tool name/description.

    Requires every token to be present either in name or description.
    Supports both underscored tokens (e.g. ``task_get``) and split-name tokens.
    """
    tokens = _tokenize_query(query)
    if not tokens:
        return True
    return all(_token_matches_tool(tok, tool_name, description) for tok in tokens)


def _compute_relevance(query: str, tool_name: str, description: str) -> dict[str, Any]:
    """Compute a relevance score (0.0-1.0) and match kind for a tool result.

    Scoring tiers:
    - exact_name: query == tool name (score 1.0)
    - name_start: query starts the tool name (score 0.9)
    - name_contains: query is substring of tool name (score 0.8)
    - word_match: query is a whole word in tool name or description (score 0.6)
    - desc_contains: query in description only (score 0.4)
    """

    q = (query or "").strip().casefold()
    if not q:
        return {"score": 1.0, "kind": "no_query"}

    tn = tool_name.casefold()
    desc = description.casefold()

    # Exact name match (e.g., "otask_health")
    if q == tn:
        return {"score": 1.0, "kind": "exact_name"}

    # Query starts the tool name (e.g., "otask_task" matching "otask_task_get")
    if tn.startswith(q):
        return {"score": 0.9, "kind": "name_start"}

    # Query is substring of tool name
    if q in tn:
        return {"score": 0.85, "kind": "name_contains"}

    # Hint-aware token match (e.g. performer → otask_member_resolve)
    for tok in _tokenize_query(query):
        if _token_matches_tool(tok, tool_name, description):
            hay_name_raw = tool_name.casefold()
            if tok not in hay_name_raw and tok not in hay_name_raw.replace("_", " "):
                return {"score": 0.82, "kind": "name_contains"}

    # Query as whole word in name or description
    q_words = set(q.split())
    tn_words = set(tn.replace("_", " ").split())
    desc_words = set(desc.split())
    if q_words & tn_words or q_words & desc_words:
        return {"score": 0.6, "kind": "word_match"}

    # Query in description only
    if q in desc:
        return {"score": 0.4, "kind": "desc_contains"}

    return {"score": 0.3, "kind": "weak"}


def _search_result_sort_key(result: dict[str, Any]) -> tuple[int, float, str]:
    """Sort search hits: relevance kind tier, then score, then stable name."""
    kind = result.get("relevance_kind", "weak")
    tier = _RELEVANCE_KIND_ORDER.get(kind, 99)
    score = float(result.get("relevance_score", 0.0))
    return (tier, -score, result.get("name", ""))


def _promote_priority_tools(
    results: list[dict[str, Any]],
    query: str,
) -> list[dict[str, Any]]:
    """Move intent-specific tools to the front while preserving relative order elsewhere."""
    tokens = _tokenize_query(query)
    priority_names: list[str] = []
    for tok in tokens:
        for name in _QUERY_PRIORITY_TOOLS.get(tok, ()):
            if name not in priority_names:
                priority_names.append(name)
    if not priority_names and len(tokens) == 1:
        priority_names = list(_SINGLE_TOKEN_PRIORITY_TOOLS.get(tokens[0], ()))
    if not priority_names:
        return results

    by_name = {r["name"]: r for r in results}
    promoted = [by_name[name] for name in priority_names if name in by_name]
    if not promoted:
        return results
    rest = [r for r in results if r["name"] not in priority_names]
    return promoted + rest


def _cap_search_results(
    results: list[dict[str, Any]],
    *,
    ru_expanded: bool,
    auto_expanded: bool,
) -> list[dict[str, Any]]:
    """Limit noisy post-translation / synonym-expanded result sets."""

    if not results:
        return results
    if ru_expanded:
        results = _filter_ru_noisy_results(results)
    if ru_expanded or auto_expanded:
        return results[:_SEARCH_MAX_RESULTS_RU]
    if len(results) > _SEARCH_MAX_RESULTS_RU:
        return results[:_SEARCH_MAX_RESULTS_RU]
    return results


_RU_STRONG_RELEVANCE_KINDS = frozenset({"exact_name", "name_start", "name_contains", "word_match"})


def _filter_ru_noisy_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop weak fuzzy hits after RU translation when stronger matches exist."""

    strong = [row for row in results if row.get("relevance_kind") in _RU_STRONG_RELEVANCE_KINDS]
    if len(strong) >= 3:
        return strong
    without_weak = [row for row in results if row.get("relevance_kind") != "weak"]
    return without_weak or results[: min(len(results), _SEARCH_MAX_RESULTS_RU)]


def _find_related_tools(tool_name: str, domain: str, all_tools: dict[str, Any]) -> list[str]:
    """Find related tools in the same domain, excluding the given tool.

    Prioritizes tools with the same prefix pattern (e.g., for ``otask_task_get``,
    returns other ``otask_task_*`` tools first, then other tools in the same
    domain).
    """

    # Extract prefix: the tool name up to the last underscore segment
    parts = tool_name.rsplit("_", 1)
    if len(parts) == 2:
        prefix, _suffix = parts
    else:
        prefix = ""

    same_prefix: list[str] = []
    same_domain: list[str] = []

    for other_name in sorted(all_tools.keys()):
        if other_name == tool_name:
            continue
        other_domain = classify_domain(other_name)
        if other_domain != domain:
            continue

        # Prefer tools with same prefix pattern
        if prefix and other_name.startswith(prefix + "_"):
            same_prefix.append(other_name)
        else:
            same_domain.append(other_name)

    # Return up to 5 related tools: same-prefix first, then same-domain
    result = same_prefix[:3] + same_domain[:2]
    return result[:5]


def _infer_example_args(tool_obj: Any) -> dict[str, Any]:
    """Infer example arguments from the tool's parameter schema.

    Uses required parameters and fills in sensible placeholder values based
    on type hints in the JSON schema.
    """

    params = getattr(tool_obj, "parameters", None)
    if not params or not isinstance(params, dict):
        return {}

    required: list[str] = params.get("required", []) or []
    properties: dict[str, Any] = params.get("properties", {}) or {}

    if not required or not properties:
        return {}

    example: dict[str, Any] = {}
    for field_name in required:
        prop = properties.get(field_name, {})
        if not isinstance(prop, dict):
            continue
        ptype = prop.get("type", "string")
        if isinstance(ptype, list):
            ptype = ptype[0] if ptype else "string"

        # Provide sensible placeholder values by type
        if ptype == "string":
            # Use specific hints from field name
            if field_name in ("task_slug", "slug", "name"):
                example[field_name] = "example-slug"
            elif field_name == "email":
                example[field_name] = "user@example.com"
            elif field_name == "query":
                example[field_name] = "search term"
            elif field_name == "title":
                example[field_name] = "Example Title"
            elif field_name == "action":
                if "enum" in prop:
                    example[field_name] = prop["enum"][0]
                else:
                    example[field_name] = "list"
            elif "enum" in prop:
                example[field_name] = prop["enum"][0]
            else:
                example[field_name] = "..."
        elif ptype == "integer" or ptype == "number":
            example[field_name] = 1
        elif ptype == "boolean":
            example[field_name] = True
        elif ptype == "array":
            example[field_name] = []
        elif ptype == "object":
            example[field_name] = {}
        else:
            example[field_name] = "..."

    return example


def _lookup_tool_in_registry(
    mcp_server: FastMCP,
    tool_name: str,
) -> tuple[Any | None, bool]:
    """Resolve a tool from exposed tools or the full pre-profile registry.

    Returns ``(tool_obj, exposed)``. ``tool_obj`` is ``None`` when the name
    is unknown in both registries.
    """

    exposed_tools = mcp_server._tool_manager._tools
    tool_obj = exposed_tools.get(tool_name)
    if tool_obj is not None:
        return tool_obj, True

    try:
        from ..server import _FULL_TOOL_REGISTRY
    except ImportError:
        _FULL_TOOL_REGISTRY = {}

    tool_obj = _FULL_TOOL_REGISTRY.get(tool_name)
    if tool_obj is not None:
        return tool_obj, False
    return None, False


def _summarize_schema(tool_name: str, tool_obj: Any) -> str:
    """Build a one-sentence human-friendly schema summary.

    Format: "tool does <action>, needs params <A, B, C>, returns <result>"
    """

    params = getattr(tool_obj, "parameters", None)
    description = (tool_obj.description or "").strip()

    # Strip domain tag prefix if present
    if description.startswith("[") and "] " in description:
        bracket_end = description.index("] ")
        description = description[bracket_end + 2:]

    # Extract the first sentence of the description
    first_sentence = description.split(". ")[0].split("\n")[0]
    if first_sentence.endswith("."):
        first_sentence = first_sentence[:-1]

    # Extract required params from schema
    required_params: list[str] = []
    if params and isinstance(params, dict):
        required = params.get("required", []) or []
        properties = params.get("properties", {})
        if isinstance(properties, dict):
            required_params = [p for p in required if p in properties]

    if required_params:
        params_str = ", ".join(f"`{p}`" for p in required_params)
        return f"{first_sentence} — needs: {params_str}"
    else:
        return f"{first_sentence} — takes no required parameters"


def register_discovery_tools(
    mcp_server: FastMCP, *, ctx: ToolContext
) -> dict[str, Any]:
    """Register meta-profile discovery tools.

    These tools let agents discover and call oTask functionality
    through a compact 5-tool interface.
    """

    # ── otask_help ──────────────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_help(topic: str | None = None) -> dict[str, Any]:
        """Get usage guidance for common oTask workflows.

        Returns a summary, relevant tool names, example call, tips, and
        a recommended next tool to call.

        **Topics**: getting_started, ws_slug, assign-performer, create-task, create-subtask,
        update-task, task-description, kb-links, create-project, manage-priorities, payments,
        articles, crm-deal, boards, members, tasks-overview, workspace-setup, all

        When called without ``topic``, returns a topic index. Use ``topic='all'`` for every guide.
        """

        _tools = mcp_server._tool_manager._tools
        is_restricted = len(_tools) < 10
        profile_warning = (
            "Current profile may hide some tools. "
            "Use otask_tool_search to discover exposed tools."
            if is_restricted
            else None
        )

        if topic is None or (isinstance(topic, str) and not topic.strip()):
            # Index view — only load topic summaries (no full entries)
            topic_summaries: dict[str, str] = {}
            for name in _HELP_TOPIC_NAMES:
                entry = _load_help_topic(name)
                if entry is not None:
                    topic_summaries[name] = entry["summary"]
            return {
                "ok": True,
                "topic": None,
                "available_topics": list(_HELP_TOPIC_NAMES),
                "topic_summaries": topic_summaries,
                "usage": (
                    "Call otask_help(topic='<name>') for one workflow guide, "
                    "or otask_help(topic='all') for the full guide set."
                ),
                "profile_warning": profile_warning,
            }

        normalized = _canonical_help_topic(topic)

        if normalized == "all":
            # Load all topics into guide
            all_topics = _load_all_help_topics()
            guide: dict[str, dict[str, Any]] = {}
            for name, entry in all_topics.items():
                tools_status = {
                    tn: {"callable": tn in _tools}
                    for tn in entry["tools"]
                }
                guide[name] = {
                    "summary": entry["summary"],
                    "tools": entry["tools"],
                    "next_tool": entry.get("next_tool"),
                    "tools_status": tools_status,
                }
            return {
                "ok": True,
                "topic": "all",
                "guide": guide,
                "available_topics": list(_HELP_TOPIC_NAMES),
                "profile_warning": profile_warning,
            }

        resolved_key = _resolve_help_topic(topic)
        if resolved_key is not None:
            entry = _load_help_topic(resolved_key)
            if entry is not None:
                nt = entry.get("next_tool")
                return {
                    "ok": True,
                    "topic": resolved_key,
                    "guide": entry,
                    "available_topics": list(_HELP_TOPIC_NAMES),
                    "next_tool_callable": nt in _tools if nt else None,
                    "profile_warning": profile_warning,
                }

        # Fall back to endpoint search for unknown topics
        endpoint_results = search_endpoints(query=normalized, limit=5)

        return {
            "ok": True,
            "topic": topic,
            "guide": None,
            "available_topics": list(_HELP_TOPIC_NAMES),
            "endpoint_hints": endpoint_results if endpoint_results else None,
            "next_tool_callable": None,
            "profile_warning": profile_warning,
        }

    # ── otask_tool_search ───────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_tool_search(
        query: str,
        domain: str | None = None,
        category: str | None = None,
        action: str | None = None,
        read_only: bool | None = None,
    ) -> dict[str, Any]:
        """Search the full oTask tool inventory.

        Searches the complete tool registry (including tools hidden by the
        current profile). Each result includes an ``exposed`` flag indicating
        whether the tool is directly callable through the current profile.

        Returns matching tool names with relevance scores, descriptions,
        domain tags, ``required_params``, related tools, and inferred example
        arguments. Filters:

        - ``domain`` — internal domain tag (tasks/crm/projects/members/finance/etc.)
        - ``category`` — coarse bucket: ``tasks``, ``projects``, ``finance``,
          ``crm``, ``storage``, ``articles``, ``members``, ``workspace``,
          ``discovery``
        - ``action`` — ``read`` or ``write``
        - ``read_only`` — when ``True``, only read tools

        Russian queries are supported: known Russian tokens are auto-translated
        to English before matching (e.g. ``задача`` → ``task``, ``файл`` → ``file``,
        ``исполнитель`` → ``performer``). When translation or domain synonyms
        were applied, ``auto_expanded`` is ``true``.

        Use this to discover what oTask operations are available before
        calling them with ``otask_tool_schema`` and ``otask_call``.
        """

        def _run_search(
            q: str | None,
            dom: str | None,
            cat: str | None,
            act: str | None,
            ro: bool | None,
        ) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
            _tools = mcp_server._tool_manager._tools
            q_norm = (q or "").strip().casefold()
            results: list[dict[str, Any]] = []

            try:
                from ..server import _FULL_TOOL_REGISTRY
            except ImportError:
                _FULL_TOOL_REGISTRY = {}

            if _FULL_TOOL_REGISTRY:
                search_tools = dict(_FULL_TOOL_REGISTRY)
            else:
                search_tools = dict(_tools)

            for tool_name in sorted(search_tools.keys()):
                tool_obj = search_tools[tool_name]
                tool_domain = classify_domain(tool_name)
                tool_category = _classify_search_category(tool_name)
                tool_action = classify_operation(tool_name)
                tool_tag = domain_tag(tool_name)
                description = (tool_obj.description or "").strip()

                if description.startswith("[") and "] " in description:
                    bracket_end = description.index("] ")
                    description = description[bracket_end + 2:]

                if dom and tool_domain != dom:
                    continue
                if cat and tool_category != cat:
                    continue
                if act and tool_action != act:
                    continue
                if ro and tool_action != "read":
                    continue
                if q_norm and not _matches_query_tokens(q_norm, tool_name, description):
                    continue

                relevance = _compute_relevance(q or "", tool_name, description)
                related = _find_related_tools(tool_name, tool_domain, search_tools)
                example_args = _infer_example_args(tool_obj)
                required_params = _extract_required_params(tool_obj)

                results.append({
                    "name": tool_name,
                    "description": description,
                    "domain": tool_domain,
                    "category": tool_category,
                    "action": tool_action,
                    "tag": tool_tag,
                    "plan_gated": is_plan_gated_tool(tool_name),
                    "relevance_score": relevance["score"],
                    "relevance_kind": relevance["kind"],
                    "required_params": required_params,
                    "related_tools": related,
                    "example_args": example_args,
                    "exposed": tool_name in _tools,
                    **(
                        {
                            "invoke_via": "otask_call",
                            "schema_via": "otask_tool_schema",
                            "hidden_hint": (
                                "Tool hidden in current profile — use otask_tool_schema for full "
                                "JSON Schema, then otask_call(tool_name, args)."
                            ),
                        }
                        if tool_name not in _tools
                        else {}
                    ),
                })

            results.sort(key=_search_result_sort_key)
            filters = {
                "domain": dom,
                "category": cat,
                "action": act,
                "read_only": ro,
            }
            return results, filters, search_tools

        cat_norm = (category or "").strip().casefold() or None
        if cat_norm and cat_norm not in _SEARCH_CATEGORIES:
            return _validation_error(
                method="otask_tool_search",
                endpoint="",
                error=(
                    f"Invalid category '{category}'. "
                    f"Valid values: {', '.join(sorted(_SEARCH_CATEGORIES))}"
                ),
            )

        translated_query, ru_expanded = _translate_ru_query(query or "")
        search_query = translated_query if ru_expanded else (query or "")
        if ru_expanded:
            results, filters, _ = _run_search(
                search_query, domain, cat_norm, action, read_only
            )
            auto_expanded = bool(results)
        else:
            results, filters, _ = _run_search(
                query, domain, cat_norm, action, read_only
            )
            auto_expanded = False

        # ── Auto-expand: 0 results → try domain synonyms ───────────────
        if not results:
            if domain and domain in _SEARCH_SYNONYMS:
                for synonym_domain in _SEARCH_SYNONYMS[domain]:
                    syn_results, _, _ = _run_search(
                        query, synonym_domain, cat_norm, action, read_only
                    )
                    if syn_results:
                        auto_expanded = True
                        results.extend(syn_results)
                        break

            if not results:
                query_tokens = _tokenize_query(query or "")
                query_norm = (query or "").strip().casefold()
                for ru_word, en_domains in _SEARCH_SYNONYMS.items():
                    if ru_word in query_norm or ru_word in query_tokens:
                        for en_domain in en_domains:
                            syn_results, _, _ = _run_search(
                                query, en_domain, cat_norm, action, read_only
                            )
                            if syn_results:
                                auto_expanded = True
                                results.extend(syn_results)
                                break
                        if results:
                            break

            if auto_expanded:
                seen: set[str] = set()
                deduped: list[dict[str, Any]] = []
                for r in results:
                    if r["name"] not in seen:
                        seen.add(r["name"])
                        deduped.append(r)
                results = deduped
                results.sort(key=_search_result_sort_key)

        results = _promote_priority_tools(results, search_query)
        results = _cap_search_results(
            results, ru_expanded=ru_expanded, auto_expanded=auto_expanded
        )

        return {
            "query": query,
            "filters": filters,
            "count": len(results),
            "tools": results,
            "auto_expanded": auto_expanded or ru_expanded,
        }

    # ── otask_tool_schema ───────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_tool_schema(tool_name: str) -> dict[str, Any]:
        """Return the input schema for a given tool.

        Returns the JSON Schema of the tool's parameters, including
        field names, types, defaults, and whether each field is required.

        Results are cached for the lifetime of the server process.
        """

        # ── Cache lookup ───────────────────────────────────────────────
        cache_key = f"schema:{tool_name}"
        if cache_key in _SCHEMA_CACHE:
            return dict(_SCHEMA_CACHE[cache_key])  # return a copy

        tool_obj, exposed = _lookup_tool_in_registry(mcp_server, tool_name)

        if tool_obj is None:
            domain = classify_domain(tool_name)
            action = classify_operation(tool_name)
            return _validation_error(
                method="otask_tool_schema",
                endpoint="",
                error=f"Tool '{tool_name}' not found.",
                domain=domain,
                action=action,
                remediation="Use otask_tool_search to discover available tools.",
            )

        tool_domain = classify_domain(tool_name)
        tool_action = classify_operation(tool_name)

        params = getattr(tool_obj, "parameters", None) or {}
        result: dict[str, Any] = {
            "tool_name": tool_name,
            "description": (tool_obj.description or "").strip(),
            "domain": tool_domain,
            "action": tool_action,
            "parameters": params,
            "exposed": exposed,
        }
        if not exposed:
            result["invoke_via"] = "otask_call"
            result["schema_hint"] = (
                "Tool is hidden in the current profile; full JSON Schema is included below. "
                "Invoke via otask_call(tool_name, args)."
            )
            # Surfacing properties and required from _FULL_TOOL_REGISTRY (#002).
            if isinstance(params, dict):
                result["properties"] = params.get("properties", {})
                result["required"] = params.get("required", [])
            result.setdefault("_meta", {})["schema_source"] = "full_registry_readonly"

        # ── Cache write ────────────────────────────────────────────────
        if len(_SCHEMA_CACHE) < _SCHEMA_CACHE_MAXSIZE:
            _SCHEMA_CACHE[cache_key] = result

        return result

    # ── otask_schema_summary ────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_schema_summary(tool_name: str) -> dict[str, Any]:
        """Return a human-friendly summary of what a tool does and needs.

        Returns a short description: "tool does X, needs params A,B,C,
        returns Y" — more compact than the full JSON schema from
        ``otask_tool_schema``. Use this for quick understanding of a tool
        before requesting the full parameter schema.

        Results are cached for the lifetime of the server process.
        """

        # ── Cache lookup ───────────────────────────────────────────────
        cache_key = f"summary:{tool_name}"
        if cache_key in _SCHEMA_CACHE:
            return dict(_SCHEMA_CACHE[cache_key])  # return a copy

        tool_obj, exposed = _lookup_tool_in_registry(mcp_server, tool_name)

        if tool_obj is None:
            domain = classify_domain(tool_name)
            action = classify_operation(tool_name)
            return _validation_error(
                method="otask_schema_summary",
                endpoint="",
                error=f"Tool '{tool_name}' not found.",
                domain=domain,
                action=action,
                remediation="Use otask_tool_search to discover available tools.",
            )

        tool_domain = classify_domain(tool_name)
        tool_action = classify_operation(tool_name)

        # Build the human-friendly summary sentence
        summary = _summarize_schema(tool_name, tool_obj)

        # Extract parameter names for quick reference
        params = getattr(tool_obj, "parameters", None)
        required_params: list[str] = []
        optional_params: list[str] = []
        if params and isinstance(params, dict):
            required = set(params.get("required", []) or [])
            properties = params.get("properties", {})
            if isinstance(properties, dict):
                for pname in properties:
                    if pname in required:
                        required_params.append(pname)
                    else:
                        optional_params.append(pname)

        result = {
            "tool_name": tool_name,
            "domain": tool_domain,
            "action": tool_action,
            "summary": summary,
            "required_params": required_params,
            "optional_params": optional_params,
            "example_args": _infer_example_args(tool_obj),
            "exposed": exposed,
        }
        if not exposed:
            result["invoke_via"] = "otask_call"
            result["schema_hint"] = (
                "Tool is hidden in the current profile. Use otask_tool_schema for full JSON Schema, "
                "then otask_call(tool_name, args)."
            )
            _meta: dict[str, Any] = {}
            result["_meta"] = _meta
            _meta["schema_source"] = "full_registry_readonly"

        # ── Cache write ────────────────────────────────────────────────
        if len(_SCHEMA_CACHE) < _SCHEMA_CACHE_MAXSIZE:
            _SCHEMA_CACHE[cache_key] = result

        return result

    # ── otask_call ─────────────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann())
    async def otask_call(
        tool_name: str,
        args: dict[str, Any] | None = None,
        compact: bool = True,
        confirm_destructive: bool = False,
    ) -> dict[str, Any]:
        """Call any oTask tool by name with JSON arguments.

        Permanently blocks ``otask_raw_request`` (even with ``confirm_destructive``).

        Destructive operations (delete/destroy/remove/archive) require
        ``confirm_destructive=True`` with a read-only preview before execution.

        Hidden tools (both destructive and non-destructive) resolve via ``_FULL_TOOL_REGISTRY`` in meta/core.

        ``compact`` (default True): strips verbose metadata from successful responses.
        """

        return await _execute_otask_call(
            mcp_server,
            tool_name=tool_name,
            args=args,
            compact=compact,
            confirm_destructive=confirm_destructive,
            compact_fn=compact_api_response,
        )

    # ── otask_call_batch ───────────────────────────────────────────────

    _BATCH_MAX_CONCURRENCY = 5

    @mcp_server.tool(annotations=_ann())
    async def otask_call_batch(
        calls: list[dict[str, Any]],
        compact: bool = True,
        confirm_destructive: bool = False,
        concurrency: int = 5,
    ) -> dict[str, Any]:
        """Call multiple oTask tools in a single round-trip.

        Accepts a list of ``{tool_name, args}`` dicts. Each call is independent.
        Destructive calls require ``confirm_destructive=True`` (same gate as ``otask_call``).

        Calls run concurrently (bounded to 5 in-flight) while preserving input order
        in the ``results`` array. Use ``concurrency=1`` for sequential execution
        when calls depend on each other (e.g. create→patch→delete chain).

        ``concurrency`` (default 5): max in-flight calls. 1 = sequential,
        values > 5 are capped at 5.
        ``compact`` (default True): same as ``otask_call``.
        """

        if not isinstance(calls, list):
            return _validation_error(
                method="otask_call_batch",
                endpoint="",
                error="calls must be a list of {tool_name, args} dicts",
            )

        effective_concurrency = max(1, min(concurrency, _BATCH_MAX_CONCURRENCY))
        total_calls = len(calls)
        tracer = get_tracer()

        if total_calls >= 3:
            await report_if_available(
                mcp_server, 0, total=float(total_calls), message=f"Starting {total_calls} calls"
            )

        completed = 0
        completed = 0
        errors = 0

        async def _run_one(i: int, call: Any) -> dict[str, Any]:
            nonlocal completed
            if not isinstance(call, dict):
                completed += 1
                return {
                    "tool_name": f"<invalid call #{i}>",
                    "ok": False,
                    "result": {"error": "Each call must be a dict with 'tool_name' and optional 'args'"},
                }

            tool = call.get("tool_name", "")
            cargs = call.get("args")
            try:
                r = await otask_call(
                    tool_name=tool,
                    args=cargs,
                    compact=compact,
                    confirm_destructive=confirm_destructive,
                )
                ok = r.get("ok", True)
                result = {
                    "tool_name": tool,
                    "ok": ok,
                    "result": r,
                }
            except Exception as exc:
                result = {
                    "tool_name": tool,
                    "ok": False,
                    "result": {"error": f"otask_call_batch exception: {exc}"},
                }
            completed += 1
            if total_calls >= 3:
                await report_if_available(
                    mcp_server,
                    float(completed),
                    total=float(total_calls),
                    message=f"Completed {completed}/{total_calls}",
                )
            return result

        with tracer.start_as_current_span(
            "otask_call_batch",
            attributes={"calls.total": total_calls, "calls.concurrency": effective_concurrency},
        ) as batch_span:
            if effective_concurrency == 1:
                results: list[dict[str, Any]] = []
                for i, call in enumerate(calls):
                    results.append(await _run_one(i, call))
            else:
                semaphore = asyncio.Semaphore(effective_concurrency)

                async def _run_one_concurrent(i: int, call: Any) -> dict[str, Any]:
                    async with semaphore:
                        return await _run_one(i, call)

                ordered = await asyncio.gather(
                    *(_run_one_concurrent(i, call) for i, call in enumerate(calls))
                )
                results = list(ordered)

            errors = sum(1 for item in results if not item.get("ok", True))
            batch_span.set_attribute("calls.errors", errors)

        return {
            "ok": errors == 0 and len(results) > 0,
            "count": len(results),
            "errors": errors,
            "concurrency": effective_concurrency,
            "results": results,
        }

    # ── otask_list_prompts ────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_list_prompts(
        name: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List or fetch MCP prompt templates for oTask markup and guardrails.

        Returns prompts registered on this server (also available via MCP
        ``prompts/list`` and ``prompts/get`` when the client supports them).

        Markup prompts (use before writing KB or task descriptions):
        - ``kb-markup`` — CKEditor HTML, todo-list checkboxes, internal links
        - ``task-description-markup`` — same rules for task descriptions
        - ``kb-links`` — compact internal link reference

        Pass ``name`` to get full prompt text. Optional ``ws_slug`` substitutes
        the workspace UUID in link examples (default placeholder ``{ws_slug}``).
        """

        slug = (ws_slug or "").strip() or "{ws_slug}"
        mcp_prompts = await mcp_server.list_prompts()
        catalog = [
            {
                "name": p.name,
                "title": p.title,
                "description": p.description,
                "arguments": [
                    {
                        "name": arg.name,
                        "description": arg.description,
                        "required": arg.required,
                    }
                    for arg in (p.arguments or [])
                ],
            }
            for p in mcp_prompts
        ]

        if name is None or not str(name).strip():
            return {
                "ok": True,
                "count": len(catalog),
                "prompts": catalog,
                "markup_prompts": list(MARKUP_PROMPT_NAMES),
                "hint": (
                    "Call otask_list_prompts(name='kb-markup') before "
                    "otask_article_create/update, or name='task-description-markup' "
                    "before task description writes. Equivalent: otask_help(topic='articles')."
                ),
            }

        prompt_name = str(name).strip()
        known = {p.get("name") for p in catalog}
        if prompt_name not in known:
            return _validation_error(
                method="otask_list_prompts",
                endpoint="",
                error=(
                    f"Unknown prompt '{prompt_name}'. "
                    f"Available: {', '.join(sorted(n for n in known if isinstance(n, str))) or '(none)'}"
                ),
            )

        body = markup_prompt_text(prompt_name, ws_slug=slug)
        if body is None:
            try:
                rendered = await mcp_server.get_prompt(prompt_name, {"ws_slug": slug})
                messages = rendered.messages if hasattr(rendered, "messages") else []
                body = None
                for msg in messages:
                    content = getattr(msg, "content", None) if not isinstance(msg, dict) else msg.get("content")
                    if isinstance(content, str):
                        body = content
                        break
            except Exception as exc:
                return _validation_error(
                    method="otask_list_prompts",
                    endpoint="",
                    error=f"Could not render prompt '{prompt_name}': {exc}",
                )

        entry = next(p for p in catalog if p["name"] == prompt_name)
        return {
            "ok": True,
            "name": prompt_name,
            "title": entry.get("title"),
            "description": entry.get("description"),
            "ws_slug": slug,
            "text": body,
            "mcp_protocol": "Use prompts/get for clients that support MCP prompts natively.",
        }

    # ── Export ────────────────────────────────────────────────────────

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj)
        and name in (
            "otask_help",
            "otask_tool_search",
            "otask_tool_schema",
            "otask_schema_summary",
            "otask_call",
            "otask_call_batch",
            "otask_list_prompts",
        )
    }
    return exported
