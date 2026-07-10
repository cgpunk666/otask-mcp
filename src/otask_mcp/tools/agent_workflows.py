"""High-level agent workflows for oTask MCP.

Provides tools that reduce tool-call count for common agent patterns:
- ``otask_resolve`` — find any entity (member, task, project, etc.) by name.
- ``otask_preview_delete`` — dry-run bulk deletion showing what would be removed.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from ..context import ToolContext
from ..server_core import (
    _do_request,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)

# Entity types the resolver understands.
_RESOLVER_ENTITIES = (
    "member",
    "task",
    "project",
    "workspace",
    "crm_deal",
    "article",
    "client",
)


def register_agent_workflows_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register agent-workflow tools on the MCP server."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)

    # ── otask_resolve ──────────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_resolve(
        entity_type: str,
        query: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Find any oTask entity by name, slug, or fuzzy match.

        Supported *entity_type* values: member, task, project, workspace,
        crm_deal, article, client.

        The tool automatically picks the best search endpoint and returns
        a compact list of matches with id/slug/name for each candidate.
        """
        etype = str(entity_type).strip().lower()
        if etype not in _RESOLVER_ENTITIES:
            return _validation_error(
                method="otask_resolve",
                endpoint="",
                error=f"Unknown entity_type '{entity_type}'. Use one of: {', '.join(_RESOLVER_ENTITIES)}",
            )

        config = ctx.config_factory()
        ws = _resolve_ws_slug(config, ws_slug)
        if not ws:
            return _validation_error(
                method="otask_resolve", endpoint="",
                error="No workspace configured. Set OTASK_DEFAULT_WS_SLUG or pass ws_slug.",
            )
        client = ctx.get_client(config)

        # Pick the best search endpoint per entity type.
        if etype == "member":
            endpoint = f"/api/v1/ws/{ws}/members"
            method = "GET"
        elif etype == "task":
            endpoint = f"/api/v1/ws/{ws}/tasks"
            method = "POST"
        elif etype == "project":
            endpoint = f"/api/v1/ws/{ws}/projects"
            method = "GET"
        elif etype == "workspace":
            # Workspace resolve doesn't use workspace-scoped endpoint.
            endpoint = "/api/v1/teams"
            method = "GET"
        elif etype == "crm_deal":
            endpoint = f"/api/v1/ws/{ws}/crm/tasks/list"
            method = "POST"
        elif etype == "article":
            endpoint = f"/api/v1/ws/{ws}/articles"
            method = "GET"
        elif etype == "client":
            endpoint = f"/api/v1/ws/{ws}/clients"
            method = "GET"
        else:
            return _validation_error(method="otask_resolve", endpoint="", error=f"Unhandled entity_type: {etype}")

        # Build search parameters.
        params: dict[str, Any] = {}
        if method == "POST":
            params["search"] = query
        else:
            params["search"] = query

        try:
            if method == "POST":
                data, err = await _do_request(client, config, method, endpoint, json=params)
            else:
                data, err = await _do_request(client, config, method, endpoint, params=params)
        except Exception as exc:
            return _validation_error(method="otask_resolve", endpoint=endpoint, error=str(exc))
        if err is not None:
            return err

        # Normalize results into a compact candidate list.
        candidates: list[dict[str, Any]] = []
        raw_items = _extract_list(data)
        for item in raw_items[:20]:
            candidate: dict[str, Any] = {}
            for field in ("id", "slug", "name", "title", "full_name", "email"):
                if field in item:
                    candidate[field] = item[field]
            # Special case: member has user sub-object
            user = item.get("user") if isinstance(item.get("user"), dict) else None
            if user:
                candidate.setdefault("name", user.get("name") or user.get("full_name"))
                candidate.setdefault("email", user.get("email"))
                candidate.setdefault("id", user.get("id"))
            if not candidate:
                continue
            candidates.append(candidate)

        return _normalize_success(
            method="otask_resolve", endpoint="",
            data={"entity_type": etype, "query": query, "candidates": candidates},
        )

    # ── otask_preview_delete ───────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, ow=True))
    async def otask_preview_delete(
        entity_type: str,
        entity_slugs: list[str],
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Preview what would be deleted without executing the deletion.

        *entity_type*: task, project, crm_deal
        *entity_slugs*: list of entity identifiers to preview.

        Returns the entity names and metadata that would be deleted,
        plus a summary of what the actual deletion tool would do.
        Does NOT perform any deletion.
        """
        etype = str(entity_type).strip().lower()
        if etype not in ("task", "project", "crm_deal"):
            return _validation_error(
                method="otask_preview_delete", endpoint="",
                error=f"Preview delete only supports task/project/crm_deal, got '{entity_type}'",
            )
        if not entity_slugs or not isinstance(entity_slugs, list):
            return _validation_error(
                method="otask_preview_delete", endpoint="",
                error="entity_slugs must be a non-empty list of slugs",
            )

        config = ctx.config_factory()
        ws = _resolve_ws_slug(config, ws_slug)
        if not ws:
            return _validation_error(
                method="otask_preview_delete", endpoint="",
                error="No workspace configured.",
            )
        client = ctx.get_client(config)

        previews: list[dict[str, Any]] = []
        endpoint_base = f"/api/v1/ws/{ws}"
        for slug in entity_slugs[:50]:  # safety cap
            if etype == "task":
                ep = f"{endpoint_base}/tasks/{slug}"
            elif etype == "project":
                ep = f"{endpoint_base}/projects/{slug}"
            else:  # crm_deal
                ep = f"{endpoint_base}/crm/tasks/{slug}"

            try:
                data, err = await _do_request(client, config, "GET", ep)
            except Exception:
                previews.append({"slug": slug, "found": False, "error": "lookup failed"})
                continue
            if err is not None:
                previews.append({"slug": slug, "found": False, "error": err.get("error", "unknown")})
                continue
            name = data.get("name") or data.get("title") or "(unnamed)"
            previews.append({"slug": slug, "found": True, "name": name})

        found = [p for p in previews if p.get("found")]
        missing = [p for p in previews if not p.get("found")]

        delete_tool = {
            "task": "otask_task_delete",
            "project": "otask_project_delete",
            "crm_deal": "otask_crm_task_delete",
        }[etype]

        return _normalize_success(
            method="otask_preview_delete", endpoint="",
            data={
                "entity_type": etype,
                "total_requested": len(entity_slugs),
                "found": len(found),
                "missing": len(missing),
                "items": previews,
                "action": f"Use {delete_tool} with individual slugs to delete.",
            },
        )

    return {"otask_resolve": otask_resolve, "otask_preview_delete": otask_preview_delete}


def _extract_list(data: Any) -> list[dict[str, Any]]:
    """Extract a list of dicts from common oTask response shapes."""
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        for key in ("list", "data", "items", "members", "records"):
            val = data.get(key)
            if isinstance(val, list):
                return [item for item in val if isinstance(item, dict)]
            if isinstance(val, dict):
                nested = _extract_list(val)
                if nested:
                    return nested
        # Flat dict — the whole response is the entity.
        return [data]
    return []
