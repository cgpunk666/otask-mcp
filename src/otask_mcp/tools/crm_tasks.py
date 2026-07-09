"""CRM Tasks MCP tools for oTask — tasks attached to deals, NOT regular project tasks."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..context import ToolContext
from ..server_core import (
    _compact_params,
    _do_request,
    _is_missing,
    _missing_ws_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._annotations import _ann
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit
from ._validation import validate_non_empty

# The CRM tasks endpoint prefix
_CRM_TASKS_PREFIX = "/api/v1/ws/{ws_slug}/crm/tasks"


def _resolve_task_identifier(
    task_slug_or_id: str | int | None,
    *,
    method: str,
    endpoint: str,
) -> tuple[str | None, dict[str, Any] | None]:
    """Resolve a single CRM task slug-or-id to a URL path segment."""
    if _is_missing(task_slug_or_id):
        return None, _validation_error(
            method=method,
            endpoint=endpoint,
            error="task_slug_or_id must be provided",
            field="task_slug_or_id",
        )
    return str(task_slug_or_id), None


def register_crm_tasks_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register CRM Tasks-domain tools on the provided FastMCP instance."""

    # ------------------------------------------------------------------
    # CRM Tasks — Read
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_tasks_list(
        funnel_id: int | str | None = None,
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List CRM tasks (column/kanban view) for a workspace or funnel.

        Returns tasks grouped by status/column. Pass ``funnel_id`` to filter
        to a specific CRM funnel.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = f"{_CRM_TASKS_PREFIX}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        # Validate funnel_id is not an empty string
        funnel_err = validate_non_empty(funnel_id, "funnel_id")
        if funnel_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint, error=funnel_err, field="funnel_id"
            )

        body = _compact_params(
            {"funnel_id": funnel_id, "page": page, "per_page": per_page}
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_tasks_list_view(
        funnel_id: int | str | None = None,
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List CRM tasks in flat list view for a workspace or funnel.

        Pass ``funnel_id`` to filter to a specific CRM funnel. Returns a
        flat list of tasks (unlike otask_crm_tasks_list which returns
        column-grouped data).

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = f"{_CRM_TASKS_PREFIX}/list"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        # Validate funnel_id is not an empty string
        funnel_err = validate_non_empty(funnel_id, "funnel_id")
        if funnel_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint, error=funnel_err, field="funnel_id"
            )

        body = _compact_params(
            {"funnel_id": funnel_id, "page": page, "per_page": per_page}
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        result["params"] = body
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_crm_task_get(
        task_slug_or_id: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single CRM task by slug or id.

        ``task_slug_or_id`` can be either the task slug (string) or numeric id.
        """
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = f"{_CRM_TASKS_PREFIX}/{{task}}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_task, id_err = _resolve_task_identifier(
            task_slug_or_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, task=resolved_task)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM Tasks — Write
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_crm_task_update(
        task_slug_or_id: str | int,
        ws_slug: str | None = None,
        name: str | None = None,
        description: str | None = None,
        priority_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Update a CRM task's name, description, and/or priority.

        Provide at least one of ``name``, ``description``, or ``priority_id``.
        """
        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = f"{_CRM_TASKS_PREFIX}/{{task}}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_task, id_err = _resolve_task_identifier(
            task_slug_or_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, task=resolved_task)
        body = _compact_params(
            {"name": name, "description": description, "priority_id": priority_id}
        )
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="CRM task update body must not be empty — provide at least one of name, description, or priority_id",
            )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_crm_task_duplicate(
        task_slug_or_id: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate a CRM task. Creates a copy of the task with its attributes."""
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = f"{_CRM_TASKS_PREFIX}/{{task}}/duplicate"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_task, id_err = _resolve_task_identifier(
            task_slug_or_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, task=resolved_task)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # CRM Tasks — Destructive
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_crm_task_delete(
        task_slug_or_id: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a CRM task permanently.

        .. warning:: This action is **destructive** and cannot be undone.
        """
        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = f"{_CRM_TASKS_PREFIX}/{{task}}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        resolved_task, id_err = _resolve_task_identifier(
            task_slug_or_id,
            method=method,
            endpoint=endpoint_template,
        )
        if id_err is not None:
            return id_err

        endpoint = endpoint_template.format(ws_slug=resolved_ws, task=resolved_task)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True))
    async def otask_crm_tasks_bulk_delete(
        task_ids: list[int | str] | None = None,
        task_slugs_or_ids: list[str | int] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Bulk delete multiple CRM tasks permanently.

        .. warning:: This action is **destructive** and cannot be undone.

        Accepts a list of task IDs or slugs. All matching
        tasks are deleted in a single API call.
        """
        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = f"{_CRM_TASKS_PREFIX}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        effective_ids = task_ids or task_slugs_or_ids
        if not effective_ids:
            return _validation_error(
                method=method,
                endpoint=endpoint_template,
                error="task_ids must be a non-empty list",
                field="task_ids",
            )

        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = {"lists": effective_ids}
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj) and (name.startswith("otask_crm_task") or name.startswith("otask_crm_tasks"))
    }
    return exported
