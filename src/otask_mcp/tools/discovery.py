"""Meta-profile discovery tools for oTask MCP.

Provides ``otask_help``, ``otask_tool_search``, ``otask_tool_schema``,
``otask_schema_summary``, and ``otask_call`` — a compact set of meta-tools
that let agents discover and invoke oTask functionality without loading the
full 160+ tool catalog.
"""

from __future__ import annotations

import re
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from ..endpoints import search_endpoints
from ..tool_inventory import (
    classify_domain,
    classify_operation,
    domain_tag,
)
from .compact_output import compact_api_response

# ── Schema cache (in-memory, survives across calls within same process) ──────
_SCHEMA_CACHE: dict[str, dict[str, Any]] = {}
_SCHEMA_CACHE_MAXSIZE = 200

# ── Search auto-expand: domain synonyms for 0-result recovery ────────────────
_RU_EN: dict[str, str] = {
    # Tasks
    "задача": "task",
    "задачи": "tasks",
    "задач": "tasks",
    "задачу": "task",
    "задание": "task",
    "задания": "task",
    "тикет": "ticket",
    "тикеты": "tickets",
    "подзадача": "subtask",
    "подзадачи": "subtasks",
    "дерево": "tree",
    "исполнитель": "performer",
    "исполнители": "performers",
    "назначить": "assign",
    "дедлайн": "deadline",
    "срок": "deadline",
    "приоритет": "priority",
    "статус": "status",
    "напомнить": "remind",
    "напоминание": "reminder",
    "напоминания": "reminder",
    "календарь": "calendar",
    "комментарий": "comment",
    "комментарии": "comments",
    "трекер": "tracker",
    "время": "time",
    "таймер": "timer",
    "список": "list",
    "поиск": "search",
    # Projects
    "проект": "project",
    "проекты": "projects",
    "проектов": "projects",
    "архивировать": "archive",
    "пин": "pin",
    "доска": "board",
    "доски": "boards",
    "колонка": "column",
    "колонки": "columns",
    "этап": "stage",
    "этапы": "stage",
    # Finance
    "платёж": "payment",
    "платеж": "payment",
    "платежи": "payments",
    "платежа": "payment",
    "оплата": "payment",
    "счёт": "invoice",
    "счет": "invoice",
    "счета": "invoices",
    "расход": "expense",
    "расходы": "expense",
    "доход": "income",
    "доходы": "income",
    "транзакция": "transaction",
    "транзакции": "transaction",
    "финансы": "finance",
    "финансовый": "finance",
    "бюджет": "budget",
    "категория": "category",
    "категории": "categories",
    # CRM
    "crm": "crm",
    "компания": "company",
    "компании": "companies",
    "клиент": "client",
    "клиенты": "clients",
    "контрагент": "client",
    "контрагенты": "clients",
    "сделка": "deal",
    "сделки": "deals",
    "контакт": "contact",
    "контакты": "contacts",
    "лид": "lead",
    "лиды": "leads",
    "воронка": "funnel",
    "воронки": "funnel",
    # Storage
    "файл": "file",
    "файлы": "files",
    "хранилище": "storage",
    "загрузить": "upload",
    "скачать": "download",
    "папка": "folder",
    "папки": "folders",
    "документ": "document",
    "документы": "documents",
    # Articles
    "статья": "article",
    "статьи": "articles",
    "wiki": "wiki",
    "знания": "knowledge",
    "знаний": "knowledge",
    "база": "knowledge",
    "документация": "documentation",
    # Members
    "участник": "member",
    "участники": "members",
    "участников": "members",
    "команда": "team",
    "пользователь": "user",
    "пользователи": "users",
    "роль": "role",
    "роли": "roles",
    "приглашение": "invite",
    "пригласить": "invite",
    "сотрудник": "member",
    "сотрудники": "members",
    # Workspace
    "воркспейс": "workspace",
    "рабочее": "workspace",
    "пространство": "workspace",
    "обзор": "overview",
    "очистка": "cleanup",
    # Discovery
    "помощь": "help",
    "справка": "help",
    "схема": "schema",
    "инструмент": "tool",
    "инструменты": "tools",
    # Common actions
    "создать": "create",
    "обновить": "update",
    "удалить": "delete",
    "получить": "get",
    "добавить": "add",
    "переместить": "move",
    "отчёт": "report",
    "отчет": "report",
    "отчёты": "reports",
    "отчеты": "reports",
    "тег": "tag",
    "теги": "tags",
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
    if tool_name.startswith(("otask_crm_deal", "otask_crm_deals")):
        return "finance"
    if tool_name.startswith(
        (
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


def _resolve_help_topic(topic: str) -> str | None:
    """Return the HELP_TOPICS key for *topic*, or None when unknown."""

    normalized = _canonical_help_topic(topic)
    if not normalized:
        return None

    canonical_keys = {_canonical_help_topic(key): key for key in HELP_TOPICS}

    if normalized in canonical_keys:
        return canonical_keys[normalized]

    for canonical_key, original_key in canonical_keys.items():
        if normalized in canonical_key or canonical_key in normalized:
            return original_key

    return None


# ── Help topics ──────────────────────────────────────────────────────────────

HELP_TOPICS: dict[str, dict[str, Any]] = {
    "getting_started": {
        "summary": "Connect to oTask and run your first workspace-scoped calls.",
        "tools": [
            "otask_teams_list",
            "otask_workspace_overview",
            "otask_tool_search",
            "otask_tool_schema",
            "otask_call",
            "otask_help",
        ],
        "example": (
            "1. otask_teams_list() → copy the workspace UUID (ws_slug)\n"
            "2. otask_workspace_overview(ws_slug='<your-ws-slug>')\n"
            "3. otask_tool_search(query='task', category='tasks')\n"
            "4. otask_call(tool_name='otask_tasks_compact_list', args={'ws_slug': '<your-ws-slug>'})"
        ),
        "tips": [
            "ws_slug is the workspace UUID from otask_teams_list — not the human-readable name.",
            "Pass ws_slug to every workspace-scoped tool unless OTASK_DEFAULT_WS_SLUG is set.",
            "Discovery flow: otask_workspace_overview → otask_tool_search(category=...) → otask_call.",
            "For ws_slug details see otask_help(topic='ws_slug').",
            "Use compact list tools when you only need basic task info — saves ~89% tokens (otask_tasks_compact_list vs otask_tasks_list).",
        ],
        "next_tool": "otask_teams_list",
    },
    "ws_slug": {
        "summary": "What ws_slug is and how to find the correct workspace UUID.",
        "tools": ["otask_teams_list", "otask_workspace_overview", "otask_auth_status"],
        "example": "otask_teams_list()",
        "tips": [
            "ws_slug is a UUID string like '866076a5-0711-4045-8b42-00d5b1e6f70c'.",
            "Do not use the workspace display name as ws_slug — the API returns 404.",
            "Set OTASK_DEFAULT_WS_SLUG env var to skip passing ws_slug on every call.",
            "otask_teams_list shows all workspaces you can access with their slugs.",
        ],
        "next_tool": "otask_teams_list",
    },
    "assign-performer": {
        "summary": "Assign a performer to a task using their user_id.",
        "tools": [
            "otask_task_patch",
            "otask_task_create",
            "otask_members_list",
            "otask_member_resolve",
        ],
        "example": "otask_task_patch(ws_slug='<your-ws-slug>', task_slug='my-task', performers=[123], merge=True)",
        "tips": [
            "Use field 'performers' (array, not 'performer_id'). Accepts user_id integers from otask_member_resolve.",
            "Alias 'performer_ids' is also accepted and maps to 'performers'.",
            "Use otask_member_resolve to find user_id by name/email.",
            "performers is an array of user_id integers.",
            "With merge=True (default), other fields are preserved.",
        ],
        "next_tool": "otask_member_resolve",
    },
    "create-subtask": {
        "summary": "Create a subtask and link it to a parent task.",
        "tools": [
            "otask_task_create",
            "otask_task_create_subtask",
            "otask_task_set_parent",
        ],
        "example": (
            "One-shot: otask_task_create_subtask(ws_slug='<your-ws-slug>', parent_slug='parent-task', name='Sub-item')\n"
            "Or two-step:\n"
            "1. otask_task_create(ws_slug='<your-ws-slug>', name='Sub-item', project_id='...')\n"
            "2. otask_task_set_parent(ws_slug='<your-ws-slug>', task_slug='sub-item', parent_slug='parent-task')"
        ),
        "tips": [
            "Prefer otask_task_create_subtask for a single-call subtask under an existing parent.",
            "Otherwise create the child task first, then link with set_parent.",
            "set_parent accepts parent_slug or parent_id (resolves slug to id automatically).",
            "Use otask_task_tree to view the full subtask hierarchy.",
            "To comment on tasks use otask_comment_add (not otask_task_comment_create).",
        ],
        "next_tool": "otask_task_create",
    },
    "update-task": {
        "summary": "Safely update task fields without resetting others.",
        "tools": ["otask_task_patch", "otask_task_update"],
        "example": "otask_task_patch(ws_slug='<your-ws-slug>', task_slug='my-task', priority_id=3, merge=True)",
        "tips": [
            "Prefer otask_task_patch with merge=True for partial updates.",
            "otask_task_update requires a full JSON body and may reset unset fields.",
            "To mark a task done, set board_column_id to the final column on its board.",
            "priority_id: 1=low, 2=medium, 3=high, 4=critical.",
        ],
        "next_tool": "otask_task_patch",
    },
    "create-project": {
        "summary": "Create a new project with optional board.",
        "tools": [
            "otask_project_create",
            "otask_board_create",
            "otask_project_boards_list",
        ],
        "example": "otask_project_create(ws_slug='<your-ws-slug>', name='My Project', description='...')",
        "tips": [
            "project_id can be UUID or integer.",
            "Use otask_project_boards_compact_list to discover board_id and column_id.",
        ],
        "next_tool": "otask_project_create",
    },
    "manage-priorities": {
        "summary": "Set and understand task/project priorities.",
        "tools": [
            "otask_task_patch",
            "otask_task_create",
            "otask_workspace_overview",
        ],
        "example": "otask_task_patch(ws_slug='<your-ws-slug>', task_slug='urgent-task', priority_id=4)",
        "tips": [
            "Task priorities: 1=low, 2=medium, 3=high, 4=critical.",
            "Project priorities: 100=low, 200=medium, 300=high.",
            "See reference_data in otask_workspace_overview for full list.",
        ],
        "next_tool": "otask_workspace_overview",
    },
    "payments": {
        "summary": "List, create, and analyze payments.",
        "tools": [
            "otask_payments_list",
            "otask_payment_create",
            "otask_payment_categories_list",
            "otask_payment_analytics",
        ],
        "example": (
            "otask_payment_create(ws_slug='<your-ws-slug>', name='Office rent', amount=50000, "
            "type='expense', date='2026-05-20')"
        ),
        "tips": [
            "Payment types: expense=200, income=100 (aliases or numeric type_id).",
            "Required: name, date (YYYY-MM-DD), type.",
            "Use date_from/date_to to scope list results.",
            "otask_payment_categories_list returns category IDs for filtering.",
        ],
        "next_tool": "otask_payments_list",
    },
    "articles": {
        "summary": "Create and manage knowledge base articles.",
        "tools": [
            "otask_article_create",
            "otask_article_update",
            "otask_article_get",
            "otask_articles_list",
        ],
        "example": "otask_article_create(ws_slug='<your-ws-slug>', name='Guide', content='# Hello\\nWorld...')",
        "tips": [
            "The 'name' parameter maps to API field 'title'.",
            "Content supports markdown.",
        ],
        "next_tool": "otask_articles_list",
    },
    "crm-deal": {
        "summary": "Manage CRM deals through funnel stages.",
        "tools": [
            "otask_crm_deal_create",
            "otask_crm_deals_list",
            "otask_crm_funnel_statuses_list",
            "otask_crm_funnels_list",
        ],
        "example": "otask_crm_deal_create(ws_slug='<your-ws-slug>', name='New Deal')",
        "tips": [
            "funnel_id and status_id are optional — otask_crm_deal_create auto-selects the first funnel and first status when omitted.",
            "When specifying funnel_id manually, status_id is auto-resolved to that funnel's first stage if omitted.",
            "otask_crm_deals_list requires funnel_id — use otask_crm_funnels_list first to get funnel_id.",
            "Use otask_crm_funnel_statuses_list to discover valid status_id values.",
        ],
        "next_tool": "otask_crm_funnels_list",
    },
    "boards": {
        "summary": "Work with kanban boards and columns.",
        "tools": [
            "otask_board_snapshot",
            "otask_project_board_columns_list",
            "otask_project_boards_compact_list",
            "otask_task_move",
            "otask_task_columns",
        ],
        "example": "otask_project_board_columns_list(ws_slug='<your-ws-slug>', project_slug='my-project')",
        "tips": [
            "Use otask_project_board_columns_list to list column ids for status resolution.",
            "Use otask_project_boards_compact_list to find board_id and column IDs.",
            "otask_task_move to change task column (stage).",
            "otask_board_snapshot gives full board state in one call.",
        ],
        "next_tool": "otask_project_board_columns_list",
    },
    "performance": {
        "summary": "Reduce token usage with compact tools and schema summaries.",
        "tools": [
            "otask_tasks_compact_list",
            "otask_tasks_list",
            "otask_schema_summary",
            "otask_tool_schema",
            "otask_crm_deals_compact_list",
        ],
        "example": "otask_tasks_compact_list(ws_slug='<your-ws-slug>', project=<project_id>, max_pages=3)",
        "tips": [
            "Use compact list tools when you only need basic task info — saves ~89% tokens.",
            "Prefer otask_tasks_compact_list over otask_tasks_list for routine triage.",
            "Use otask_schema_summary before otask_tool_schema when exploring write tools (~81% smaller).",
            "otask_call(compact=True) strips envelope noise but does not shrink raw list payloads.",
        ],
        "next_tool": "otask_tasks_compact_list",
    },
    "members": {
        "summary": "Find and manage workspace members.",
        "tools": [
            "otask_member_resolve",
            "otask_members_list",
            "otask_member_invite",
        ],
        "example": "otask_member_resolve(ws_slug='<your-ws-slug>', query='John')",
        "tips": [
            "otask_member_resolve returns user_id needed for task performers.",
            "Accepts name, email, slug, or numeric id.",
        ],
        "next_tool": "otask_member_resolve",
    },
    "tasks-overview": {
        "summary": "Get a quick overview of tasks across workspace.",
        "tools": [
            "otask_workspace_overview",
            "otask_tasks_digest",
            "otask_tasks_for_member",
        ],
        "example": "otask_tasks_digest(ws_slug='<your-ws-slug>', performer='John')",
        "tips": [
            "otask_workspace_overview for high-level summary with reference_data.",
            "otask_tasks_digest for overdue/unassigned/review/stale slices.",
            "otask_tasks_for_member for all tasks of a specific person.",
        ],
        "next_tool": "otask_workspace_overview",
    },
    "workspace-setup": {
        "summary": "Configure workspace connection and defaults.",
        "tools": ["otask_teams_list", "otask_workspace_overview", "otask_auth_status"],
        "example": "otask_teams_list()",
        "tips": [
            "Set OTASK_DEFAULT_WS_SLUG env var to avoid passing ws_slug every call.",
            "Use UUID slug (not human name) for workspace.",
            "otask_teams_list shows available workspaces with their slugs.",
        ],
        "next_tool": "otask_teams_list",
    },
}

# ── Destructive guard patterns for otask_call ───────────────────────────

_DANGEROUS_SUFFIXES: tuple[str, ...] = (
    "_delete",
    "_destroy",
    "_remove",
    "_archive",
)

_DESTRUCTIVE_ACTION_TOKENS: tuple[str, ...] = (
    "delete",
    "destroy",
    "remove",
    "archive",
)


def _action_is_destructive(action: Any) -> bool:
    """Return True when a consolidated-tool action is destructive."""

    if not isinstance(action, str):
        return False
    normalized = action.strip().casefold()
    return any(token in normalized for token in _DESTRUCTIVE_ACTION_TOKENS)


def _tool_name_is_destructive(tool_name: str) -> bool:
    """Return True when a tool name denotes a destructive operation."""

    lower = tool_name.casefold()
    return any(lower.endswith(suffix) for suffix in _DANGEROUS_SUFFIXES)


# ── Relevance scoring helpers ────────────────────────────────────────────────

def _tokenize_query(value: str) -> list[str]:
    """Tokenize free-text queries into lowercase search tokens."""
    return [tok for tok in re.findall(r"\w+", (value or "").casefold()) if tok]


def _translate_ru_query(query: str) -> tuple[str, bool]:
    """Replace known Russian tokens with English equivalents for tool-name search."""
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


def _matches_query_tokens(query: str, tool_name: str, description: str) -> bool:
    """Match query tokens against tool name/description.

    Requires every token to be present either in name or description.
    Supports both underscored tokens (e.g. ``task_get``) and split-name tokens.
    """
    tokens = _tokenize_query(query)
    if not tokens:
        return True
    hay_name_raw = tool_name.casefold()
    hay_name_split = hay_name_raw.replace("_", " ")
    hay_desc = description.casefold()
    return all(
        tok in hay_name_raw or tok in hay_name_split or tok in hay_desc
        for tok in tokens
    )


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
        return {"score": 0.8, "kind": "name_contains"}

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
    mcp_server: FastMCP, *, helpers: dict[str, Any]
) -> dict[str, Any]:
    """Register meta-profile discovery tools.

    These tools let agents discover and call oTask functionality
    through a compact 5-tool interface.
    """

    def _ann(
        ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True
    ) -> _TA:
        return _TA(
            readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow
        )

    _make_error: Any = helpers["_make_error"]
    _validation_error: Any = helpers["_validation_error"]

    # ── otask_help ──────────────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_help(topic: str = "all") -> dict[str, Any]:
        """Get usage guidance for common oTask workflows.

        Returns a summary, relevant tool names, example call, tips, and
        a recommended next tool to call.

        **Topics**: getting_started, ws_slug, assign-performer, create-subtask, update-task, create-project,
        manage-priorities, payments, articles, crm-deal, boards, members,
        tasks-overview, workspace-setup, all (default)

        When called without a topic, returns the full guide for all topics.
        """

        normalized = _canonical_help_topic(topic)

        _tools = mcp_server._tool_manager._tools
        is_restricted = len(_tools) < 10
        profile_warning = (
            "Current profile may hide some tools. "
            "Use otask_tool_search to discover exposed tools."
            if is_restricted
            else None
        )

        if normalized == "all":
            # Build tools_status: for each topic, check callability of each tool
            guide: dict[str, dict[str, Any]] = {}
            for name, entry in HELP_TOPICS.items():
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
                "topic": "all",
                "guide": guide,
                "available_topics": list(HELP_TOPICS.keys()),
                "profile_warning": profile_warning,
            }

        resolved_key = _resolve_help_topic(topic)
        if resolved_key is not None:
            entry = HELP_TOPICS[resolved_key]
            nt = entry.get("next_tool")
            return {
                "topic": resolved_key,
                "guide": entry,
                "available_topics": list(HELP_TOPICS.keys()),
                "next_tool_callable": nt in _tools if nt else None,
                "profile_warning": profile_warning,
            }

        # Fall back to endpoint search for unknown topics
        endpoint_results = search_endpoints(query=normalized, limit=5)

        return {
            "topic": topic,
            "guide": None,
            "available_topics": list(HELP_TOPICS.keys()),
            "endpoint_hints": endpoint_results if endpoint_results else None,
            "next_tool_callable": None,
            "profile_warning": profile_warning,
        }

    # ── otask_tool_search ───────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_tool_search(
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
                from ..server import _FULL_TOOL_REGISTRY  # noqa: F811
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

                relevance = _compute_relevance(query, tool_name, description)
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
                    "relevance_score": relevance["score"],
                    "relevance_kind": relevance["kind"],
                    "required_params": required_params,
                    "related_tools": related,
                    "example_args": example_args,
                    "exposed": tool_name in _tools,
                })

            results.sort(key=lambda r: r["relevance_score"], reverse=True)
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
        if ru_expanded:
            results, filters, _ = _run_search(
                translated_query, domain, cat_norm, action, read_only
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
                results.sort(key=lambda r: r["relevance_score"], reverse=True)

        return {
            "query": query,
            "filters": filters,
            "count": len(results),
            "tools": results,
            "auto_expanded": auto_expanded,
        }

    # ── otask_tool_schema ───────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_tool_schema(tool_name: str) -> dict[str, Any]:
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

        result = {
            "tool_name": tool_name,
            "description": (tool_obj.description or "").strip(),
            "domain": tool_domain,
            "action": tool_action,
            "parameters": tool_obj.parameters,
            "exposed": exposed,
        }

        # ── Cache write ────────────────────────────────────────────────
        if len(_SCHEMA_CACHE) < _SCHEMA_CACHE_MAXSIZE:
            _SCHEMA_CACHE[cache_key] = result

        return result

    # ── otask_schema_summary ────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_schema_summary(tool_name: str) -> dict[str, Any]:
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

        # ── Cache write ────────────────────────────────────────────────
        if len(_SCHEMA_CACHE) < _SCHEMA_CACHE_MAXSIZE:
            _SCHEMA_CACHE[cache_key] = result

        return result

    # ── otask_call ─────────────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann())
    def otask_call(
        tool_name: str,
        args: dict[str, Any] | None = None,
        compact: bool = True,
    ) -> dict[str, Any]:
        """Call any oTask tool by name with JSON arguments.

        Permanently blocks ``otask_raw_request`` and all destructive operations:

        - Tool names ending with ``_delete``, ``_destroy``, ``_remove``, or
          ``_archive`` (for example ``otask_task_delete``).
        - Tools marked ``destructiveHint=True``.
        - Consolidated tools when ``args.action`` contains ``delete``,
          ``destroy``, ``remove``, or ``archive`` (for example
          ``otask_article`` with ``action="delete"``, ``otask_storage`` with
          ``action="delete"``, ``otask_crm_funnel`` with ``action="status_delete"``).

        Invoke dedicated destructive tools directly outside ``otask_call`` when
        deletion is intentional.

        Non-destructive hidden tools are invoked transparently via the full
        registry in restricted profiles (meta, core) — agents can use the full
        API without loading 170+ tool schemas into context.

        ``compact`` (default True): strips verbose oTask metadata (columns,
        filters, deal_ids, automations) and compacts nested objects to
        ``{id, name}`` for cleaner, shorter responses.

        Use ``otask_schema_summary(tool_name)`` first for a quick overview,
        or ``otask_tool_schema(tool_name)`` for the full parameter schema.
        """

        _tools = mcp_server._tool_manager._tools
        kwargs = args if isinstance(args, dict) else {}

        # ── Permanent block: raw_request ───────────────────────────────
        if tool_name == "otask_raw_request":
            return _validation_error(
                method="otask_call",
                endpoint="",
                error="otask_call cannot invoke otask_raw_request — it is permanently blocked.",
            )

        # ── Block destructive tool names (suffix match) ─────────────────
        if _tool_name_is_destructive(tool_name):
            return _validation_error(
                method="otask_call",
                endpoint="",
                error=(
                    f"otask_call cannot invoke '{tool_name}' — "
                    "destructive tool names are blocked. "
                    "Use the dedicated tool directly outside otask_call."
                ),
            )

        # ── Block consolidated destructive actions ──────────────────────
        action = kwargs.get("action")
        if _action_is_destructive(action):
            return _validation_error(
                method="otask_call",
                endpoint="",
                error=(
                    f"otask_call cannot invoke '{tool_name}' with action='{action}' — "
                    "destructive actions are blocked. "
                    "Use the dedicated tool directly outside otask_call."
                ),
            )

        # ── Resolve tool object (exposed or hidden) ────────────────────
        tool_obj = _tools.get(tool_name)

        if tool_obj is None:
            # Tool hidden by profile — try full registry
            try:
                from ..server import _FULL_TOOL_REGISTRY
            except ImportError:
                _FULL_TOOL_REGISTRY = {}
            tool_obj = _FULL_TOOL_REGISTRY.get(tool_name)

        if tool_obj is None:
            return _validation_error(
                method="otask_call",
                endpoint="",
                error=(
                    f"Tool '{tool_name}' not found. "
                    f"Use otask_tool_search to discover available tools."
                ),
            )

        # ── DestructiveHint check (exposed + hidden) ───────────────────
        annotations = getattr(tool_obj, "annotations", None)
        if annotations is not None:
            destructive = getattr(annotations, "destructiveHint", False)
            if destructive:
                return _validation_error(
                    method="otask_call",
                    endpoint="",
                    error=(
                        f"otask_call cannot invoke '{tool_name}' — "
                        f"it is marked as destructive (blocked). Use the dedicated tool directly."
                    ),
                )

        # ── Invoke the tool function ──────────────────────────────────
        try:
            fn = tool_obj.fn
            result = fn(**kwargs)

            # If the result is a dict, add call metadata
            if isinstance(result, dict):
                result["_called_via"] = "otask_call"
                result["_called_tool"] = tool_name

                # ── Compact the response ────────────────────────────────
                if compact:
                    data = result.get("data")
                    if data is not None:
                        result["data"] = compact_api_response(data)

            return result
        except Exception as exc:
            return _make_error(
                f"otask_call failed for '{tool_name}': {exc}",
                detail={"tool_name": tool_name, "args": args, "error_type": type(exc).__name__},
            )

    # ── otask_call_batch ───────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann())
    def otask_call_batch(
        calls: list[dict[str, Any]],
        compact: bool = True,
    ) -> dict[str, Any]:
        """Call multiple oTask tools in a single round-trip.

        Accepts a list of ``{tool_name, args}`` dicts. Each call is
        independent — a failure in one does not stop others. Returns
        ``{results: [{tool_name, ok, result}], count, errors}``.

        Saves N-1 MCP round-trips vs calling ``otask_call`` N times.
        Ideal for dashboard-style data gathering (list tasks + members +
        projects) and multi-step operations where every result is needed.

        ``compact`` (default True): same as ``otask_call`` — strips
        verbose metadata from each result.
        """

        if not isinstance(calls, list):
            return _validation_error(
                method="otask_call_batch",
                endpoint="",
                error="calls must be a list of {tool_name, args} dicts",
            )

        results: list[dict[str, Any]] = []
        errors: int = 0

        for i, call in enumerate(calls):
            if not isinstance(call, dict):
                results.append({
                    "tool_name": f"<invalid call #{i}>",
                    "ok": False,
                    "result": {"error": "Each call must be a dict with 'tool_name' and optional 'args'"},
                })
                errors += 1
                continue

            tool = call.get("tool_name", "")
            cargs = call.get("args")

            # Reuse the otask_call function defined above
            try:
                r = otask_call(tool_name=tool, args=cargs, compact=compact)
                ok = r.get("ok", True)
                if not ok:
                    errors += 1
                results.append({
                    "tool_name": tool,
                    "ok": ok,
                    "result": r,
                })
            except Exception as exc:
                errors += 1
                results.append({
                    "tool_name": tool,
                    "ok": False,
                    "result": {"error": f"otask_call_batch exception: {exc}"},
                })

        return {
            "count": len(results),
            "errors": errors,
            "results": results,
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
        )
    }
    return exported
