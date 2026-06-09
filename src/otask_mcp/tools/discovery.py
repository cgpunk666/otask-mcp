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
from mcp.types import ToolAnnotations as _TA

from ..context import ToolContext
from ..endpoints import search_endpoints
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
from ._destructive_preview import (
    execute_otask_call as _execute_otask_call,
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
    "исполнителя": "performer",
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
    "посмотреть": "view",
    "переместить": "move",
    "выполнить": "complete",
    "выполнено": "complete",
    "выполнен": "complete",
    "завершить": "complete",
    "завершено": "complete",
    "готово": "done",
    "закрыть": "complete",
    "отметить": "complete",
    "отчёт": "report",
    "отчет": "report",
    "отчёты": "reports",
    "отчеты": "reports",
    "тег": "tag",
    "теги": "tags",
}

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

# Query tokens → tool-name substrings (assign-performer / member discovery).
_QUERY_NAME_HINTS: dict[str, tuple[str, ...]] = {
    "performer": ("member", "members", "performer"),
    "performers": ("member", "members", "performer"),
    "member": ("member", "members"),
    "members": ("member", "members"),
    "client": ("client", "crm", "company"),
    "clients": ("client", "crm", "company"),
    "company": ("company", "crm", "client"),
    "companies": ("company", "crm", "client"),
    "view": ("view", "display", "show"),
    "add": ("add", "create", "comment"),
}

# Preferred tools to surface first for intent tokens (REG-C01 / assign-performer flow).
_QUERY_PRIORITY_TOOLS: dict[str, tuple[str, ...]] = {
    "performer": (
        "otask_member_resolve",
        "otask_members_list",
        "otask_task_patch",
    ),
    "performers": (
        "otask_member_resolve",
        "otask_members_list",
        "otask_task_patch",
    ),
    "complete": (
        "otask_task_complete",
        "otask_task_patch",
        "otask_task_checklist_change_status",
    ),
    "done": (
        "otask_task_complete",
        "otask_task_patch",
    ),
    "completed": (
        "otask_task_complete",
        "otask_task_patch",
    ),
    "create": (
        "otask_task_create",
        "otask_project_create",
        "otask_crm_deal_create",
    ),
    "delete": (
        "otask_task_delete",
        "otask_payments_delete",
        "otask_crm_deal_delete",
    ),
    "view": (
        "otask_tasks_list",
        "otask_projects_list",
        "otask_crm_deals_list",
    ),
    "payment": (
        "otask_payment_create",
        "otask_payments_list",
        "otask_payments_delete",
    ),
    "member": (
        "otask_member_resolve",
        "otask_members_list",
        "otask_task_patch",
    ),
}

# Promoted only for bare single-token queries (e.g. RU «задача» → "task"),
# so multi-word intents like "delete task" keep their specific ordering.
_SINGLE_TOKEN_PRIORITY_TOOLS: dict[str, tuple[str, ...]] = {
    "task": (
        "otask_task_create",
        "otask_tasks_list",
        "otask_task_get",
    ),
    "tasks": (
        "otask_tasks_list",
        "otask_task_create",
        "otask_task_get",
    ),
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
            "Mark tasks done with otask_task_complete — see otask_help(topic='complete-task').",
        ],
        "next_tool": "otask_teams_list",
        "related_topics": ["ws_slug", "workspace-setup", "tasks-overview"],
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
        "related_topics": ["getting_started", "workspace-setup"],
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
        "related_topics": ["members", "create-task", "update-task"],
    },
    "create-subtask": {
        "summary": "Create a subtask under an existing parent task.",
        "tools": [
            "otask_task_create_subtask",
            "otask_task_set_parent",
            "otask_task_create",
            "otask_task_tree",
        ],
        "example": (
            "otask_task_create_subtask(ws_slug='<your-ws-slug>', parent_slug='parent-task', name='Sub-item')\n"
            "Aliases: parent_task_slug and parent_id map to parent_slug."
        ),
        "tips": [
            "Use otask_task_create_subtask (one call) — required: ws_slug, parent_slug, name.",
            "parent_slug aliases: parent_task_slug, parent_id (numeric id also accepted).",
            "Two-step fallback: otask_task_create(..., project_id=...) then otask_task_set_parent.",
            "Use otask_task_tree to view the full subtask hierarchy.",
            "To comment on tasks use otask_comment_add (not otask_task_comment_create).",
        ],
        "next_tool": "otask_task_create_subtask",
        "related_topics": ["create-task", "tasks-overview"],
    },
    "create-task": {
        "summary": "Create a task in a workspace (project_id required on empty workspaces).",
        "tools": [
            "otask_task_create",
            "otask_project_create",
            "otask_projects_list",
            "otask_task_patch",
        ],
        "example": (
            "otask_task_create(ws_slug='<your-ws-slug>', name='My task', project_id='<project_id>', "
            "description='<p>See <a href=\"/ws/<ws-slug>/document/<article-slug>\">KB doc</a></p>')"
        ),
        "tips": [
            "project_id is required when the workspace has no default project (API 422 «Выберите проект»).",
            "On a new/empty workspace: otask_project_create first, then pass project_id from the response.",
            "Alias project → project_id is accepted on otask_task_create.",
            "Use otask_projects_list to find an existing project_id.",
            "Assign performers after create via otask_task_patch(performers=[user_id], merge=True).",
            "description is CKEditor HTML (same as KB) — call otask_help(topic='task-description') or "
            "otask_list_prompts(name='task-description-markup') before links.",
            "KB link: <a href=\"/ws/{ws_slug}/document/{article_slug}\">Title</a>; "
            "task link: <a href=\"/ws/{ws_slug}/tasks/{task_slug}\">#N Title</a>.",
            "Never paste api.otask.ru, otask.ru/.../articles/, or bare URLs — they break or are not clickable.",
        ],
        "next_tool": "otask_project_create",
        "related_topics": ['create-project', 'create-subtask', 'task-description', 'assign-performer'],
    },
    "update-task": {
        "summary": "Safely update task fields without resetting others.",
        "tools": ["otask_task_patch", "otask_task_update", "otask_task_complete"],
        "example": (
            "otask_task_patch(ws_slug='<your-ws-slug>', task_slug='my-task', "
            "description='<p><a href=\"/ws/<ws-slug>/document/<article-slug>\">KB</a></p>', merge=True)"
        ),
        "tips": [
            "Prefer otask_task_patch with merge=True for partial updates.",
            "otask_task_update requires a full JSON body and may reset unset fields.",
            "To mark done use otask_task_complete or status='done' — not ✅ in description.",
            "priority_id: 1=low, 2=medium, 3=high, 4=critical.",
            "Before patching description with KB/task links: otask_help(topic='task-description') or "
            "otask_list_prompts(name='task-description-markup').",
            "Links must be HTML <a href=\"/ws/{ws_slug}/document/{slug}\"> — not Markdown or plain URL text.",
        ],
        "next_tool": "otask_task_patch",
        "related_topics": ['create-task', 'task-description', 'manage-priorities', 'complete-task'],
    },
    "task-description": {
        "summary": "Task description format — CKEditor HTML and internal links (same rules as KB articles).",
        "tools": [
            "otask_task_create",
            "otask_task_patch",
            "otask_task_get",
            "otask_article_get",
            "otask_articles_list",
            "otask_list_prompts",
        ],
        "example": (
            "otask_task_patch(ws_slug='<ws-slug>', task_slug='<task-slug>', merge=True, "
            "description='<p>📎 <a href=\"/ws/<ws-slug>/document/<article-slug>\">"
            "Сценарий и смета</a></p>')"
        ),
        "tips": [
            "Task description uses the same CKEditor 5 HTML editor as KB articles — not Markdown.",
            "KB article link: <a href=\"/ws/{ws_slug}/document/{article_slug}\">Title</a>.",
            "Task link: <a href=\"/ws/{ws_slug}/tasks/{task_slug}\">#123 Title</a>.",
            "Never use api.otask.ru, otask.ru/{ws}/articles/{slug}, or /articles/ paths.",
            "Plain URL text (without <a href>) is not clickable in the UI — always wrap in <a>.",
            "Do not use raw URL as link text — use a human-readable title.",
            "For KB article content rules see otask_help(topic='articles').",
            "Before writing: otask_list_prompts(name='task-description-markup') or MCP prompt "
            "task-description-markup (same rules as otask_help).",
            "Write tools attach _meta warnings (description_*_warning) when format looks wrong.",
        ],
        "next_tool": "otask_task_patch",
        "related_topics": ['kb-links', 'articles', 'create-task', 'update-task'],
    },
    "kb-links": {
        "summary": "Internal link format for KB articles and task descriptions (alias for task-description + articles).",
        "tools": [
            "otask_article_create",
            "otask_task_patch",
            "otask_help",
            "otask_list_prompts",
        ],
        "example": (
            "<a href=\"/ws/{ws_slug}/document/{article_slug}\">KB title</a> or "
            "<a href=\"/ws/{ws_slug}/tasks/{task_slug}\">#42 Task name</a>"
        ),
        "tips": [
            "Panel SPA routes only: /ws/{ws_slug}/document/{slug} (KB) or /tasks/{slug} (task).",
            "Before otask_article_create/update: otask_help(topic='articles') or "
            "otask_list_prompts(name='kb-markup').",
            "Before task description with links: otask_help(topic='task-description') or "
            "otask_list_prompts(name='task-description-markup').",
            "Compact link reference: otask_list_prompts(name='kb-links') or MCP prompt kb-links.",
            "Forbidden: api.otask.ru, otask.ru/.../articles/, Markdown [text](url), bare URLs in text.",
        ],
        "next_tool": "otask_help",
        "related_topics": ['task-description', 'articles'],
    },
    "complete-task": {
        "summary": "Mark tasks complete via kanban status (board column), not description text.",
        "tools": [
            "otask_task_complete",
            "otask_task_patch",
            "otask_task_move",
            "otask_project_board_columns_list",
            "otask_task_checklist_change_status",
            "otask_task_archive",
        ],
        "example": (
            "otask_task_complete(ws_slug='<your-ws-slug>', task_slug='my-task')\n"
            "# or: otask_task_patch(..., status='done')"
        ),
        "tips": [
            "Use otask_task_complete when the user says «отметить выполненным» / mark done.",
            "Do NOT put ✅/«Выполнено» only in description or KB article — that is not task status.",
            "Verify _meta.resolved_board_column_id in the response; if missing, list board columns and set board_column_id.",
            "Single-column boards cannot show «done» visually — add a completed column or use archive.",
            "Checklist rows: otask_task_checklist_change_status (per item), not markdown checkmarks.",
            "Subtasks: call otask_task_complete for each subtask, then the parent.",
        ],
        "next_tool": "otask_task_complete",
        "related_topics": ['update-task', 'boards'],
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
        "related_topics": ['create-task', 'boards'],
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
        "related_topics": ['create-task', 'update-task'],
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
        "related_topics": ['workspace-setup'],
    },
    "articles": {
        "summary": "Create and manage knowledge base articles.",
        "tools": [
            "otask_article_create",
            "otask_article_update",
            "otask_article_get",
            "otask_articles_list",
            "otask_list_prompts",
        ],
        "example": (
            "otask_article_create(ws_slug='<your-ws-slug>', name='Guide', "
            "content='<h2>Guide</h2><p>See <a href=\"/ws/<ws-slug>/tasks/<task-slug>\">"
            "task</a> and <a href=\"/ws/<ws-slug>/document/<article-slug>\">article</a>.</p>')"
        ),
        "tips": [
            "The 'name' parameter maps to API field 'title'.",
            "Call otask_help(topic='articles') or otask_list_prompts(name='kb-markup') before "
            "otask_article_create or otask_article_update.",
            "Content must be CKEditor 5 HTML — Markdown displays broken in the UI.",
            "Headings: <h2>/<h3>; bold: <strong>; links: <a href=\"url\">text</a>.",
            "Internal links: task → /ws/{ws_slug}/tasks/{task_slug}; "
            "KB article → /ws/{ws_slug}/document/{article_slug} (never api.otask.ru or /articles/).",
            "Checkboxes: use <ul class=\"todo-list\"> with <input type=\"checkbox\" disabled>, "
            "not unicode ☐/☑ in table cells.",
            "Lists: <ul><li>...</li></ul>; tables: <table><tbody><tr><td>...</td></tr></tbody></table>.",
            "MD→HTML: # title → <h2>; **bold** → <strong>; [text](url) → <a href=\"url\">text</a>.",
        ],
        "next_tool": "otask_articles_list",
        "related_topics": ['kb-links', 'task-description'],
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
        "related_topics": ['crm-delete'],
    },
    "crm-delete": {
        "summary": "Delete CRM companies and contacts safely.",
        "tools": [
            "otask_crm_company_delete",
            "otask_crm_contact_delete",
            "otask_crm_companies_list",
            "otask_crm_contacts_list",
        ],
        "example": "otask_crm_company_delete(ws_slug='<your-ws-slug>', company_ids=[12345])",
        "tips": [
            "Use numeric ``company_ids`` / ``contact_ids`` from list tools — many CRM rows have ``slug: null``.",
            "``company_slugs`` / ``contact_slugs`` accept UUID strings; numeric strings are treated as ids.",
            "By default tools verify deletion; ``ok: false`` with ``error_code=delete_not_verified`` means the oTask API returned success but the record still appears (upstream bug) — delete in the oTask UI.",
            "Set ``verify_deletion=False`` only when you intentionally skip the post-delete list check.",
        ],
        "next_tool": "otask_crm_companies_list",
        "related_topics": ['crm-deal'],
    },
    "boards": {
        "summary": "Work with kanban boards and columns (plan-gate asymmetry documented).",
        "tools": [
            "otask_board_snapshot",
            "otask_project_board_columns_list",
            "otask_project_boards_compact_list",
            "otask_project_create",
            "otask_task_create",
            "otask_task_move",
            "otask_task_columns",
        ],
        "example": "otask_project_create(ws_slug='<your-ws-slug>', name='My Project')  # check _meta.board",
        "tips": [
            "On some workspaces, otask_project_boards_list / board_columns_list return 404 (plan-gated) "
            "while otask_project_create and otask_task_create still auto-create a board.",
            "When list endpoints are gated, read board_id/board_slug from _meta.board on create responses "
            "instead of boards_list.",
            "Use otask_project_board_columns_list to list column ids when the endpoint is available.",
            "Use otask_project_boards_compact_list to find board_id and column IDs when plan allows.",
            "otask_task_move changes task column (stage). otask_board_snapshot gives full board state in one call.",
            "Plan-gated tools are tagged [restricted/plan-gated] in otask_tool_search.",
        ],
        "next_tool": "otask_project_create",
        "related_topics": ['create-project', 'complete-task'],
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
        "related_topics": ['tasks-overview', 'getting_started'],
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
        "related_topics": ['assign-performer', 'workspace-setup'],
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
        "related_topics": ['getting_started', 'performance'],
    },
    "workspace-setup": {
        "summary": "Configure workspace connection and defaults.",
        "tools": ["otask_teams_list", "otask_workspace_overview", "otask_auth_status"],
        "example": "otask_teams_list()",
        "tips": [
            "Set OTASK_DEFAULT_WS_SLUG env var to avoid passing ws_slug every call.",
            "Use UUID slug (not human name) for workspace.",
            "otask_teams_list shows available workspaces with their slugs.",
            "Some tools return 403/404 on lower plans: otask_clients_list, otask_workspace_statistics, "
            "and several board list tools — tagged [restricted/plan-gated] in otask_tool_search.",
        ],
        "next_tool": "otask_teams_list",
        "related_topics": ["getting_started", "ws_slug", "members"],
    },
    "all-topics": {
        "summary": "Index of all available help topics.",
        "tools": ["otask_help"],
        "example": "otask_help(topic='all-topics')",
        "tips": [
            "Pick a topic from related_topics and call otask_help(topic='...').",
            "Use otask_help() without topic to see the list of available topics.",
        ],
        "next_tool": "otask_help",
        "related_topics": [
            "getting_started", "ws_slug", "assign-performer", "create-subtask",
            "create-task", "update-task", "task-description", "kb-links",
            "complete-task", "create-project", "manage-priorities",
            "payments", "articles", "crm-deal", "crm-delete",
            "boards", "performance", "members", "tasks-overview",
            "workspace-setup",
        ],
    },
}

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

    def _ann(
        ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True
    ) -> _TA:
        return _TA(
            readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow
        )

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
            return {
                "ok": True,
                "topic": None,
                "available_topics": list(HELP_TOPICS.keys()),
                "topic_summaries": {
                    name: entry["summary"] for name, entry in HELP_TOPICS.items()
                },
                "usage": (
                    "Call otask_help(topic='<name>') for one workflow guide, "
                    "or otask_help(topic='all') for the full guide set."
                ),
                "profile_warning": profile_warning,
            }

        normalized = _canonical_help_topic(topic)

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
                "ok": True,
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
                "ok": True,
                "topic": resolved_key,
                "guide": entry,
                "available_topics": list(HELP_TOPICS.keys()),
                "next_tool_callable": nt in _tools if nt else None,
                "profile_warning": profile_warning,
            }

        # Fall back to endpoint search for unknown topics
        endpoint_results = search_endpoints(query=normalized, limit=5)

        return {
            "ok": True,
            "topic": topic,
            "guide": None,
            "available_topics": list(HELP_TOPICS.keys()),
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
            result.setdefault("_meta", {})["schema_source"] = "full_registry_readonly"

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

        Destructive operations require ``confirm_destructive=True``; otherwise returns
        ``error_code=confirmation_required`` with entity preview (read-only get/list)
        and a ``retry`` payload — no delete is executed.

        Hidden tools (both destructive and non-destructive) resolve via ``_FULL_TOOL_REGISTRY`` in meta/core. Destructive tools additionally require ``confirm_destructive=True``.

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
        Destructive calls use the same ``confirm_destructive`` gate as ``otask_call``.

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

        async def _run_one(i: int, call: Any) -> dict[str, Any]:
            if not isinstance(call, dict):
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
                return {
                    "tool_name": tool,
                    "ok": ok,
                    "result": r,
                }
            except Exception as exc:
                return {
                    "tool_name": tool,
                    "ok": False,
                    "result": {"error": f"otask_call_batch exception: {exc}"},
                }

        if effective_concurrency == 1:
            # Sequential mode: execute calls one-by-one in order.
            results: list[dict[str, Any]] = []
            for i, call in enumerate(calls):
                results.append(await _run_one(i, call))
        else:
            # Concurrent mode: bounded semaphore + gather.
            semaphore = asyncio.Semaphore(effective_concurrency)

            async def _run_one_concurrent(i: int, call: Any) -> dict[str, Any]:
                async with semaphore:
                    return await _run_one(i, call)

            ordered = await asyncio.gather(
                *(_run_one_concurrent(i, call) for i, call in enumerate(calls))
            )
            results = list(ordered)

        errors = sum(1 for item in results if not item.get("ok", True))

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
        known = {p["name"] for p in catalog}
        if prompt_name not in known:
            return _validation_error(
                method="otask_list_prompts",
                endpoint="",
                error=(
                    f"Unknown prompt '{prompt_name}'. "
                    f"Available: {', '.join(sorted(known)) or '(none)'}"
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
