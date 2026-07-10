"""``otask_agent_playbook`` — structured agent onboarding guide for oTask MCP.

Provides a read-only JSON document with step-by-step recipes for common
workflows, tool discovery, member resolution, task lifecycle, KB articles,
finance, CRM, storage, profile selection, and safety guardrails.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..context import ToolContext
from ._annotations import _ann

_WS = "866076a5-0711-4045-8b42-00d5b1e6f70c"


def _build_playbook() -> dict[str, Any]:
    return {
        "discovery": {
            "title": "Workspace Discovery",
            "summary": "How to discover the current workspace and its contents.",
            "steps": [
                {
                    "step": 1,
                    "tool": "otask_teams_list",
                    "description": "List all workspaces available to the authenticated user.",
                    "params": {"compact": True},
                    "output_key": "data[].slug",
                    "pitfall": "Never use workspace display name as ws_slug — always use the UUID slug from teams_list.",
                },
                {
                    "step": 2,
                    "tool": "otask_workspace_overview",
                    "description": "Get a high-level summary of a specific workspace (projects, tasks, members count).",
                    "params": {"ws_slug": _WS},
                    "pitfall": "workspace_overview gives counts only; use individual list tools for detailed data.",
                },
                {
                    "step": 3,
                    "tool": "otask_workspace_resolve",
                    "description": "Resolve a workspace by fuzzy name match (returns slug, name, confidence).",
                    "params": {"name": "My Workspace"},
                    "pitfall": "Low confidence matches may need verification via teams_list.",
                },
            ],
            "best_practice": "Always call otask_teams_list(compact=True) first to get workspace UUIDs, then workspace_overview for counts and structure.",
        },
        "member_resolution": {
            "title": "Member Resolution",
            "summary": "How to resolve human-readable member names to numeric IDs.",
            "steps": [
                {
                    "step": 1,
                    "tool": "otask_member_resolve",
                    "description": "Resolve a member by name, email, or username.",
                    "params": {"ws_slug": _WS, "query": "John Doe"},
                    "output_key": "data.id",
                    "pitfall": "Partial names may return multiple matches; check the result list.",
                },
                {
                    "step": 2,
                    "tool": "otask_members_list",
                    "description": "List all members with IDs and roles.",
                    "params": {"ws_slug": _WS, "compact": True},
                    "pitfall": "Large workspaces may need pagination — check _meta.pagination for has_more.",
                },
            ],
            "best_practice": "Use member_resolve for single lookups, members_list for bulk member discovery or filtering by role.",
        },
        "task_workflows": {
            "title": "Task Workflows",
            "summary": "Create, list, update, and complete tasks. For project setup with tasks+subtasks, prefer otask_project_bootstrap (1 call instead of 20-25).",
            "steps": [
                {
                    "step": 0,
                    "phase": "bootstrap",
                    "tool": "otask_project_bootstrap",
                    "description": "★ PREFERRED: Create a project with tasks and subtasks in ONE call. Use this when task structure is known upfront.",
                    "params": {"ws_slug": _WS, "project_name": "Sprint 1", "tasks": [{"name": "Task A", "subtasks": [{"name": "Sub 1"}]}]},
                    "output_key": "data.project.slug, data.tasks[].slug",
                    "pitfall": "If tasks depend on dynamically discovered data (resolved member IDs, existing board columns), use the multi-step list→create→batch path below.",
                },
                {
                    "step": 1,
                    "phase": "list",
                    "tool": "otask_tasks_list",
                    "description": "List tasks with optional filters.",
                    "params": {"ws_slug": _WS, "limit": 50, "compact": True},
                    "pitfall": "Default limit may be low; set limit explicitly or use pagination.",
                },
                {
                    "step": 2,
                    "phase": "create",
                    "tool": "otask_task_create",
                    "description": "Create a task in a project.",
                    "params": {"ws_slug": _WS, "project_id": 123, "name": "New task", "description": "<p>Task description in CKEditor HTML</p>"},
                    "output_key": "data.slug",
                    "pitfall": "project_id is required when workspace has no default project. Check _meta.response for board/project slug.",
                },
                {
                    "step": 3,
                    "phase": "update",
                    "tool": "otask_task_patch",
                    "description": "Partially update a task (safer than update).",
                    "params": {"ws_slug": _WS, "task_slug": "my-task-slug", "merge": True, "status": "done"},
                    "pitfall": "Always use merge=True for safe partial updates — prevents accidentally clearing unset fields.",
                },
                {
                    "step": 4,
                    "phase": "complete",
                    "tool": "otask_task_patch",
                    "description": "Mark task as done by setting status or board_column_id.",
                    "params": {"ws_slug": _WS, "task_slug": "my-task-slug", "status": "done", "board_column_id": 999},
                    "pitfall": "If the board has only one column, 'done' won't move visually. Add a 'Completed' column first.",
                },
                {
                    "step": 5,
                    "phase": "checklists",
                    "tool": "otask_task_checklist_change_status",
                    "description": "Mark individual checklist items as done (toggle only).",
                    "params": {"ws_slug": _WS, "task_slug": "my-task-slug", "checklist_item_id": 1, "checked": True},
                    "pitfall": "There is no otask_task_checklist_add — adding items is UI/upstream only. Toggle existing rows with change_status; don't use description checkboxes.",
                },
            ],
            "order_of_operations": "list → get (for details) → create/patch → verify (get again)",
            "best_practice": "Prefer task_patch with merge=True over task_update for safe partial modifications.",
        },
        "knowledge_base": {
            "title": "Knowledge Base (Articles)",
            "summary": "Create and manage KB articles with CKEditor HTML format.",
            "checklist": [
                "Call otask_list_prompts(name='kb-markup') or otask_help(topic='articles') BEFORE writing content",
                "Content MUST be CKEditor HTML, NOT Markdown",
                "Use <a href=\"/ws/{ws_slug}/document/{article_slug}\">Title</a> for internal links",
                "Use <a href=\"/ws/{ws_slug}/tasks/{task_slug}\">#123 Title</a> for task links",
                "Checkboxes: use CKEditor todo-list widget, NOT ☐/☑ characters",
                "Never use api.otask.ru or path /articles/ in URLs — use /document/",
                "Always verify _meta.content_warning in response for format issues",
            ],
            "steps": [
                {
                    "step": 1,
                    "tool": "otask_list_prompts",
                    "description": "Get KB markup guide before writing.",
                    "params": {"name": "kb-markup"},
                },
                {
                    "step": 2,
                    "tool": "otask_articles_list",
                    "description": "List existing articles to avoid duplicates.",
                    "params": {"ws_slug": _WS},
                },
                {
                    "step": 3,
                    "tool": "otask_article_create",
                    "description": "Create a new KB article.",
                    "params": {"ws_slug": _WS, "title": "My Article", "content": "<p>HTML content here</p>"},
                    "pitfall": "content must be valid CKEditor HTML. Markdown will not render correctly.",
                },
            ],
            "best_practice": "Always read kb-markup prompt first, use otask_help(topic='articles') for structure, and check _meta warnings after create/update.",
        },
        "finance": {
            "title": "Finance (Payments)",
            "summary": "Payment lifecycle: create, list, update, delete.",
            "steps": [
                {
                    "step": 1,
                    "tool": "otask_payment_categories_list",
                    "description": "List payment categories for categorization.",
                    "params": {"ws_slug": _WS},
                },
                {
                    "step": 2,
                    "tool": "otask_payments_list",
                    "description": "List payments with date/category filters.",
                    "params": {"ws_slug": _WS, "compact": True, "date_from": "2025-01-01", "date_to": "2025-12-31"},
                    "pitfall": "Large date ranges may produce many results — use pagination or date_from/date_to.",
                },
                {
                    "step": 3,
                    "tool": "otask_payment_create",
                    "description": "Create a new payment record.",
                    "params": {"ws_slug": _WS, "amount": 1500.00, "category_id": 3, "description": "Monthly subscription"},
                },
                {
                    "step": 4,
                    "tool": "otask_payments_delete",
                    "description": "Delete payments (destructive — requires confirmation).",
                    "params": {"ws_slug": _WS, "payment_ids": [1, 2, 3]},
                    "pitfall": "ALWAYS preview first with payments_list to verify IDs. Requires confirm_destructive=True.",
                },
            ],
            "best_practice": "Always list before delete to verify IDs. Use payment_analytics for summaries instead of manual calculation.",
        },
        "crm": {
            "title": "CRM (Deals, Contacts, Companies)",
            "summary": "CRM entity lifecycle.",
            "steps": [
                {
                    "step": 1,
                    "tool": "otask_crm_funnels_list",
                    "description": "List CRM funnels (pipelines) with stages.",
                    "params": {"ws_slug": _WS},
                },
                {
                    "step": 2,
                    "tool": "otask_crm_companies_list",
                    "description": "List companies.",
                    "params": {"ws_slug": _WS, "compact": True},
                },
                {
                    "step": 3,
                    "tool": "otask_crm_contacts_list",
                    "description": "List contacts.",
                    "params": {"ws_slug": _WS, "compact": True},
                },
                {
                    "step": 4,
                    "tool": "otask_crm_deal_create",
                    "description": "Create a deal in a funnel stage.",
                    "params": {"ws_slug": _WS, "funnel_id": 1, "stage_id": 2, "name": "New deal", "amount": 5000},
                    "output_key": "deal_id",
                    "pitfall": "funnel_id and stage_id are required. Get them from funnels_list first.",
                },
                {
                    "step": 5,
                    "tool": "otask_crm_deal_delete",
                    "description": "Delete a deal (destructive).",
                    "params": {"ws_slug": _WS, "deal_id": 123},
                    "pitfall": "Get deal_id from the create response or deals_list. Requires confirm_destructive=True.",
                },
            ],
            "best_practice": "Always discover funnels first (funnel → stages → create deal). Delete via deal_id from the create response.",
        },
        "storage": {
            "title": "Storage",
            "summary": "Browse, upload, and manage files.",
            "steps": [
                {
                    "step": 1,
                    "tool": "otask_storage_browse",
                    "description": "Browse storage contents (folders and files).",
                    "params": {"ws_slug": _WS},
                },
                {
                    "step": 2,
                    "tool": "otask_storage_upload",
                    "description": "Upload a file to storage.",
                    "params": {"ws_slug": _WS, "file_path": "/path/to/local/file.pdf"},
                },
                {
                    "step": 3,
                    "tool": "otask_storage_delete",
                    "description": "Delete files/folders by slug (destructive).",
                    "params": {"ws_slug": _WS, "media_ids": ["folder-or-file-slug"]},
                    "pitfall": "media_ids must be SLUGs (not numeric IDs from browse). Use confirm_destructive=True.",
                },
            ],
            "best_practice": "Browse first to verify slugs before upload/delete. media_ids in delete must be slugs, not numeric IDs.",
        },
        "profiles": {
            "title": "Tool Profiles",
            "summary": "Which profile to use for which use case.",
            "table": {
                "meta": {
                    "description": "6 discovery meta-tools only (search, schema, call, help)",
                    "use_case": "When you need to discover/call tools dynamically without loading all 160+ tools",
                    "tools": "otask_tool_search, otask_tool_schema, otask_schema_summary, otask_call, otask_call_batch, otask_help, otask_list_prompts",
                    "workspace_unaware": True,
                },
                "core": {
                    "description": "~25 most-used tools (tasks, projects, members, overview)",
                    "use_case": "Day-to-day task/project operations with reduced tool noise",
                    "tools_included": "task CRUD, project list, member resolve, workspace overview, global search",
                },
                "full": {
                    "description": "All 160+ tools",
                    "use_case": "Complete access for any operation",
                    "tools_included": "Everything",
                },
                "ops": {
                    "description": "Tasks + projects + members + board operations",
                    "use_case": "Operations role — data entry, task management, member administration",
                },
                "consolidated": {
                    "description": "Same as full but with unified consolidated tools replacing individual CRUD",
                    "use_case": "When you prefer consolidated domain tools (otask_payment, otask_article, etc.)",
                },
                "tasks-only": {
                    "description": "Only task-related tools (CRUD, comments, tags, custom fields, kanban)",
                    "use_case": "Task-focused workflows",
                },
                "crm-only": {
                    "description": "Only CRM tools (deals, companies, contacts, funnels)",
                    "use_case": "CRM-focused workflows",
                },
                "projects-only": {
                    "description": "Only project and board tools",
                    "use_case": "Project management workflows",
                },
            },
            "selection_guide": "For the playbook itself and discovery, use meta. For task work, use core or tasks-only. For CRM/finance, use crm-only or full. Start with meta and otask_call to the tools you need.",
        },
        "safety": {
            "title": "Safety & Guardrails",
            "summary": "Destructive operation confirmation and raw_request limitations.",
            "rules": [
                {
                    "rule": "destructive_confirmation",
                    "description": "Destructive operations (delete/destroy/remove/archive) require confirm_destructive=True when OTASK_REQUIRE_CONFIRM_DESTRUCTIVE=1. Pass confirm_destructive as a top-level param on otask_call / otask_call_batch — not inside args.",
                    "env": "OTASK_REQUIRE_CONFIRM_DESTRUCTIVE=1 (or OTASK_DESTRUCTIVE_MODE=preview)",
                    "example": 'otask_call(tool_name="otask_task_delete", args={"ws_slug":"...", "task_slug":"..."}, confirm_destructive=True)',
                },
                {
                    "rule": "raw_request_blocked",
                    "description": "otask_raw_request is disabled by default. Set OTASK_ENABLE_RAW_REQUEST=1 to enable.",
                },
                {
                    "rule": "raw_request_via_call",
                    "description": "otask_call permanently blocks invocation of otask_raw_request (even with confirm_destructive).",
                },
                {
                    "rule": "ws_slug_validation",
                    "description": "ws_slug must be a UUID from otask_teams_list. Human-readable names are rejected with validation errors.",
                },
                {
                    "rule": "absolute_urls_blocked",
                    "description": "otask_raw_request only accepts relative /api/v1/ paths. Absolute and protocol-relative URLs are blocked.",
                },
            ],
            "best_practice": "Configure OTASK_REQUIRE_CONFIRM_DESTRUCTIVE=1 for safety. Always review the preview envelope before confirming destructive operations.",
        },
        "call_optimization": {
            "title": "Call Optimization",
            "summary": "Compound tools, batch patterns, and minimizing round-trips. Default to compound tools whenever possible.",
            "rules": [
                {
                    "rule": "bootstrap_over_crud",
                    "priority": "HIGHEST",
                    "description": "★ DEFAULT: Use otask_project_bootstrap for project + tasks + subtasks creation. Reduces 20-25 calls to 1-2. Only fall back to individual otask_task_create when tasks MUST be created one-by-one with intermediate validation.",
                    "example": 'otask_project_bootstrap(ws_slug="...", project_name="Sprint", tasks=[{"name":"T1","subtasks":[{"name":"S1"}]}])',
                    "key_rule": "If you know the task structure upfront — use bootstrap. It is ALWAYS the right first choice.",
                },
                {
                    "rule": "batch_creates",
                    "description": "Use otask_call_batch for creating/updating multiple independent entities. 10 task_create calls become 1 call_batch.",
                    "example": 'otask_call_batch(calls=[{"tool_name":"otask_task_create","args":{...}}, ...])',
                },
                {
                    "rule": "resolve_over_list",
                    "description": "Use otask_resolve(entity_type=..., query=...) to find a single entity by name. Replaces members_list+filter or tasks_list+filter.",
                    "example": 'otask_resolve(entity_type="member", query="Alice")',
                },
                {
                    "rule": "preview_before_delete",
                    "description": "Use otask_preview_delete to verify deletion targets before executing. Replaces per-entity get+review+delete loops.",
                },
                {
                    "rule": "read_cache",
                    "description": "otask_projects_list, otask_members_list, otask_teams_list, and other list tools use a read cache (TTL 120s). Cache hits include _meta.cached=true.",
                    "example": "Make multiple reads for the same tool with same params — only the first call hits the API.",
                },
                {
                    "rule": "workspace_overview_vs_individual",
                    "description": "Use workspace_overview for high-level counts. Use individual list tools for filtered/detailed data.",
                    "example": "Instead of calling projects_list + tasks_list + members_list separately, start with workspace_overview for counts, then drill down.",
                },
                {
                    "rule": "batch_calls",
                    "description": "Use otask_call_batch for independent parallel calls. Use concurrency=1 for sequential dependent calls.",
                    "example": 'otask_call_batch(calls=[{"tool_name":"otask_projects_list","args":{"ws_slug":"..."}}, {"tool_name":"otask_members_list","args":{"ws_slug":"..."}}])',
                },
                {
                    "rule": "compact_lists",
                    "description": "Use compact=True (default) for list tools to reduce payload size. Set compact=False only when you need full entity details.",
                },
                {
                    "rule": "cache_invalidation",
                    "description": "Use otask_cache_invalidate(tools=['otask_projects_list']) after mutations to force fresh reads.",
                },
            ],
            "best_practice": "Batch independent reads with otask_call_batch. Use compact=True. Cache auto-expires in 120s — invalidate manually after writes.",
        },
    }


def register_agent_playbook_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register the agent playbook tool on the provided FastMCP instance."""

    _playbook = _build_playbook()

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_agent_playbook(section: str | None = None) -> dict[str, Any]:
        """Return a structured agent onboarding guide for common oTask workflows.

        Provides step-by-step recipes for workspace discovery, member resolution,
        task lifecycle, KB articles, finance, CRM, storage, profile selection,
        safety guardrails, and call optimization.

        Pass ``section`` to return a single section. Available sections:
        discovery, member_resolution, task_workflows, knowledge_base, finance,
        crm, storage, profiles, safety, call_optimization.

        Without ``section``, returns all sections plus a summary index.
        """

        if section and section.strip():
            normalized = section.strip().casefold()
            if normalized in _playbook:
                return {
                    "ok": True,
                    "section": normalized,
                    "playbook": {normalized: _playbook[normalized]},
                }
            return {
                "ok": False,
                "error": f"Unknown section '{section}'. Available: {', '.join(sorted(_playbook.keys()))}",
                "available_sections": sorted(_playbook.keys()),
            }

        section_summaries = {
            key: {"title": value["title"], "summary": value["summary"]}
            for key, value in _playbook.items()
        }

        return {
            "ok": True,
            "section": None,
            "sections": sorted(_playbook.keys()),
            "section_summaries": section_summaries,
            "playbook": _playbook,
            "usage": "Use section='discovery' (or any other key) for a single topic.",
        }

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj) and name.startswith("otask_")
    }
    return exported
