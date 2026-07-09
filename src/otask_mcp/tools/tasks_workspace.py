"""Workspace overview MCP tools."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from mcp.server.fastmcp import FastMCP

from ..server_core import (
    _compact_params,
    _compact_task,
    _do_request,
    _extract_compact_pagination,
    _extract_items,
    _extract_task_items,
    _missing_ws_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._tasks_helpers import (
    TaskToolsShared,
    collect_task_tool_exports,
    parse_dt,
    sort_compact_tasks,
    task_done_flag,
    task_has_performer,
)
from ._tasks_helpers import (
    ann as _ann,
)


def register_tasks_workspace_tools(mcp_server: FastMCP, *, shared: TaskToolsShared) -> dict[str, Any]:
    """Register tools; ``shared`` holds ctx and registration-time caches."""

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_workspace_overview(
        ws_slug: str | None = None,
        include_samples: bool = True,
        sample_limit: int = 10,
    ) -> dict[str, Any]:
        """Return bounded, deterministic workspace summary with optional samples.

        The response includes ``reference_data`` with hardcoded lookup tables
        (task priorities, project priorities, payment types) that the oTask API
        does not expose via dedicated endpoints.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if sample_limit < 1:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="sample_limit must be >= 1",
                field="sample_limit",
            )
        sample_limit = min(sample_limit, 50)

        client = shared.ctx.get_client(config)
        members_endpoint = f"/api/v1/ws/{resolved_ws}/members"
        projects_endpoint = f"/api/v1/ws/{resolved_ws}/panel/projects"
        tasks_endpoint = f"/api/v1/ws/{resolved_ws}/tasks"

        members_data, members_err = await _do_request(client, config, method, members_endpoint, params={"per_page": sample_limit}, ws_slug=resolved_ws)
        if members_err is not None:
            return members_err
        projects_data, projects_err = await _do_request(client, config, method, projects_endpoint, params={"per_page": sample_limit}, ws_slug=resolved_ws)
        if projects_err is not None:
            return projects_err
        tasks_data, tasks_err = await _do_request(client, config, method, tasks_endpoint, params={"per_page": 100}, ws_slug=resolved_ws)
        if tasks_err is not None:
            return tasks_err

        member_items = _extract_items(members_data, candidate_keys=("members", "items", "records", "data"))
        project_items = _extract_items(projects_data, candidate_keys=("projects", "items", "records", "data"))
        task_items = _extract_task_items(tasks_data)
        now_utc = datetime.now(UTC)

        done_count = sum(1 for task in task_items if task_done_flag(task))
        overdue_count = sum(
            1
            for task in task_items
            if (dt := parse_dt(task.get("end_at") or task.get("localtz_end_at"))) is not None and dt < now_utc
        )
        no_performer_count = sum(1 for task in task_items if not task_has_performer(task))

        members_total = _extract_compact_pagination(members_data).get("total") or len(member_items)
        projects_total = _extract_compact_pagination(projects_data).get("total") or len(project_items)

        payload: dict[str, Any] = {
            "members_summary": {"count": members_total},
            "projects_summary": {
                "count": projects_total,
                "active": sum(1 for project in project_items if not bool(project.get("archived") or project.get("is_archive"))),
                "archived": sum(1 for project in project_items if bool(project.get("archived") or project.get("is_archive"))),
            },
            "tasks_summary": {
                "count": len(task_items),
                "done": done_count,
                "open": max(len(task_items) - done_count, 0),
                "overdue": overdue_count,
                "no_performer": no_performer_count,
            },
            "reference_data": {
                "task_priorities": [
                    {"id": 1, "name": "Низкий"},
                    {"id": 2, "name": "Средний"},
                    {"id": 3, "name": "Высокий"},
                    {"id": 4, "name": "Критический"},
                ],
                "project_priorities": [
                    {"id": 100, "name": "Низкий"},
                    {"id": 200, "name": "Средний"},
                    {"id": 300, "name": "Высокий"},
                ],
                "payment_types": [
                    {"id": 100, "name": "Доход"},
                    {"id": 200, "name": "Расход"},
                ],
            },
        }

        if include_samples:
            payload["sample_limit"] = sample_limit
            payload["samples"] = {
                "members": [
                    {
                        "user_id": member.get("user_id") or member.get("id"),
                        "name": member.get("name") or member.get("full_name"),
                        "email": member.get("email"),
                        "slug": member.get("slug"),
                    }
                    for member in member_items[:sample_limit]
                ],
                "projects": [
                    {
                        "id": project.get("id"),
                        "slug": project.get("slug"),
                        "name": project.get("name") or project.get("title"),
                        "archived": bool(project.get("archived") or project.get("is_archive")),
                    }
                    for project in project_items[:sample_limit]
                ],
                "tasks": sort_compact_tasks([_compact_task(task) for task in task_items])[:sample_limit],
            }

        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    @mcp_server.tool(annotations=_ann())
    async def otask_workspace_create(
        name: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Create a new workspace (team space)."""

        method = "POST"
        endpoint = "/api/v1/ws/create"
        body = _compact_params({"name": name, "description": description})
        if not body or "name" not in body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="name is required",
                field="name",
            )
        config = shared.ctx.config_factory()
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_workspace_update(
        ws_slug: str,
        name: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Update workspace settings (name, description)."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"name": name, "description": description})
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="At least one of name or description must be provided",
            )

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True))
    async def otask_workspace_destroy(
        ws_slug: str,
    ) -> dict[str, Any]:
        """Permanently delete a workspace (DESTRUCTIVE — cannot be undone)."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return collect_task_tool_exports(locals())
