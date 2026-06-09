"""Task columns, checklist, custom fields MCP tools."""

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
from ._tasks_helpers import (
    TaskToolsShared,
    collect_task_tool_exports,
)
from ._tasks_helpers import (
    ann as _ann,
)


def register_tasks_columns_tools(mcp_server: FastMCP, *, shared: TaskToolsShared) -> dict[str, Any]:
    """Register tools; ``shared`` holds ctx and registration-time caches."""

    # oTask API rejects column create without color (422) although docs imply optional.
    DEFAULT_COLUMN_COLOR = "#579DF8"

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_custom_fields_list(ws_slug: str | None = None) -> dict[str, Any]:
        """List task custom field definitions."""

        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_custom_field_change_position(
        field_id: int | str,
        position: int | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Change sort position of a task custom field."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/change-position"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        body = _compact_params({"field_id": field_id, "position": position})
        if "field_id" not in body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="field_id is required",
                missing_fields=["field_id"],
            )
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_custom_fields_create(
        name: str | None = None,
        type: str | None = None,
        ws_slug: str | None = None,
        show_in_cards: bool | int | None = None,
        always_show_in_task: bool | int | None = None,
    ) -> dict[str, Any]:
        """Create a new custom field for tasks.

        ``type`` must be one of: text, number, select, multiselect, date, checkbox.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields"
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
        if _is_missing(type):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required field: type",
                missing_fields=["type"],
            )

        allowed_types = {"text", "number", "select", "multiselect", "date", "checkbox"}
        if type not in allowed_types:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error=f"Invalid type '{type}'; must be one of: {', '.join(sorted(allowed_types))}",
            )

        body: dict[str, Any] = {"name": name, "type": type}
        if show_in_cards is not None:
            body["show_in_cards"] = show_in_cards
        if always_show_in_task is not None:
            body["always_show_in_task"] = always_show_in_task
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_custom_field_update(
        field_id: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Update a task custom field's name."""

        method = "PUT"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, field_id=field_id)

        body = _compact_params({"name": name})
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Custom field update body must not be empty",
            )

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_custom_field_delete(
        field_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a task custom field permanently."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, field_id=field_id)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_custom_field_option_create(
        field_id: int | str,
        value: str | None = None,
        ws_slug: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Create a new option for a select/multiselect custom field."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}/options"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, field_id=field_id)

        if _is_missing(value):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required field: value",
                missing_fields=["value"],
            )

        body = _compact_params({"value": value, "color": color})
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_custom_field_option_delete(
        field_id: int | str,
        option_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete an option from a select/multiselect custom field."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}/options/{option_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, field_id=field_id, option_id=option_id
        )

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_columns(
        action: str = "list",
        task_column_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List or read task columns (custom board columns) for a workspace.

        ``action`` controls the behaviour:

        - ``list`` (default): return all columns for the workspace.
        - ``read``: return a single column by id (requires ``task_column_id``).
        """

        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        base_template = "/api/v1/ws/{ws_slug}/tasks/columns"
        if not resolved_ws:
            return _missing_ws_error(method="GET", endpoint=base_template)

        action = (action or "list").strip().lower()

        if action == "read":
            if _is_missing(task_column_id):
                return _validation_error(
                    method="GET", endpoint=base_template,
                    error="task_column_id is required for action='read'",
                    field="task_column_id",
                )
            method = "GET"
            endpoint = f"/api/v1/ws/{resolved_ws}/tasks/columns/{task_column_id}"
            client = shared.ctx.get_client(config)
            try:
                data = await client.request(method, endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        # Default: list all columns — prefer GET; bare POST hits the create route on some APIs.
        method = "GET"
        endpoint = base_template.format(ws_slug=resolved_ws)
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            if exc.status_code not in (404, 405):
                return _normalize_error(exc, method=method, endpoint=endpoint)
            err = _normalize_error(exc, method=method, endpoint=endpoint)
            err["hint"] = (
                "Workspace task column list unavailable via GET. "
                "Use otask_project_board_columns_list for kanban columns."
            )
            err["alternative_tool"] = "otask_project_board_columns_list"
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_column_create(
        name: str | None = None,
        ws_slug: str | None = None,
        color: str | None = None,
        board_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Create a task board column.

        The oTask API requires ``color`` (hex like ``#579DF8``) even though it
        is not marked required upstream; when omitted, MCP applies a default
        color and reports it in ``_meta.default_color_applied``.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(method=method, endpoint=endpoint, error="Missing required field: name", missing_fields=["name"])

        default_color_applied = _is_missing(color)
        effective_color = DEFAULT_COLUMN_COLOR if default_color_applied else color

        body = _compact_params({"name": name, "color": effective_color, "board_id": board_id})
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            err = _normalize_error(exc, method=method, endpoint=endpoint)
            if exc.status_code == 422 and "цвет" in str(exc.body).casefold():
                err["hint"] = (
                    "oTask API requires 'color' (hex string like '#579DF8') for column create. "
                    "Pass color explicitly or rely on the MCP default."
                )
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        if default_color_applied:
            result.setdefault("_meta", {})["default_color_applied"] = DEFAULT_COLUMN_COLOR
        return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_column_update(
        task_column_id: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Update a task board column."""

        method = "PUT"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns/{task_column_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_column_id=task_column_id)

        body = _compact_params({"name": name, "color": color})
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Update body must not be empty")

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_task_column_delete(
        task_column_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a task board column."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns/{task_column_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_column_id=task_column_id)

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_checklist_change_status(
        task_slug: str,
        checklist_item_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Toggle a task checklist item status."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/check/{checklist_item_id}/change-status"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug, checklist_item_id=checklist_item_id)

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_update_recurring(
        task_slug: str,
        ws_slug: str | None = None,
        recurring: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Set up or update recurring settings for a task.

        The ``recurring`` dict is sent as a **flat** body (not nested under a
        ``recurring`` key).  Supported fields inside ``recurring``:

        - ``type`` (str): Recurrence type.  One of:
          ``day``, ``week``, ``month``, ``year``.
        - ``interval`` (int): Repeat every N periods.
        - ``end_at`` (str): Optional end date for the recurrence.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-recurring"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        body = _compact_params(recurring) if recurring else {}
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="recurring body must not be empty")
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_disable_recurring(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Disable recurring for a task."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/disable-recurring"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return collect_task_tool_exports(locals())
