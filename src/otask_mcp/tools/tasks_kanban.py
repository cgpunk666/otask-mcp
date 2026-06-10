"""Task kanban, tags, import/export MCP tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..server_core import (
    _compact_params,
    _do_request,
    _extract_ws_slug_from_endpoint,
    _is_missing,
    _missing_ws_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._envelopes import (
    DEFAULT_TAG_COLOR,
    extract_tag_ids_from_task,
    extract_tags_from_list_payload,
)
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit
from ._pagination import paginate_all as _paginate_all
from ._tasks_helpers import (
    TaskToolsShared,
    collect_task_tool_exports,
    load_task_for_tags,
    resolve_requested_tag_ids,
    update_task_tags,
)
from ._tasks_helpers import (
    ann as _ann,
)
from ._validation import validate_non_empty


def register_tasks_kanban_tools(mcp_server: FastMCP, *, shared: TaskToolsShared) -> dict[str, Any]:
    """Register tools; ``shared`` holds ctx and registration-time caches."""

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_tags_list(
        ws_slug: str | None = None,
        model_type: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        auto_paginate: bool = False,
    ) -> dict[str, Any]:
        f"""List workspace tags (via kanban tags catalog).

        {LIST_PAGINATION_DOC}

        Optionally filter by ``model_type`` such as ``Task`` or ``Project``.
        Use returned ``id`` values with ``otask_task_tag_add`` / ``otask_task_tag_remove``,
        or pass ``tag_names`` and let those tools resolve names automatically.
        ``auto_paginate`` fetches all pages automatically.
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/kanbans/tags"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = shared.ctx.get_client(config)

        # --- auto_paginate path ---
        if auto_paginate:
            effective_page_size = per_page if isinstance(per_page, int) and per_page > 0 else 50
            pag_result, pag_err = await _paginate_all(
                _do_request,
                client,
                config,
                method,
                endpoint,
                page_size=effective_page_size,
                max_pages=20,
                data_key="data",
                ws_slug=_extract_ws_slug_from_endpoint(endpoint),
            )
            if pag_err is not None:
                return pag_err

            all_tags: list[Any] = pag_result.get("items", []) if pag_result else []
            if model_type:
                model_key = str(model_type).strip()
                full_model = {
                    "Task": "App\\Models\\Task",
                    "Project": "App\\Models\\Project",
                    "CrmDeal": "App\\Models\\CrmDeal",
                    "CrmContact": "App\\Models\\CrmContact",
                    "CrmCompany": "App\\Models\\CrmCompany",
                    "CrmTask": "App\\Models\\CrmTask",
                }.get(model_key, model_key)
                all_tags = [
                    tag
                    for tag in all_tags
                    if str(tag.get("model_type", "")).endswith(full_model.split("\\")[-1])
                    or tag.get("model_type") == full_model
                ]

            payload = {"count": len(all_tags), "items": all_tags}
            result = _normalize_success(method=method, endpoint=endpoint, data=payload)
            result["_meta"] = {
                "pagination": {
                    "pages_fetched": pag_result.get("pages_fetched", 0) if pag_result else 0,
                    "total": pag_result.get("total") if pag_result else None,
                    "truncated": pag_result.get("truncated", False) if pag_result else False,
                },
            }
            result["source"] = "kanbans/tags"
            return result

        # --- single-page path ---
        params = _compact_params({"page": page, "per_page": per_page})
        data, err = await _do_request(
            client, config, method, endpoint, params=params or None
        )
        if err is not None:
            return err

        tags = extract_tags_from_list_payload(data)
        if model_type:
            model_key = str(model_type).strip()
            full_model = {
                "Task": "App\\Models\\Task",
                "Project": "App\\Models\\Project",
                "CrmDeal": "App\\Models\\CrmDeal",
                "CrmContact": "App\\Models\\CrmContact",
                "CrmCompany": "App\\Models\\CrmCompany",
                "CrmTask": "App\\Models\\CrmTask",
            }.get(model_key, model_key)
            tags = [
                tag
                for tag in tags
                if str(tag.get("model_type", "")).endswith(full_model.split("\\")[-1])
                or tag.get("model_type") == full_model
            ]

        payload = {"count": len(tags), "items": tags}
        result = _normalize_success(method=method, endpoint=endpoint, data=payload)
        result["source"] = "kanbans/tags"
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_tags_list(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List tags currently attached to a task."""

        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        if _is_missing(task_slug):
            return _validation_error(
                method=method,
                endpoint=endpoint_template,
                error="task_slug must not be empty",
                field="task_slug",
            )
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = shared.ctx.get_client(config)
        task_obj, _, task_err = await load_task_for_tags(client, resolved_ws, task_slug)
        if task_err is not None:
            return task_err

        tags = task_obj.get("tags") if isinstance(task_obj.get("tags"), list) else []
        tag_list = tags if isinstance(tags, list) else []
        payload = {
            "count": len(tag_list),
            "items": tags,
            "tag_ids": extract_tag_ids_from_task(task_obj),
        }
        result = _normalize_success(method=method, endpoint=endpoint, data=payload)
        result["source"] = "task_get.tags"
        return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_tag_add(
        task_slug: str,
        ws_slug: str | None = None,
        tag_ids: list[int] | list[str] | None = None,
        tag_names: list[str] | None = None,
    ) -> dict[str, Any]:
        """Attach one or more existing tags to a task.

        Tags are applied via ``POST /tasks/{slug}/update`` with a full ``tags`` id list.
        Pass ``tag_ids`` and/or ``tag_names`` (resolved through ``otask_tags_list``).
        """

        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method="POST", endpoint=endpoint_template)
        if _is_missing(task_slug):
            return _validation_error(
                method="POST",
                endpoint=endpoint_template,
                error="task_slug must not be empty",
                field="task_slug",
            )
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = shared.ctx.get_client(config)
        requested_ids, resolve_err = await resolve_requested_tag_ids(
            client,
            resolved_ws,
            tag_ids=tag_ids,
            tag_names=tag_names,
            method="POST",
            endpoint=endpoint,
        )
        if resolve_err is not None:
            return resolve_err

        task_obj, _, task_err = await load_task_for_tags(client, resolved_ws, task_slug)
        if task_err is not None:
            return task_err

        current_ids = extract_tag_ids_from_task(task_obj)
        merged_ids = list(current_ids)
        for tag_id in requested_ids:
            if tag_id not in merged_ids:
                merged_ids.append(tag_id)
        return await update_task_tags(shared.ctx, client, resolved_ws, task_slug, merged_ids)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_tag_remove(
        task_slug: str,
        ws_slug: str | None = None,
        tag_ids: list[int] | list[str] | None = None,
        tag_names: list[str] | None = None,
    ) -> dict[str, Any]:
        """Detach one or more tags from a task.

        Accepts ``tag_ids`` and/or ``tag_names``. Replaces the task's tag set via
        ``POST /tasks/{slug}/update``.
        """

        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method="POST", endpoint=endpoint_template)
        if _is_missing(task_slug):
            return _validation_error(
                method="POST",
                endpoint=endpoint_template,
                error="task_slug must not be empty",
                field="task_slug",
            )
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = shared.ctx.get_client(config)
        requested_ids, resolve_err = await resolve_requested_tag_ids(
            client,
            resolved_ws,
            tag_ids=tag_ids,
            tag_names=tag_names,
            method="POST",
            endpoint=endpoint,
        )
        if resolve_err is not None:
            return resolve_err

        task_obj, _, task_err = await load_task_for_tags(client, resolved_ws, task_slug)
        if task_err is not None:
            return task_err

        remaining_ids = [
            tag_id for tag_id in extract_tag_ids_from_task(task_obj) if tag_id not in requested_ids
        ]
        return await update_task_tags(shared.ctx, client, resolved_ws, task_slug, remaining_ids)

    @mcp_server.tool(annotations=_ann())
    async def otask_tag_create(
        model_type: str,
        name: str | None = None,
        ws_slug: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Create a new tag in a workspace.

        model_type is required by the oTask API. One of:
          "Task", "Project", "CrmDeal", "CrmContact", "CrmCompany", "CrmTask"
        Shorthand forms (e.g. "Task") are auto-expanded to full class paths.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tags/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required field: name",
                missing_fields=["name"],
            )

        # --- Validate name is not empty/whitespace-only ---
        name_err = validate_non_empty(name, "name")
        if name_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint,
                error=name_err,
                field="name",
            )

        # Expand shorthand model_type to full class path
        _MODEL_SHORTCUTS = {
            "Task": "App\\Models\\Task",
            "Project": "App\\Models\\Project",
            "CrmDeal": "App\\Models\\CrmDeal",
            "CrmContact": "App\\Models\\CrmContact",
            "CrmCompany": "App\\Models\\CrmCompany",
            "CrmTask": "App\\Models\\CrmTask",
        }
        resolved_model = _MODEL_SHORTCUTS.get(model_type or "", model_type)
        if _is_missing(resolved_model):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required field: model_type. Use one of: Task, Project, CrmDeal, CrmContact, CrmCompany, CrmTask",
                missing_fields=["model_type"],
            )

        body = _compact_params(
            {
                "name": name,
                "color": color if color is not None else DEFAULT_TAG_COLOR,
                "model_type": resolved_model,
            }
        )
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_tag_update(
        tag_id: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Update a tag's name and/or color."""

        method = "PUT"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, tag_id=tag_id)

        body = _compact_params({"name": name, "color": color})
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Tag update body must not be empty",
            )

        # --- Validate name is not empty/whitespace-only ---
        if "name" in body:
            name_err = validate_non_empty(name, "name")
            if name_err is not None:
                return _validation_error(
                    method=method, endpoint=endpoint,
                    error=name_err,
                    field="name",
                )

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_tag_delete(
        tag_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a tag permanently."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, tag_id=tag_id)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_kanban_list(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List kanban columns/stages for an oTask workspace."""

        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/kanbans"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_kanban_tags(ws_slug: str | None = None) -> dict[str, Any]:
        """List tags available on kanban boards in a workspace."""

        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/kanbans/tags"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_kanban_tasks(
        ws_slug: str | None = None,
        project_slug: str | None = None,
        board_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch tasks for kanban board view. Requires paid plan (kanbans module)."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/kanbans/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"project_slug": project_slug, "board_slug": board_slug})
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body or None, ws_slug=resolved_ws)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_tag_change_position(
        tag_id: int | str,
        position: float | int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Change the position/order of a tag in lists."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/change-position"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, tag_id=tag_id)

        body = {"position": position}
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_tasks_export(
        ws_slug: str | None = None,
        project_slug: str | None = None,
        format: str | None = None,
    ) -> dict[str, Any]:
        """Export tasks from a workspace."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/export"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"project_slug": project_slug, "format": format})
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body or None, ws_slug=resolved_ws)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_tasks_import_example(ws_slug: str | None = None) -> dict[str, Any]:
        """Download an example CSV for task import."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/example-import"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)

        if err is not None:

            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return collect_task_tool_exports(locals())
