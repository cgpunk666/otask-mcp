"""Task create/update/delete MCP tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..client import OtaskAPIError
from ..server_core import (
    _compact_params,
    _do_request,
    _is_missing,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._envelopes import (
    _task_board_column_id,
    attach_create_response_meta,
    build_task_move_update_body,
    extract_created_task_identity,
    extract_entity_slug,
    first_present,
    looks_like_task_uuid,
    merge_task_patch_body,
    merge_task_update_body,
    resolve_priority_id,
)
from ._task_completion import (
    completion_via_description_error,
    description_suggests_completion_marking,
)
from ._task_description_markup import attach_description_format_warning
from ._tasks_helpers import (
    TaskToolsShared,
    auto_discover_board_column_id,
    collect_task_tool_exports,
    extract_task_object,
    fetch_board_columns_for_task,
    fetch_task_subtasks,
    find_board_column_for_status,
    link_child_task_to_parent,
    resolve_project_id,
    resolve_task_identifier,
)
from ._tasks_helpers import (
    ann as _ann,
)
from ._validation import validate_iso_date

# ── Deep-search helpers for standardized API responses ───────────────────

_DEEP_SEARCH_MAX_NODES = 128


def _deep_find_project_id(payload: dict) -> int | str | None:
    """Search deeply nested API responses for ``project_id`` or ``project.id``.

    Handles standardized shapes such as ``data.task.project_id``,
    ``data.data.task.project.id``, etc., that the flat 4-way check cannot
    reach.  Uses breadth-first search bounded by ``_DEEP_SEARCH_MAX_NODES``.
    """
    stack: list = [payload]
    seen: set[int] = set()
    max_nodes = _DEEP_SEARCH_MAX_NODES
    while stack and max_nodes > 0:
        max_nodes -= 1
        node = stack.pop()
        node_id = id(node)
        if node_id in seen:
            continue
        seen.add(node_id)
        if isinstance(node, dict):
            # Direct project_id at this level
            pid = node.get("project_id")
            if pid is not None:
                return pid
            # Nested project dict with id
            proj = node.get("project")
            if isinstance(proj, dict):
                proj_id = proj.get("id")
                if proj_id is not None:
                    return proj_id
            for value in node.values():
                if isinstance(value, (dict, list)):
                    stack.append(value)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    stack.append(item)
    return None


def _deep_find_numeric_id(payload: dict) -> int | None:
    """Search deeply nested API responses for a numeric ``id`` field.

    Chases ``data.task.id``, ``data.data.task.id``, etc.  Returns the first
    numeric id found, or ``None``.
    """
    stack: list = [payload]
    seen: set[int] = set()
    max_nodes = _DEEP_SEARCH_MAX_NODES
    while stack and max_nodes > 0:
        max_nodes -= 1
        node = stack.pop()
        node_id = id(node)
        if node_id in seen:
            continue
        seen.add(node_id)
        if isinstance(node, dict):
            raw = node.get("id")
            if raw is not None:
                try:
                    return int(raw)
                except (ValueError, TypeError):
                    pass
            for value in node.values():
                if isinstance(value, (dict, list)):
                    stack.append(value)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    stack.append(item)
    return None


def register_tasks_mutations_tools(mcp_server: FastMCP, *, shared: TaskToolsShared) -> dict[str, Any]:
    """Register tools; ``shared`` holds ctx and registration-time caches."""

    @mcp_server.tool(annotations=_ann())
    async def otask_task_create(
        name: str,
        board_column_id: int | str | None = None,
        board_id: int | str | None = None,
        end_at: str | None = None,
        ws_slug: str | None = None,
        comment: str | None = None,
        description: str | None = None,
        priority_id: int | str | None = None,
        project_id: int | str | None = None,
        project_slug: str | None = None,
        custom_fields: dict[str, Any] | list[Any] | None = None,
        performers: list[int] | list[str] | None = None,
    ) -> dict[str, Any]:
        """Create an oTask task after validating required fields locally.

        Only ``name`` is required. ``board_id``, ``board_column_id``, and
        ``end_at`` are optional — many oTask projects use simple task lists
        without kanban boards. When ``board_id`` is provided but
        ``board_column_id`` is not, the first column of the board is used
        automatically (fetched via the project boards endpoint).

        ``project_id`` accepts an integer id or a UUID slug (resolved via
        ``otask_projects_list``). Prefer ``project_slug`` for UUID slugs.
        Use ``otask_projects_list(ws_slug)`` to get both ``id`` and ``slug``.
        ``priority_id``: 1=low, 2=medium, 3=high, 4=critical.
        ``performers``: array of user_id integers from ``otask_members_list``.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        # --- Validate only 'name' as required ---
        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required task create field(s): name",
                missing_fields=["name"],
            )

        # --- Validate date fields ---
        date_err = validate_iso_date(end_at)
        if date_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint,
                error=f"end_at: {date_err}",
                field="end_at",
            )

        # --- Auto-discover board_column_id when board_id is given without one ---
        resolved_board_column_id = board_column_id
        if board_id is not None and board_column_id is None:
            resolved_board_column_id = await auto_discover_board_column_id(shared, config, resolved_ws, board_id)

        client = shared.ctx.get_client(config)
        normalized_project_id, project_err = await resolve_project_id(
            project_id,
            project_slug,
            client=client,
            ws_slug=resolved_ws,
            method=method,
            endpoint=endpoint,
        )
        if project_err is not None:
            return project_err

        # Normalize: treat empty performers list as not provided
        normalized_performers = performers if performers else None

        body = _compact_params(
            {
                "name": name,
                "board_column_id": resolved_board_column_id,
                "board_id": board_id,
                "end_at": end_at,
                "comment": comment,
                "description": description,
                "priority_id": priority_id,
                "project_id": normalized_project_id,
                "custom_fields": custom_fields,
                "performers": normalized_performers,
            }
        )

        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)
        if err is not None:
            return err

        result = _normalize_success(method=method, endpoint=endpoint, data=data)

        slug, _task_id = extract_created_task_identity(data)
        if slug:
            result["task_slug"] = slug
            result["task_url"] = f"{config.base_url}/{resolved_ws}/tasks/{slug}"

        attach_create_response_meta(result, data)
        entity_slug = extract_entity_slug(data)
        if entity_slug:
            result.setdefault("_meta", {})["entity_slug"] = entity_slug
        attach_description_format_warning(result, description)
        return result

    @mcp_server.tool(annotations=_ann())
    async def otask_task_create_subtask(
        name: str | None = None,
        parent_slug: str | None = None,
        parent_task_slug: str | None = None,
        parent_id: int | str | None = None,
        board_column_id: int | str | None = None,
        board_id: int | str | None = None,
        end_at: str | None = None,
        ws_slug: str | None = None,
        comment: str | None = None,
        description: str | None = None,
        priority_id: int | str | None = None,
        project_id: int | str | None = None,
        project_slug: str | None = None,
        custom_fields: dict[str, Any] | list[Any] | None = None,
        performers: list[int] | list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a subtask and link it to a parent task in one call.

        Combines task creation + parent linking. ``name`` and ``parent_slug`` are required.
        The child task inherits the parent's project if ``project_id`` is not specified.
        ``project_slug`` accepts a UUID slug and is resolved to integer ``project_id``.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        parent_slug = first_present(parent_slug, parent_task_slug, parent_id)

        # --- Validate required fields ---
        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required field(s): name",
                missing_fields=["name"],
            )
        if _is_missing(parent_slug):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required field(s): parent_slug",
                missing_fields=["parent_slug"],
            )

        client = shared.ctx.get_client(config)
        project_inherited = False
        effective_project_id = project_id
        effective_project_slug = project_slug

        if effective_project_id is None and effective_project_slug is None:
            parent_lookup = f"/api/v1/ws/{resolved_ws}/tasks/{parent_slug}"
            parent_data, _ = await _do_request(client, config, "GET", parent_lookup, ws_slug=resolved_ws)
            if isinstance(parent_data, dict):
                _pid = (
                    parent_data.get("project_id")
                    or (parent_data.get("project", {}).get("id") if isinstance(parent_data.get("project"), dict) else None)
                    or (parent_data.get("data", {}).get("project_id") if isinstance(parent_data.get("data"), dict) else None)
                    or (
                        parent_data.get("data", {}).get("project", {}).get("id")
                        if isinstance(parent_data.get("data"), dict) and isinstance(parent_data.get("data", {}).get("project"), dict)
                        else None
                    )
                    or _deep_find_project_id(parent_data)
                )
                if _pid is not None:
                    effective_project_id = _pid
                    project_inherited = True

        normalized_project_id, project_err = await resolve_project_id(
            effective_project_id,
            effective_project_slug,
            client=client,
            ws_slug=resolved_ws,
            method=method,
            endpoint=endpoint,
        )
        if project_err is not None:
            return project_err

        # --- Auto-discover board_column_id when board_id is given without one ---
        resolved_board_column_id = board_column_id
        if board_id is not None and board_column_id is None:
            resolved_board_column_id = await auto_discover_board_column_id(shared, config, resolved_ws, board_id)

        # Normalize: treat empty performers list as not provided
        normalized_performers = performers if performers else None

        body = _compact_params(
            {
                "name": name,
                "board_column_id": resolved_board_column_id,
                "board_id": board_id,
                "end_at": end_at,
                "comment": comment,
                "description": description,
                "priority_id": priority_id,
                "project_id": normalized_project_id,
                "custom_fields": custom_fields,
                "performers": normalized_performers,
            }
        )

        # --- Step 1: Create the task ---
        create_data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:
            return err

        # Extract slug / id of created task
        child_slug, child_id = extract_created_task_identity(create_data)

        if not child_slug:
            # Creation succeeded but no slug — return what we have
            return {
                "ok": True,
                "method": method.upper(),
                "endpoint": endpoint,
                "data": {
                    **create_data,
                    "parent_linked": False,
                    "error": "could not link: no child slug returned from create",
                },
            }

        # --- Step 2: Resolve parent_slug → parent_id ---
        assert parent_slug is not None  # validated above
        resolved_parent_id: int | None = None
        if parent_slug.isdigit():
            resolved_parent_id = int(parent_slug)
        else:
            parent_lookup = f"/api/v1/ws/{resolved_ws}/tasks/{parent_slug}"
            client2 = shared.ctx.get_client(config)
            try:
                task_data = await client2.request("GET", parent_lookup)
            except OtaskAPIError as exc:
                # Partial success: created but cannot resolve parent
                return {
                    "ok": True,
                    "method": method.upper(),
                    "endpoint": endpoint,
                    "data": {
                        "child": {"slug": child_slug, "name": name, "id": child_id},
                        "parent_linked": False,
                        "error": f"could not link: parent lookup failed: {exc}",
                    },
                    "_meta": {"project_inherited": project_inherited},
                }
            if isinstance(task_data, dict) and "id" in task_data:
                resolved_parent_id = int(task_data["id"])
            elif (
                isinstance(task_data, dict)
                and isinstance(task_data.get("data"), dict)
                and "id" in task_data["data"]
            ):
                resolved_parent_id = int(task_data["data"]["id"])
            else:
                # Deep search: response may be nested as data.task.id or data.data.task.id
                found_id = _deep_find_numeric_id(task_data)
                if found_id is not None:
                    resolved_parent_id = found_id

        if resolved_parent_id is None:
            return {
                "ok": True,
                "method": method.upper(),
                "endpoint": endpoint,
                "data": {
                    "child": {"slug": child_slug, "name": name, "id": child_id},
                    "parent_linked": False,
                    "error": f"could not link: could not resolve parent_slug '{parent_slug}' to id",
                },
                "_meta": {"project_inherited": project_inherited},
            }

        # --- Step 3: Link child → parent ---
        client3 = shared.ctx.get_client(config)
        try:
            await link_child_task_to_parent(
                client3,
                ws_slug=resolved_ws,
                child_slug=child_slug,
                parent_id=resolved_parent_id,
            )
        except OtaskAPIError as exc:
            return {
                "ok": True,
                "method": method.upper(),
                "endpoint": endpoint,
                "data": {
                    "child": {"slug": child_slug, "name": name, "id": child_id},
                    "parent_linked": False,
                    "error": f"could not link: {exc}",
                },
                "_meta": {"project_inherited": project_inherited},
            }

        data = {
            "child": {"slug": child_slug, "name": name, "id": child_id},
            "parent_linked": True,
            "parent_slug": parent_slug,
        }
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        result["_meta"] = {"project_inherited": project_inherited}
        attach_description_format_warning(result, description)
        return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_patch(
        task_slug: str | None = None,
        task_id: int | str | None = None,
        name: str | None = None,
        description: str | None = None,
        priority_id: int | str | None = None,
        priority: str | int | None = None,
        performers: list[int] | list[str] | None = None,
        performer_ids: list[int] | list[str] | None = None,
        end_at: str | None = None,
        board_column_id: int | str | None = None,
        status: str | None = None,
        merge: bool = True,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Apply a partial update to an oTask task with automatic merge.

        When ``merge=True`` (default), reads the current task state first,
        then merges only the fields you provide, and sends the complete body
        to the API. This prevents accidental resets of priority, deadline,
        or performers.

        When ``merge=False``, sends only the provided fields directly.

        **priority_id**: 1=low, 2=medium, 3=high, 4=critical.
        **priority**: shorthand for ``priority_id`` — ``low``, ``medium``,
        ``normal``, ``high``, ``critical``, ``urgent``, or Russian labels
        (``низкий``, ``средний``, ``высокий``, ``критический``).
        **performers**: array of user_id integers from ``otask_members_list``.
        **performer_ids**: alias for ``performers`` (same array of user_id integers).
        **status**: shorthand for ``board_column_id`` — ``done``, ``in_progress``,
        ``review``, or ``todo`` (resolved via the task board columns).

        To mark a task **complete**, prefer ``otask_task_complete`` or pass
        ``status='done'``. Do **not** put ✅/«Выполнено» only in ``description`` —
        that does not change kanban status (see ``otask_help(topic='complete-task')``).
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        if performers is None and performer_ids is not None:
            performers = performer_ids

        resolved_priority_id, priority_err = resolve_priority_id(
            priority=priority,
            priority_id=priority_id,
        )
        if priority_err is not None:
            return _validation_error(
                method=method,
                endpoint=endpoint_template.format(ws_slug=resolved_ws, task_slug="{task_slug}"),
                error=priority_err["error"],
                field=priority_err.get("field", "priority"),
            )

        has_updatable_input = any(
            value is not None and not _is_missing(value)
            for value in (name, description, resolved_priority_id, performers, end_at, board_column_id, status)
        )
        if not has_updatable_input:
            placeholder_endpoint = endpoint_template.format(
                ws_slug=resolved_ws,
                task_slug=task_slug if not _is_missing(task_slug) else "{task_slug}",
            )
            return _validation_error(
                method=method,
                endpoint=placeholder_endpoint,
                error="At least one field to patch must be provided (name, description, priority_id, priority, performers, end_at, board_column_id, or status)",
            )

        status_provided = status is not None and not _is_missing(status)
        column_provided = board_column_id is not None and not _is_missing(board_column_id)
        if (
            description is not None
            and not _is_missing(description)
            and not status_provided
            and not column_provided
            and description_suggests_completion_marking(str(description))
        ):
            placeholder_endpoint = endpoint_template.format(
                ws_slug=resolved_ws,
                task_slug=task_slug if not _is_missing(task_slug) else "{task_slug}",
            )
            return completion_via_description_error(
                method=method,
                endpoint=placeholder_endpoint,
            )

        lookup_client = None
        if _is_missing(task_slug) and task_id is not None and not _is_missing(task_id):
            task_id_text = str(task_id)
            if not looks_like_task_uuid(task_id_text):
                lookup_client = shared.ctx.get_client(config)

        resolved_task_ref, id_err = await resolve_task_identifier(
            task_slug,
            task_id,
            method=method,
            endpoint=endpoint_template.format(ws_slug=resolved_ws, task_slug="{task_slug}"),
            client=lookup_client,
            ws_slug=resolved_ws,
        )
        if id_err is not None:
            return id_err
        assert resolved_task_ref is not None
        task_slug = resolved_task_ref
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = lookup_client or shared.ctx.get_client(config)

        resolved_board_column_id = board_column_id
        status_applied = False
        if status is not None and board_column_id is None:
            get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
            status_task_data, err = await _do_request(client, config, "GET", get_endpoint, ws_slug=resolved_ws)

            if err is not None:
                return err

            status_task_obj = extract_task_object(status_task_data)
            columns = await fetch_board_columns_for_task(
                client,
                config,
                resolved_ws,
                status_task_obj,
            )
            resolved_board_column_id = find_board_column_for_status(columns, status)
            if resolved_board_column_id is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error=f"Could not resolve status '{status}' to a board column",
                    field="status",
                )
            status_applied = True

        # Validate: at least one updatable field must be provided
        provided_fields = _compact_params(
            {
                "name": name,
                "description": description,
                "priority_id": resolved_priority_id,
                "performers": performers,
                "end_at": end_at,
                "board_column_id": resolved_board_column_id,
            }
        )

        # --- Validate date fields before proceeding ---
        date_val_err = validate_iso_date(end_at) if "end_at" in provided_fields else None
        if date_val_err is not None:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error=f"end_at: {date_val_err}",
                field="end_at",
            )

        if not provided_fields:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="At least one field to patch must be provided (name, description, priority_id, priority, performers, end_at, board_column_id, or status)",
            )

        if merge:
            # Step 1: GET current task state
            get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
            current_data, err = await _do_request(client, config, "GET", get_endpoint, ws_slug=resolved_ws)

            if err is not None:
                return err

            # Step 2: Extract current values from response
            task_obj = extract_task_object(current_data)

            previous_values: dict[str, Any] = {}
            if "name" in provided_fields:
                previous_values["name"] = task_obj.get("name")
            if "description" in provided_fields:
                previous_values["description"] = task_obj.get("description")
            if "priority_id" in provided_fields:
                previous_values["priority_id"] = task_obj.get("priority_id") or (
                    task_obj.get("priority", {}).get("id")
                    if isinstance(task_obj.get("priority"), dict)
                    else None
                )
            if "performers" in provided_fields:
                previous_values["performers"] = task_obj.get("performers")
            if "end_at" in provided_fields:
                previous_values["end_at"] = task_obj.get("end_at")
            if "board_column_id" in provided_fields:
                previous_values["board_column_id"] = task_obj.get("board_column_id")

            body = merge_task_patch_body(task_obj, provided_fields)
            data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

            if err is not None:
                return err

            changed_fields = list(provided_fields.keys())
            if status_applied:
                changed_fields.append("status")
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {
                "changed_fields": changed_fields,
                "previous_values": previous_values,
                "merge": True,
            }
            if status_applied:
                result["_meta"]["status"] = status
                result["_meta"]["resolved_board_column_id"] = resolved_board_column_id
            attach_description_format_warning(result, description)
            return result

        else:
            # merge=False: send only provided fields directly
            body = provided_fields
            data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

            if err is not None:
                return err
            changed_fields = list(provided_fields.keys())
            if status_applied:
                changed_fields.append("status")
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {
                "changed_fields": changed_fields,
                "merge": False,
            }
            if status_applied:
                result["_meta"]["status"] = status
                result["_meta"]["resolved_board_column_id"] = resolved_board_column_id
                result["_meta"]["completion_applied"] = True
            attach_description_format_warning(result, description)
            return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_complete(
        task_slug: str | None = None,
        task_id: int | str | None = None,
        ws_slug: str | None = None,
        status: str = "done",
    ) -> dict[str, Any]:
        """Mark an oTask task complete by moving it to the done/completed board column.

        Use this when the user asks to «отметить выполненным», «закрыть задачу»,
        or «mark as done» — **not** by editing ``description`` with checkmarks.

        Sets kanban status via ``board_column_id`` (resolved from ``status``, default
        ``done``). Check the response: ``_meta.resolved_board_column_id`` must be set;
        if status resolution fails, add a «Готово» column on the board or pass an
        explicit ``board_column_id`` via ``otask_task_patch``.

        Checklist items: ``otask_task_checklist_change_status`` per row (not text in KB).
        """

        result = await otask_task_patch(
            task_slug=task_slug,
            task_id=task_id,
            ws_slug=ws_slug,
            status=status,
            merge=True,
        )
        if result.get("ok"):
            meta = result.setdefault("_meta", {})
            meta["completion_tool"] = "otask_task_complete"
            if not meta.get("resolved_board_column_id"):
                meta["completion_warning"] = (
                    "Status was requested but board column was not resolved — "
                    "task may still appear open on the kanban. "
                    "Use otask_project_board_columns_list and pass board_column_id, "
                    "or add a completed-type column on the board."
                )
        return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_update(task_slug: str, json_body: dict[str, Any] | None = None, ws_slug: str | None = None) -> dict[str, Any]:
        """Update an oTask task with a caller-provided JSON body; empty bodies are rejected."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = _compact_params(json_body or {})
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Task update body must not be empty")

        get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
        client = shared.ctx.get_client(config)
        current_data, err = await _do_request(client, config, "GET", get_endpoint, ws_slug=resolved_ws)

        if err is not None:
            return err

        task_obj = extract_task_object(current_data)
        merged_body = merge_task_update_body(task_obj, body)
        data, err = await _do_request(client, config, method, endpoint, json=merged_body, ws_slug=resolved_ws)

        if err is not None:
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        auto_merged = sorted(set(merged_body.keys()) - set(body.keys()))
        if auto_merged:
            result["_meta"] = {"merge": True, "auto_merged_fields": auto_merged}
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_comments_list(
        task_slug: str,
        ws_slug: str | None = None,
        excepit_ids: list[int] | list[str] | str | None = None,
        comment_id: int | str | None = None,
    ) -> dict[str, Any]:
        """List comments for a task. The API field is spelled ``excepit_ids`` in oTask docs."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/get"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = _compact_params({"excepit_ids": excepit_ids, "comment_id": comment_id})

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_comment_add(
        task_slug: str,
        comment: str | None = None,
        text: str | None = None,
        ws_slug: str | None = None,
        parent_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Add a text comment to a task. File upload is intentionally not implemented in v1.

        **comment**: comment body text sent to the API.
        **text**: alias for ``comment`` when agents pass ``text`` instead.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/store"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        if _is_missing(comment) and text is not None and not _is_missing(text):
            comment = text
        if _is_missing(comment):
            return _validation_error(method=method, endpoint=endpoint, error="comment must not be empty")
        # Bug #80: CKEditor sanitizer strips <em> tags — replace with <i> before sending
        if comment is not None:
            comment = comment.replace("<em>", "<i>").replace("</em>", "</i>")
        body = _compact_params({"comment": comment, "parent_id": parent_id})

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_comment_update(
        task_slug: str,
        comment_slug: str | int,
        ws_slug: str | None = None,
        comment: str | None = None,
        text: str | None = None,
    ) -> dict[str, Any]:
        """Update a task comment by slug or id."""

        method = "PATCH"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws,
            task_slug=task_slug,
            comment_slug=comment_slug,
        )
        body_text = comment
        if _is_missing(body_text) and text is not None and not _is_missing(text):
            body_text = text
        if _is_missing(body_text):
            return _validation_error(method=method, endpoint=endpoint, error="comment text must not be empty")
        # Bug #80: CKEditor sanitizer strips <em> tags — replace with <i> before sending
        if body_text is not None:
            body_text = body_text.replace("<em>", "<i>").replace("</em>", "</i>")
        body = _compact_params({"comment": body_text})
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:
            # Bug #79: oTask API may return 405 for PUT/PATCH on comment updates.
            # Workaround: create a new comment with updated content, then delete old comment.
            if err.get("status_code") == 405:
                # Step 1: Create NEW comment with updated content
                create_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}/comments/store"
                create_body = _compact_params({"comment": body_text})
                new_data, create_err = await _do_request(
                    client, config, "POST", create_endpoint, json=create_body, ws_slug=resolved_ws,
                )
                if create_err is not None:
                    create_err["note"] = "Bug #79 workaround: create-comment failed after 405 on update"
                    return create_err

                # Step 2: Delete OLD comment (best-effort — ignore errors)
                delete_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}/comments/{comment_slug}/destroy"
                await _do_request(client, config, "DELETE", delete_endpoint, ws_slug=resolved_ws)

                result = _normalize_success(method="POST", endpoint=create_endpoint, data=new_data)
                result["_method"] = "delete-and-recreate"
                return result
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_task_comment_delete(
        task_slug: str,
        comment_slug: str | int,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a task comment permanently."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws,
            task_slug=task_slug,
            comment_slug=comment_slug,
        )
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_task_delete(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Delete an oTask task permanently."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_duplicate(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate an existing oTask task."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/duplicate"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    async def _fallback_move_via_update(
        client: Any, config: Any, ws_slug: str, task_slug: str,
        board_column_id: int | str, move_endpoint: str, update_endpoint: str,
    ) -> dict[str, Any]:
        """Fallback: move task via update when the native move endpoint fails or doesn't persist."""
        get_endpoint = f"/api/v1/ws/{ws_slug}/tasks/{task_slug}"
        current_data, get_err = await _do_request(client, config, "GET", get_endpoint, ws_slug=ws_slug)
        if get_err is not None:
            return get_err

        task_obj = extract_task_object(current_data)
        merged_body = build_task_move_update_body(task_obj, board_column_id)
        data, update_err = await _do_request(
            client, config, "POST", update_endpoint, json=merged_body, ws_slug=ws_slug,
        )
        if update_err is not None:
            update_err["hint"] = (
                "Kanban move endpoint unavailable; tried POST /tasks/{slug}/update with "
                "merged board_column_id. Verify column id via otask_project_boards_compact_list."
            )
            update_err["alternative_tool"] = "otask_project_boards_compact_list"
            return update_err

        result = _normalize_success(method="POST", endpoint=update_endpoint, data=data)
        result["fallback"] = True
        result["fallback_from"] = move_endpoint
        return result


    async def _verify_move_took_effect(
        client: Any, config: Any, ws_slug: str, task_slug: str,
        expected_column_id: int,
    ) -> tuple[bool, dict[str, Any] | None]:
        """Verify the move actually changed board_column_id by fetching the task."""
        verify_endpoint = f"/api/v1/ws/{ws_slug}/tasks/{task_slug}"
        verify_data, verify_err = await _do_request(
            client, config, "GET", verify_endpoint, ws_slug=ws_slug,
        )
        if verify_err is not None:
            return True, None  # can't verify — assume success

        task_obj = extract_task_object(verify_data)
        current_id = _task_board_column_id(task_obj)
        if current_id == expected_column_id:
            return True, None  # correctly persisted

        return False, verify_data


    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_move(
        task_slug: str,
        board_column_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Move an oTask task to a different kanban column.

        WARNING: When the native move endpoint returns 404 (known upstream issue),
        this tool falls back to a full task-update with merged board_column_id.
        The fallback may unintentionally overwrite other task fields with stale
        cached data. Verify the task after move to ensure no data loss.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        update_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
        move_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=move_template)
        move_endpoint = move_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        update_endpoint = update_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        move_body = _compact_params({"board_column_id": board_column_id})

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, move_endpoint, json=move_body, ws_slug=resolved_ws)
        if err is not None:
            if err.get("status_code") != 404:
                return err

            return await _fallback_move_via_update(client, config, resolved_ws, task_slug, board_column_id, move_endpoint, update_endpoint)

        if isinstance(board_column_id, int):
            verified, err = await _verify_move_took_effect(client, config, resolved_ws, task_slug, board_column_id)
            if not verified:
                return await _fallback_move_via_update(client, config, resolved_ws, task_slug, board_column_id, move_endpoint, update_endpoint)

        return _normalize_success(method=method, endpoint=move_endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_archive(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Archive an oTask task."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/in-archive"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_unarchive(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Restore an archived oTask task back to active status."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/unarchive"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_set_parent(
        task_slug: str,
        parent_slug: str | None = None,
        parent_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Set the parent task for an oTask task (create subtask relationship).
        Accept parent_slug or parent_id; resolves slug to id automatically."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/parent"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        # Resolve parent identifier to an integer id
        if parent_id is not None:
            resolved_parent_id = int(parent_id)
        elif parent_slug is not None:
            # parent_slug might be a digit-string that is actually an id
            if parent_slug.isdigit():
                resolved_parent_id = int(parent_slug)
            else:
                # Fetch task by slug to extract its numeric id
                lookup_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{parent_slug}"
                client = shared.ctx.get_client(config)
                task_data, err = await _do_request(client, config, "GET", lookup_endpoint, ws_slug=resolved_ws)

                if err is not None:
                    return err
                # API returns the task object — extract id
                if isinstance(task_data, dict) and "id" in task_data:
                    resolved_parent_id = int(task_data["id"])
                elif isinstance(task_data, dict) and "data" in task_data and isinstance(task_data["data"], dict) and "id" in task_data["data"]:
                    resolved_parent_id = int(task_data["data"]["id"])
                else:
                    return {"ok": False, "error": f"Could not resolve parent_slug '{parent_slug}' to a task id", "method": method, "endpoint": endpoint}
        else:
            return {"ok": False, "error": "Either parent_slug or parent_id is required", "method": method, "endpoint": endpoint}

        body = _compact_params({"parent_id": resolved_parent_id})

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_list_get(
        ws_slug: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        """Get tasks via detailed POST list endpoint (advanced/raw payload).

        Agent guidance:
        - Prefer ``otask_tasks_compact_list`` for scenario-first workflows.
        - Use this endpoint mainly for diagnostics/edge cases requiring full
          backend response structure.
        - Do not start with workspace-wide raw scans.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"page": page, "per_page": per_page})
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body or None, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_list_get_more(
        ws_slug: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        """Paginate further into the detailed raw task-list endpoint.

        Advanced/debug helper for ``otask_task_list_get`` flows. For typical
        agent work, prefer scoped ``otask_tasks_compact_list`` calls instead of
        iterating broad raw pages.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get-more"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"page": page, "per_page": per_page})
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, json=body or None, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_list_get_children(
        ws_slug: str | None = None,
        task_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get child subtasks for the raw detailed list-view workflow.

        Intended as a companion to ``otask_task_list_get`` when reconstructing
        list-view trees. For normal retrieval, resolve candidates with
        ``otask_tasks_compact_list`` and then use targeted ``otask_task_get``.
        """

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
        assert task_slug is not None

        client = shared.ctx.get_client(config)
        try:
            subtasks, _task_obj = await fetch_task_subtasks(client, resolved_ws, task_slug)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        payload = {"count": len(subtasks), "items": subtasks}
        result = _normalize_success(method=method, endpoint=endpoint, data=payload)
        result["source"] = "task_get.subtasks"
        return result

    @mcp_server.tool(annotations=_ann())
    async def otask_task_comment_create(
        task_slug: str,
        text: str | None = None,
        comment: str | None = None,
        ws_slug: str | None = None,
        parent_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Alias for ``otask_comment_add`` — agents commonly search for ``otask_task_comment_create``.

        ``text`` is the preferred parameter name (mapped to ``comment`` internally).
        """
        return await otask_comment_add(
            task_slug=task_slug,
            comment=comment,
            text=text,
            ws_slug=ws_slug,
            parent_id=parent_id,
        )

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_comment_add(
        task_slug: str,
        comment: str | None = None,
        text: str | None = None,
        ws_slug: str | None = None,
        parent_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Alias for ``otask_comment_add`` — 'task_comment_add' naming consistency.

        ``text`` is the preferred parameter name (mapped to ``comment`` internally).
        """
        return await otask_comment_add(
            task_slug=task_slug,
            comment=comment,
            text=text,
            ws_slug=ws_slug,
            parent_id=parent_id,
        )

    return collect_task_tool_exports(locals())
