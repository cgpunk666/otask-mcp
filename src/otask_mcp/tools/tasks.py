"""Task-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..config import OtaskConfig


def register_task_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register task-domain tools on the provided FastMCP instance."""

    OtaskAPIError = helpers["OtaskAPIError"]

    def _compact_params(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_params"](*args, **kwargs)

    def _compact_task(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_task"](*args, **kwargs)

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _do_request(*args: Any, **kwargs: Any) -> Any:
        return helpers["_do_request"](*args, **kwargs)

    def _extract_items(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_items"](*args, **kwargs)

    def _extract_response_meta(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_response_meta"](*args, **kwargs)

    def _extract_compact_pagination(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_compact_pagination"](*args, **kwargs)

    def _extract_task_items(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_task_items"](*args, **kwargs)

    def _extract_ws_slug_from_endpoint(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_ws_slug_from_endpoint"](*args, **kwargs)

    def _get_client(*args: Any, **kwargs: Any) -> Any:
        return helpers["_get_client"](*args, **kwargs)

    def _is_missing(*args: Any, **kwargs: Any) -> Any:
        return helpers["_is_missing"](*args, **kwargs)

    def _missing_ws_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_missing_ws_error"](*args, **kwargs)

    def _normalize_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_error"](*args, **kwargs)

    def _normalize_success(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_success"](*args, **kwargs)

    def _resolve_ws_slug(*args: Any, **kwargs: Any) -> Any:
        return helpers["_resolve_ws_slug"](*args, **kwargs)

    def _validation_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_validation_error"](*args, **kwargs)

    board_column_cache: dict[tuple[str, str], int | str] = {}

    @mcp_server.tool()
    def otask_tasks_list(
        ws_slug: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
        separate_subtasks: bool | int | str | None = None,
        project: str | int | None = None,
        performer: str | int | None = None,
        tag: str | int | None = None,
        priority: str | int | None = None,
        column_value: str | int | None = None,
        status_id: int | str | None = None,
        end_at_from: str | None = None,
        end_at_to: str | None = None,
        start_at_from: str | None = None,
        start_at_to: str | None = None,
        created_at_from: str | None = None,
        created_at_to: str | None = None,
    ) -> dict[str, Any]:
        """List tasks in a workspace with optional filters (raw API payload).

        Agent guidance:
        - Prefer ``otask_tasks_compact_list`` for routine triage and browsing.
        - Use this raw endpoint for advanced/debug cases where full upstream
          payload shape is required.
        - Avoid workspace-wide unfiltered scans; scope by project/performer/date.
        """
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params(
            {
                "page": page,
                "per_page": per_page,
                "separate_subtasks": separate_subtasks,
                "project": project,
                "performer": performer,
                "tag": tag,
                "priority": priority,
                "column_value": column_value,
                "status_id": status_id,
                "end_at_from": end_at_from,
                "end_at_to": end_at_to,
                "start_at_from": start_at_from,
                "start_at_to": start_at_to,
                "created_at_from": created_at_from,
                "created_at_to": created_at_to,
            }
        )
        client = _get_client(config)
        data, err = _do_request(
            client,
            config,
            method,
            endpoint,
            params=params,
            ws_slug=_extract_ws_slug_from_endpoint(endpoint),
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_tasks_compact_list(
        ws_slug: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
        separate_subtasks: bool | int | str | None = None,
        project: str | int | None = None,
        performer: str | int | None = None,
        tag: str | int | None = None,
        priority: str | int | None = None,
        column_value: str | int | None = None,
        status_id: int | str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        start_at_from: str | None = None,
        start_at_to: str | None = None,
        created_at_from: str | None = None,
        created_at_to: str | None = None,
        include_raw: bool = False,
        strict_performer: bool = False,
        max_pages: int | None = None,
    ) -> dict[str, Any]:
        """List tasks with server-side filters and return lightweight task records.

        ``date_from`` and ``date_to`` map to oTask deadline filters.

        Optional optimizations:
        - ``strict_performer=True``: keep only tasks where ``performer`` is in task performers.
        - ``max_pages``: auto-fetch several pages in one tool call and merge results.
        """

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        base_params = _compact_params(
            {
                "per_page": per_page,
                "separate_subtasks": separate_subtasks,
                "project": project,
                "performer": performer,
                "tag": tag,
                "priority": priority,
                "column_value": column_value,
                "status_id": status_id,
                "end_at_from": date_from,
                "end_at_to": date_to,
                "start_at_from": start_at_from,
                "start_at_to": start_at_to,
                "created_at_from": created_at_from,
                "created_at_to": created_at_to,
            }
        )

        client = _get_client(config)

        # Single-page mode (backward compatible default)
        pages_to_fetch = 1
        start_page = page
        if max_pages is not None:
            if max_pages <= 0:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="max_pages must be >= 1",
                    field="max_pages",
                )
            pages_to_fetch = max_pages
            if start_page is None:
                start_page = 1

        all_raw_pages: list[Any] = []
        all_tasks: list[dict[str, Any]] = []
        meta_last: dict[str, Any] = {}
        pagination_last: dict[str, Any] = {}
        requested_performer_id = str(performer) if performer is not None else None
        fetched_pages = 0

        for idx in range(pages_to_fetch):
            current_page = (start_page + idx) if start_page is not None else None
            params = _compact_params({**base_params, "page": current_page})

            data, err = _do_request(
                client,
                config,
                method,
                endpoint,
                params=params,
                ws_slug=_extract_ws_slug_from_endpoint(endpoint),
            )
            if err is not None:
                return err

            page_tasks = _extract_task_items(data)
            raw_page_count = len(page_tasks)
            fetched_pages += 1
            if strict_performer and requested_performer_id is not None:
                filtered: list[dict[str, Any]] = []
                for task in page_tasks:
                    compact = _compact_task(task)
                    performers_compact = compact.get("performers")
                    if not isinstance(performers_compact, list):
                        continue
                    performer_ids = {
                        str(item.get("id"))
                        for item in performers_compact
                        if isinstance(item, dict) and item.get("id") is not None
                    }
                    if requested_performer_id in performer_ids:
                        filtered.append(task)
                page_tasks = filtered

            all_tasks.extend(page_tasks)
            meta_last = _extract_response_meta(data)
            pagination_last = _extract_compact_pagination(data)
            if include_raw:
                all_raw_pages.append(data)

            # Early stop when requested page size looks capped/short on API side
            expected_page_size = per_page if isinstance(per_page, int) and per_page > 0 else None
            if expected_page_size is not None and raw_page_count < expected_page_size:
                break
            if raw_page_count == 0:
                break

        items = [_compact_task(task) for task in all_tasks]
        pagination: dict[str, Any] = dict(pagination_last)
        pagination["fetched_pages"] = fetched_pages
        compact_data: dict[str, Any] = {
            "count": len(items),
            "items": items,
            "meta": meta_last,
            "pagination": pagination,
        }
        if include_raw:
            compact_data["raw"] = all_raw_pages if pages_to_fetch > 1 else (all_raw_pages[0] if all_raw_pages else None)

        result = _normalize_success(method=method, endpoint=endpoint, data=compact_data)
        result["params"] = _compact_params({**base_params, "page": page})
        return result

    @mcp_server.tool()
    def otask_task_get(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Fetch an oTask task by slug."""
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    def _auto_discover_board_column_id(
        config: OtaskConfig, ws_slug: str, board_id: int | str
    ) -> int | str | None:
        """Try to fetch the first board column from the project boards endpoint.

        Returns the column id (``id`` field) of the first column found, or ``None``
        if discovery fails (non-critical — the API may still accept the task).
        """
        import logging

        logger = logging.getLogger("otask_mcp")
        cache_key = (ws_slug, str(board_id))
        if cache_key in board_column_cache:
            return board_column_cache[cache_key]

        try:
            client = _get_client(config)
            # Fetch all boards for the workspace; find the one matching board_id
            data = client.request("GET", f"/api/v1/ws/{ws_slug}/boards")
            boards = _extract_items(data, candidate_keys=("boards", "items", "records", "data"))
            for board in boards:
                board_id_val = board.get("id") or board.get("slug")
                if str(board_id_val) == str(board_id):
                    columns = board.get("columns") or board.get("statuses") or []
                    if columns and isinstance(columns, list):
                        first_col = columns[0]
                        col_id = first_col.get("id")
                        if col_id is not None:
                            board_column_cache[cache_key] = col_id
                            logger.debug("Auto-discovered board_column_id=%s for board_id=%s", col_id, board_id)
                            return col_id
                    break
        except Exception:
            logger.debug("Could not auto-discover board_column_id for board_id=%s", board_id, exc_info=True)
        return None

    @mcp_server.tool()
    def otask_task_create(
        name: str | None = None,
        board_column_id: int | str | None = None,
        board_id: int | str | None = None,
        end_at: str | None = None,
        ws_slug: str | None = None,
        comment: str | None = None,
        description: str | None = None,
        priority_id: int | str | None = None,
        project_id: int | str | None = None,
        custom_fields: dict[str, Any] | list[Any] | None = None,
    ) -> dict[str, Any]:
        """Create an oTask task after validating required fields locally.
    
        Only ``name`` is required. ``board_id``, ``board_column_id``, and
        ``end_at`` are optional — many oTask projects use simple task lists
        without kanban boards. When ``board_id`` is provided but
        ``board_column_id`` is not, the first column of the board is used
        automatically (fetched via the project boards endpoint).
    
        ``project_id`` accepts either a UUID string or an integer.
        """
    
        method = "POST"
        config = _config_factory()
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
    
        # --- Auto-discover board_column_id when board_id is given without one ---
        resolved_board_column_id = board_column_id
        if board_id is not None and board_column_id is None:
            resolved_board_column_id = _auto_discover_board_column_id(
                config, resolved_ws, board_id
            )
    
        # --- Normalize project_id (UUID or integer) ---
        normalized_project_id = project_id
        if project_id is not None and isinstance(project_id, str):
            try:
                normalized_project_id = int(project_id)
            except ValueError:
                # Looks like a UUID — pass it through as-is
                pass
    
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
            }
        )
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
    
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
    
        # --- Augment response with slug / URL when available ---
        if isinstance(data, dict):
            slug = data.get("slug") or data.get("data", {}).get("slug") if isinstance(data.get("data"), dict) else data.get("slug")
            if slug:
                result["task_slug"] = slug
                result["task_url"] = f"{config.base_url}/{resolved_ws}/tasks/{slug}"
    
        return result

    @mcp_server.tool()
    def otask_task_update(task_slug: str, json_body: dict[str, Any] | None = None, ws_slug: str | None = None) -> dict[str, Any]:
        """Update an oTask task with a caller-provided JSON body; empty bodies are rejected."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = _compact_params(json_body or {})
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Task update body must not be empty")
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_comments_list(
        task_slug: str,
        ws_slug: str | None = None,
        excepit_ids: list[int] | list[str] | str | None = None,
        comment_id: int | str | None = None,
    ) -> dict[str, Any]:
        """List comments for a task. The API field is spelled ``excepit_ids`` in oTask docs."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/get"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = _compact_params({"excepit_ids": excepit_ids, "comment_id": comment_id})
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_comment_add(
        task_slug: str,
        comment: str | None = None,
        ws_slug: str | None = None,
        parent_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Add a text comment to a task. File upload is intentionally not implemented in v1."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/store"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        if _is_missing(comment):
            return _validation_error(method=method, endpoint=endpoint, error="comment must not be empty")
        body = _compact_params({"comment": comment, "parent_id": parent_id})
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_timer_start(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Start the timer on an oTask task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/start-timer"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_timer_stop(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Stop the timer on an oTask task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/stop-timer"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_intervals(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Get time tracking intervals for an oTask task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/get"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_interval_add(
        task_slug: str,
        start_at: str | None = None,
        end_at: str | None = None,
        comment: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Add a manual time interval to an oTask task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = _compact_params({"start_at": start_at, "end_at": end_at, "comment": comment})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_files_list(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """List files attached to an oTask task."""
    
        method = "PUT"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/get"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_file_upload(
        task_slug: str,
        file_path: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Upload a local file to an oTask task."""
    
        import mimetypes
        from pathlib import Path as _Path
    
        method = "PUT"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        local = _Path(file_path)
        if not local.is_file():
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error=f"File not found: {file_path}",
            )
    
        filename = local.name
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        file_bytes = local.read_bytes()
    
        client = _get_client(config)
        try:
            data = client.request(
                method,
                endpoint,
                files={"file": (filename, file_bytes, content_type)},
            )
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_calendar(
        ws_slug: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> dict[str, Any]:
        """Get weekly task calendar for an oTask workspace."""
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/calendar"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"date_from": date_from, "date_to": date_to})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, params=params or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_delete(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Delete an oTask task permanently."""
    
        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_custom_fields_create(
        name: str | None = None,
        type: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a new custom field for tasks.
    
        ``type`` must be one of: text, number, select, multiselect, date, checkbox.
        """
    
        method = "POST"
        config = _config_factory()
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
    
        body = {"name": name, "type": type}
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_custom_field_update(
        field_id: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Update a task custom field's name."""
    
        method = "PUT"
        config = _config_factory()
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
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_custom_field_delete(
        field_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a task custom field permanently."""
    
        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, field_id=field_id)
    
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_custom_field_option_create(
        field_id: int | str,
        value: str | None = None,
        ws_slug: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Create a new option for a select/multiselect custom field."""
    
        method = "POST"
        config = _config_factory()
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
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_custom_field_option_delete(
        field_id: int | str,
        option_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete an option from a select/multiselect custom field."""
    
        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}/options/{option_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, field_id=field_id, option_id=option_id
        )
    
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_tag_create(
        name: str | None = None,
        ws_slug: str | None = None,
        color: str | None = None,
        model_type: str | None = None,
    ) -> dict[str, Any]:
        """Create a new tag in a workspace.
    
        model_type is required by the oTask API. One of:
          "Task", "Project", "CrmDeal", "CrmContact", "CrmCompany", "CrmTask"
        Shorthand forms (e.g. "Task") are auto-expanded to full class paths.
        """
    
        method = "POST"
        config = _config_factory()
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
    
        body = _compact_params({"name": name, "color": color, "model_type": resolved_model})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_tag_update(
        tag_id: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Update a tag's name and/or color."""
    
        method = "PUT"
        config = _config_factory()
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
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_tag_delete(
        tag_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a tag permanently."""
    
        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, tag_id=tag_id)
    
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_duplicate(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Duplicate an existing oTask task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/duplicate"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_move(
        task_slug: str,
        board_column_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Move an oTask task to a different kanban column."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = _compact_params({"board_column_id": board_column_id})
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_archive(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Archive an oTask task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/in-archive"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_set_parent(
        task_slug: str,
        parent_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Set the parent task for an oTask task (create subtask relationship)."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/parent"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = _compact_params({"parent_slug": parent_slug})
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_set_reminder(
        task_slug: str,
        remind_at: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Set a reminder on an oTask task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = _compact_params({"remind_at": remind_at})
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_remove_reminder(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Remove a reminder from an oTask task."""
    
        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_month_calendar(
        month: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get monthly task calendar for an oTask workspace (format: YYYY-MM)."""
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/month-calendar"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"month": month})
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, params=params or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_kanban_list(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List kanban columns/stages for an oTask workspace."""
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/kanbans"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_kanban_tags(ws_slug: str | None = None) -> dict[str, Any]:
        """List tags available on kanban boards in a workspace."""
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/kanbans/tags"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_kanban_tasks(
        ws_slug: str | None = None,
        project_slug: str | None = None,
        board_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch tasks for kanban board view. Requires paid plan (kanbans module)."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/kanbans/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        body = _compact_params({"project_slug": project_slug, "board_slug": board_slug})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_tag_change_position(
        tag_id: int | str,
        position: float | int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Change the position/order of a tag in lists."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/change-position"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, tag_id=tag_id)
    
        body = {"position": position}
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_tasks_export(
        ws_slug: str | None = None,
        project_slug: str | None = None,
        format: str | None = None,
    ) -> dict[str, Any]:
        """Export tasks from a workspace."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/export"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        body = _compact_params({"project_slug": project_slug, "format": format})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_tasks_import_example(ws_slug: str | None = None) -> dict[str, Any]:
        """Download an example CSV for task import."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/example-import"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_columns(ws_slug: str | None = None) -> dict[str, Any]:
        """List task columns (custom board columns) for a workspace."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_column_create(
        name: str | None = None,
        ws_slug: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Create a task board column."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        if _is_missing(name):
            return _validation_error(method=method, endpoint=endpoint, error="Missing required field: name", missing_fields=["name"])
    
        body = _compact_params({"name": name, "color": color})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_column_update(
        task_column_id: int | str,
        ws_slug: str | None = None,
        name: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Update a task board column."""
    
        method = "PUT"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns/{task_column_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_column_id=task_column_id)
    
        body = _compact_params({"name": name, "color": color})
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Update body must not be empty")
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_column_delete(
        task_column_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a task board column."""
    
        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/columns/{task_column_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_column_id=task_column_id)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_checklist_change_status(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Toggle a task checklist item status."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/check/change-status"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_update_recurring(
        task_slug: str,
        ws_slug: str | None = None,
        recurring: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Set up or update recurring settings for a task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-recurring"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        body = _compact_params({"recurring": recurring} if recurring else {})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_disable_recurring(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Disable recurring for a task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/disable-recurring"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_search_within(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Search subtasks/items within a specific task."""
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/search"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_media_download(
        task_slug: str,
        media_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get download info for a media attachment on a task."""
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/media/{media_slug}/download"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug, media_slug=media_slug)
    
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_update_picture(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Update the cover picture for a task."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-picture"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_list_get(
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
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        body = _compact_params({"page": page, "per_page": per_page})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_list_get_more(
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
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get-more"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        body = _compact_params({"page": page, "per_page": per_page})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_list_get_children(
        ws_slug: str | None = None,
        task_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get child subtasks for the raw detailed list-view workflow.

        Intended as a companion to ``otask_task_list_get`` when reconstructing
        list-view trees. For normal retrieval, resolve candidates with
        ``otask_tasks_compact_list`` and then use targeted ``otask_task_get``.
        """
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get-children"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
    
        body = _compact_params({"task_slug": task_slug})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_task_move_calendar(
        task_slug: str,
        ws_slug: str | None = None,
        date: str | None = None,
    ) -> dict[str, Any]:
        """Move a task to a different date on the calendar."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move-calendar"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        body = _compact_params({"date": date})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj)
        and (
            name.startswith("otask_task_")
            or name.startswith("otask_tasks_")
            or name.startswith("otask_kanban_")
            or name.startswith("otask_comment_")
            or name.startswith("otask_comments_")
            or name.startswith("otask_custom_field_")
            or name.startswith("otask_custom_fields_")
            or name.startswith("otask_tag_")
            or name.startswith("otask_task_column_")
            or name.startswith("otask_task_columns")
        )
    }
    return exported
