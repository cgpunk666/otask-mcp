"""Project/board/report-domain MCP tools registration for oTask."""

from __future__ import annotations

import asyncio
from typing import Any

from mcp.server.fastmcp import FastMCP

from ..client import OtaskAPIError
from ..context import ToolContext
from ..server_core import (
    _cached_list_call,
    _compact_collection_response,
    _compact_params,
    _compact_task,
    _do_request,
    _extract_items,
    _extract_task_items,
    _extract_ws_slug_from_endpoint,
    _invalidate_cache_for_domain,
    _is_missing,
    _make_error,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._annotations import _ann
from ._envelopes import (
    attach_create_response_meta,
    extract_board_identity_from_payload,
    extract_boards_from_payload,
    extract_created_task_identity,
    first_present,
    payment_type_id,
)
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit
from ._pagination import paginate_all as _paginate_all
from ._project_helpers import (
    extract_created_project_identity,
    extract_project_member_ids,
    fetch_project_folders,
    normalize_member_ids,
    normalize_optional_id,
    project_followup_needed,
    request_project_patch,
    resolve_project_folder_id,
)
from ._tasks_helpers import link_child_task_to_parent
from .compact_output import apply_compact_output as _apply_compact_output
from .compact_output import compact_api_response as _compact_api_response


def register_projects_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register project/board/report-domain tools on the provided FastMCP instance."""

    # ------------------------------------------------------------------
    # Project/board domain helper functions
    # ------------------------------------------------------------------

    def _compact_column(column: dict[str, Any]) -> dict[str, Any]:
        """Project a board/status column into identifiers needed for task creation."""

        return {
            "id": (
                column.get("id")
                or column.get("task_column_id")
                or column.get("board_column_id")
                or column.get("column_id")
                or column.get("status_id")
            ),
            "slug": (
                column.get("slug")
                or column.get("column_slug")
                or column.get("status_slug")
                or column.get("board_column_slug")
            ),
            "name": (
                column.get("name")
                or column.get("title")
                or column.get("column_name")
                or column.get("status_name")
                or column.get("board_column_name")
            ),
            "position": column.get("position") or column.get("sort") or column.get("order"),
        }

    def _extract_board_columns(board: dict[str, Any]) -> list[dict[str, Any]]:
        """Extract columns/statuses from common board payload shapes."""

        columns: list[dict[str, Any]] = []
        for key in ("columns", "task_columns", "board_columns", "statuses", "task_statuses"):
            value = board.get(key)
            if isinstance(value, list):
                columns.extend(_compact_column(item) for item in value if isinstance(item, dict))
            elif isinstance(value, dict):
                nested_items = _extract_items(
                    value,
                    candidate_keys=(
                        "columns",
                        "task_columns",
                        "board_columns",
                        "statuses",
                        "items",
                        "data",
                    ),
                )
                columns.extend(_compact_column(item) for item in nested_items)
        return columns

    def _compact_board(board: dict[str, Any]) -> dict[str, Any]:
        """Project a raw project board into fields needed for task_create."""

        return {
            "id": board.get("id") or board.get("board_id"),
            "slug": board.get("slug"),
            "name": board.get("name") or board.get("title"),
            "position": board.get("position") or board.get("sort") or board.get("order"),
            "columns": _extract_board_columns(board),
        }

    def _permissive_extract_boards(payload: Any) -> list[dict[str, Any]]:
        """Permissive board extraction from raw API response.

        Handles response shapes that ``extract_boards_from_payload`` may miss:
        ``{"data": {"board": {...}}}``, ``{"boards": {...}}`` (dict),
        or top-level board objects with only ``id``/``slug`` but no ``name``.
        """

        if isinstance(payload, list):
            return [
                item for item in payload if isinstance(item, dict) and item.get("id") is not None
            ]

        if not isinstance(payload, dict):
            return []

        # Try common wrappers
        for key in ("boards", "board", "data"):
            entry = payload.get(key)
            if isinstance(entry, list):
                items = [
                    item for item in entry if isinstance(item, dict) and item.get("id") is not None
                ]
                if items:
                    return items
            elif isinstance(entry, dict):
                # Single board wrapper: {data: {board: {...}}}
                inner = entry.get("board") if isinstance(entry.get("board"), dict) else entry
                if isinstance(inner, dict) and inner.get("id") is not None:
                    return [inner]
                # Try columns wrapper: {data: {id: ..., columns: [...]}}
                if isinstance(inner, dict) and (inner.get("columns") or inner.get("task_columns")):
                    return [inner]

        # Try top-level board identity
        if payload.get("id") is not None and payload.get("columns") is not None:
            return [payload]

        return []

    async def _boards_from_project_sources(
        client: Any,
        config: Any,
        ws_slug: str,
        project_slug: str,
        primary_data: Any | None = None,
    ) -> tuple[list[dict[str, Any]], bool, dict[str, str] | None]:
        """Resolve boards from primary payload, summary, or project tasks."""

        boards = extract_boards_from_payload(primary_data) if primary_data is not None else []
        if boards:
            return boards, False, None

        summary_endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}/summary"
        summary_data, summary_err = await _do_request(client, config, "GET", summary_endpoint)
        if summary_err is None:
            boards = extract_boards_from_payload(summary_data)
            if boards:
                return boards, True, None

        tasks_endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks"
        tasks_data, tasks_err = await _do_request(client, config, "GET", tasks_endpoint)
        if tasks_err is None:
            boards = extract_boards_from_payload(tasks_data)
            if boards:
                return boards, True, None

        # Additional fallback: try boards endpoint with permissive extraction
        boards_endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
        boards_raw, boards_raw_err = await _do_request(client, config, "GET", boards_endpoint)
        if boards_raw_err is None and boards_raw is not None:
            fallback_boards = _permissive_extract_boards(boards_raw)
            if fallback_boards:
                return fallback_boards, True, None

        resolution_errors: dict[str, str] = {}
        if summary_err is not None:
            resolution_errors["summary"] = str(summary_err.get("error", summary_err))
        if tasks_err is not None:
            resolution_errors["tasks"] = str(tasks_err.get("error", tasks_err))
        if boards_raw_err is not None:
            resolution_errors["boards_fallback"] = str(boards_raw_err.get("error", boards_raw_err))
        return [], bool(primary_data is not None), resolution_errors or None

    def _column_identity(compact_task: dict[str, Any]) -> tuple[str, str | None]:
        """Return stable ``(column_key, column_name)`` used for deterministic grouping."""

        column = compact_task.get("column")
        if isinstance(column, dict):
            if column.get("id") is not None:
                return (f"id:{column['id']}", column.get("name"))
            if column.get("name"):
                return (f"name:{column['name']}", column.get("name"))

        column_name = compact_task.get("column_name")
        if isinstance(column_name, str) and column_name.strip():
            return (f"name:{column_name}", column_name)

        status = compact_task.get("status")
        if isinstance(status, dict):
            if status.get("id") is not None:
                return (f"status-id:{status['id']}", status.get("name"))
            if status.get("name"):
                return (f"status-name:{status['name']}", status.get("name"))

        status_name = compact_task.get("status_name")
        if isinstance(status_name, str) and status_name.strip():
            return (f"status-name:{status_name}", status_name)

        return ("unassigned", None)

    # ------------------------------------------------------------------
    # Project/board/report tools
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_projects_list(
        ws_slug: str | None = None,
        status_id: int | str | None = None,
        sort_field: str | None = None,
        sort_type: str | None = None,
        query: str | None = None,
        is_regular: bool | int | str | None = None,
        tag_ids: str | list[int] | list[str] | None = None,
        member_ids: str | list[int] | list[str] | None = None,
        company_ids: str | list[int] | list[str] | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        format: str = "json",
        fields: list[str] | None = None,
        max_items: int | None = None,
        max_pages: int | None = None,
        auto_paginate: bool = False,
        compact: bool = False,
    ) -> dict[str, Any]:
        f"""List projects in a workspace with optional filters.

        {LIST_PAGINATION_DOC}

        Optional optimizations:
        - ``format``: output format — "json" (default), "compact", or "summary".
        - ``fields``: optional list of field names for projection.
        - ``max_items``: cap number of returned items.
        - ``auto_paginate``: fetch multiple pages automatically.
        - ``max_pages``: max pages when auto_paginate is used.

        Note: Results are cached for 120s. Use ``otask_cache_invalidate``
        to force a fresh fetch.
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/panel/projects"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        # --- validate compaction params ---
        from ..tools.compact_output import validate_compact_params

        compact_err = validate_compact_params(
            format=format if format != "json" else None,
            fields=fields,
            max_items=max_items,
            max_pages=max_pages,
        )
        if compact_err is not None:
            return compact_err

        async def _fetch() -> dict[str, Any]:
            base_params = _compact_params(
                {
                    "status_id": status_id,
                    "sort_field": sort_field,
                    "sort_type": sort_type,
                    "query": query,
                    "is_regular": is_regular,
                    "tag_ids": tag_ids,
                    "member_ids": member_ids,
                    "company_ids": company_ids,
                    "page": page,
                    "per_page": per_page,
                }
            )
            client = ctx.get_client(config)

            # --- auto_paginate path ---
            if auto_paginate:
                pag_params = dict(base_params)
                pag_params.pop("per_page", None)
                pag_params.pop("page", None)
                effective_page_size = per_page if isinstance(per_page, int) and per_page > 0 else 50
                effective_max_pages = (
                    max_pages if isinstance(max_pages, int) and max_pages > 0 else 20
                )

                pag_result, pag_err = await _paginate_all(
                    _do_request,
                    client,
                    config,
                    method,
                    endpoint,
                    params=pag_params,
                    page_size=effective_page_size,
                    max_pages=effective_max_pages,
                    data_key="data",
                    ws_slug=_extract_ws_slug_from_endpoint(endpoint),
                )
                if pag_err is not None:
                    return pag_err

                all_items = pag_result.get("items", []) if pag_result else []
                compact_data = {
                    "count": len(all_items),
                    "items": all_items,
                }
                result = _normalize_success(method=method, endpoint=endpoint, data=compact_data)
                result["_meta"] = {
                    "pagination": {
                        "pages_fetched": pag_result.get("pages_fetched", 0) if pag_result else 0,
                        "total": pag_result.get("total") if pag_result else None,
                        "truncated": pag_result.get("truncated", False) if pag_result else False,
                    },
                }
                result["params"] = _compact_params(
                    {**base_params, "page": page, "auto_paginate": True}
                )
                result = _apply_compact_output(
                    result, format=format, fields=fields, max_items=max_items
                )
                if compact:
                    result = dict(result)
                    result["data"] = _compact_api_response(result.get("data"))
                    result["compact"] = True
                return result

            # --- single-page path ---
            data, err = await _do_request(
                client,
                config,
                method,
                endpoint,
                params=base_params,
                ws_slug=_extract_ws_slug_from_endpoint(endpoint),
            )
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result = _apply_compact_output(result, format=format, fields=fields, max_items=max_items)
            if compact:
                result = dict(result)
                result["data"] = _compact_api_response(result.get("data"))
                result["compact"] = True
            return result

        return await _cached_list_call(
            "otask_projects_list",
            resolved_ws,
            _compact_params(
                {
                    "status_id": status_id,
                    "sort_field": sort_field,
                    "sort_type": sort_type,
                    "query": query,
                    "page": page,
                    "per_page": per_page,
                    "auto_paginate": auto_paginate,
                    "format": format,
                    "compact": compact,
                }
            ),
            _fetch,
        )

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_get(project_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Fetch an oTask project summary by slug."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/summary"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_boards_list(
        project_slug: str,
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List boards for a project using the catalog-backed read-only endpoint.

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)
        params = _compact_params({"page": page, "per_page": per_page})
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, params=params or None)
        primary_data = None if err is not None else data
        boards, used_fallback, resolution_errors = await _boards_from_project_sources(
            client,
            config,
            resolved_ws,
            project_slug,
            primary_data=primary_data,
        )
        if err is not None and not boards:
            return err

        result = _normalize_success(method=method, endpoint=endpoint, data={"boards": boards})
        if used_fallback or err is not None:
            result["fallback"] = True
        if resolution_errors:
            result.setdefault("_meta", {})["board_resolution"] = resolution_errors
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_boards_compact_list(
        project_slug: str,
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        include_raw: bool = False,
    ) -> dict[str, Any]:
        f"""List project boards and compact any embedded columns/statuses.

        {LIST_PAGINATION_DOC}

        Use this before ``otask_task_create`` to discover ``board_id`` and, when
        present in the boards payload, ``board_column_id`` without enabling raw
        requests.
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)
        params = _compact_params({"page": page, "per_page": per_page})
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, params=params or None)
        primary_data = None if err is not None else data
        boards, used_fallback, resolution_errors = await _boards_from_project_sources(
            client,
            config,
            resolved_ws,
            project_slug,
            primary_data=primary_data,
        )
        if err is not None and not boards:
            return err

        items = [_compact_board(board) for board in boards]
        result = _compact_collection_response(
            method=method,
            endpoint=endpoint,
            data=data if data is not None else {"boards": boards},
            items=items,
            include_raw=include_raw,
        )
        if used_fallback or err is not None:
            result["fallback"] = True
        if resolution_errors:
            result.setdefault("_meta", {})["board_resolution"] = resolution_errors
        return result

    def _compact_board_column_with_board(
        column: dict[str, Any],
        board: dict[str, Any],
    ) -> dict[str, Any]:
        """Project a column with parent board identifiers for status resolution."""

        compact = _compact_column(column)
        compact["board_id"] = board.get("id") or board.get("board_id")
        compact["board_slug"] = board.get("slug")
        compact["board_name"] = board.get("name") or board.get("title")
        column_type = column.get("type") or column.get("column_type") or column.get("status_type")
        if column_type is not None:
            compact["type"] = column_type
        return compact

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_board_columns_list(
        project_slug: str,
        board_slug: str | None = None,
        ws_slug: str | None = None,
        include_raw: bool = False,
    ) -> dict[str, Any]:
        """List kanban board columns for a project.

        Fetches project boards and returns flattened column definitions with
        board context. Use before ``otask_task_create``, ``otask_task_move``, or
        ``otask_task_patch`` when you need ``board_column_id`` or status
        shorthand resolution.

        Optionally filter to one board via ``board_slug``.
        """

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        primary_data = None if err is not None else data
        boards, used_fallback, resolution_errors = await _boards_from_project_sources(
            client,
            config,
            resolved_ws,
            project_slug,
            primary_data=primary_data,
        )
        if err is not None and not boards:
            return err

        if board_slug is not None and not _is_missing(board_slug):
            boards = [
                board
                for board in boards
                if str(board.get("slug") or "") == str(board_slug)
                or str(board.get("id") or board.get("board_id") or "") == str(board_slug)
            ]

        items: list[dict[str, Any]] = []
        for board in boards:
            for column in _extract_board_columns(board):
                items.append(_compact_board_column_with_board(column, board))

        result = _compact_collection_response(
            method=method,
            endpoint=endpoint,
            data=data if data is not None else {"boards": boards},
            items=items,
            include_raw=include_raw,
        )
        if used_fallback or err is not None:
            result["fallback"] = True
        if resolution_errors:
            result.setdefault("_meta", {})["board_resolution"] = resolution_errors
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_board_tasks_list(
        project_slug: str,
        board_slug: str,
        ws_slug: str | None = None,
        performer: int | str | None = None,
        strict_performer: bool = False,
        include_raw: bool = False,
    ) -> dict[str, Any]:
        """List tasks for a project board using the catalog-backed endpoint.

        By default returns raw payload (backward compatible). When ``performer`` is
        provided, adds compact ``items`` projection and optional strict assignee
        filtering.
        """

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, project_slug=project_slug, board_slug=board_slug
        )
        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err

        # Keep original behavior unless compact filtering is requested.
        if performer is None and not include_raw and not strict_performer:
            return _normalize_success(method=method, endpoint=endpoint, data=data)

        requested_performer_id = str(performer) if performer is not None else None
        board_tasks = _extract_task_items(data)
        compact_items: list[dict[str, Any]] = []
        for task in board_tasks:
            compact = _compact_task(task)
            if strict_performer and requested_performer_id is not None:
                performer_ids = {
                    str(item.get("id"))
                    for item in (compact.get("performers") or [])
                    if isinstance(item, dict) and item.get("id") is not None
                }
                if requested_performer_id not in performer_ids:
                    continue
            compact_items.append(compact)

        payload: dict[str, Any] = {
            "count": len(compact_items),
            "items": compact_items,
        }
        if include_raw:
            payload["raw"] = data
        result = _normalize_success(method=method, endpoint=endpoint, data=payload)
        result["filters"] = _compact_params(
            {"performer": performer, "strict_performer": strict_performer}
        )
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_board_snapshot(
        project: str | None = None,
        board: str | None = None,
        project_slug: str | None = None,
        board_slug: str | None = None,
        performer: int | str | None = None,
        strict_performer: bool = False,
        group_by_column: bool = True,
        max_items: int | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Return a compact one-call board snapshot, optionally grouped by column."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        project = first_present(project, project_slug)
        board = first_present(board, board_slug)
        if _is_missing(project):
            return _validation_error(
                method=method,
                endpoint=endpoint_template,
                error="Missing required field(s): project",
                missing_fields=["project"],
            )
        if _is_missing(board):
            return _validation_error(
                method=method,
                endpoint=endpoint_template,
                error="Missing required field(s): board",
                missing_fields=["board"],
            )
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, project_slug=project, board_slug=board
        )

        if max_items is not None and max_items <= 0:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="max_items must be a positive integer when provided",
                invalid_fields=["max_items"],
            )

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err

        requested_performer_id = str(performer) if performer is not None else None
        compact_items: list[dict[str, Any]] = []
        for task in _extract_task_items(data):
            compact = _compact_task(task)
            if strict_performer and requested_performer_id is not None:
                performer_ids = {
                    str(item.get("id"))
                    for item in (compact.get("performers") or [])
                    if isinstance(item, dict) and item.get("id") is not None
                }
                if requested_performer_id not in performer_ids:
                    continue
            compact_items.append(compact)

        compact_items.sort(
            key=lambda item: (
                str(item.get("column_name") or ""),
                str(item.get("slug") or ""),
                str(item.get("id") or ""),
            )
        )

        total_before_limit = len(compact_items)
        truncated = False
        if max_items is not None and total_before_limit > max_items:
            compact_items = compact_items[:max_items]
            truncated = True

        payload: dict[str, Any] = {
            "project": project,
            "board": board,
            "count": len(compact_items),
            "total_before_limit": total_before_limit,
            "truncated": truncated,
            "max_items": max_items,
            "filters": _compact_params(
                {
                    "performer": performer,
                    "strict_performer": strict_performer,
                    "group_by_column": group_by_column,
                }
            ),
        }

        if group_by_column:
            grouped: dict[str, dict[str, Any]] = {}
            order: list[str] = []
            for item in compact_items:
                column_key, column_name = _column_identity(item)
                bucket = grouped.get(column_key)
                if bucket is None:
                    bucket = {
                        "column_key": column_key,
                        "column_name": column_name,
                        "count": 0,
                        "items": [],
                    }
                    grouped[column_key] = bucket
                    order.append(column_key)
                bucket["items"].append(item)
                bucket["count"] += 1
            payload["columns"] = [grouped[key] for key in order]
        else:
            payload["items"] = compact_items

        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_report_members(
        date_from: str | None = None,
        date_to: str | None = None,
        member_ids: list[int | str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Generate a report by members for a given date range."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/reports/members"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params(
            {
                "date_from": date_from,
                "date_to": date_to,
                "member_ids": member_ids,
            }
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_report_projects(
        date_from: str | None = None,
        date_to: str | None = None,
        project_ids: list[int | str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Generate a report by projects for a given date range."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/reports/projects"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params(
            {
                "date_from": date_from,
                "date_to": date_to,
                "project_ids": project_ids,
            }
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_report_tasks(
        date_from: str | None = None,
        date_to: str | None = None,
        project_ids: list[int | str] | None = None,
        member_ids: list[int | str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Generate a report by tasks for a given date range."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/reports/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params(
            {
                "date_from": date_from,
                "date_to": date_to,
                "project_ids": project_ids,
                "member_ids": member_ids,
            }
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_report_subtasks(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Generate a subtask report for a specific task."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/reports/tasks/{task_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json={}, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ---------------------------------------------------------------------------
    # Project CRUD tools
    # ---------------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_folders_list(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List project sidebar folders in a workspace (for folder_id / folder_name resolution)."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/folders"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        client = ctx.get_client(config)
        folders, source_endpoint = await fetch_project_folders(client, resolved_ws)
        payload: dict[str, Any] = {
            "folders": [
                {
                    "id": folder.get("id"),
                    "name": folder.get("name") or folder.get("title"),
                    "position": folder.get("position"),
                }
                for folder in folders
            ],
            "count": len(folders),
        }
        if source_endpoint:
            payload["source_endpoint"] = source_endpoint
        else:
            payload["hint"] = (
                "No project folders endpoint returned data. Pass folder_id explicitly "
                "or confirm the folder id in the oTask UI."
            )
        return _normalize_success(
            method=method,
            endpoint=source_endpoint or endpoint_template.format(ws_slug=resolved_ws),
            data=payload,
        )

    @mcp_server.tool(annotations=_ann())
    async def otask_project_folder_create(
        name: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a sidebar project folder in a workspace.

        Tries multiple endpoint variants in order; returns ``ok: true`` with
        ``folder`` on success, or ``ok: false`` with ``error`` if all fail.
        """
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint="/api/v1/ws/{ws_slug}/folders")

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=f"/api/v1/ws/{resolved_ws}/folders",
                error="Missing required field: name",
                missing_fields=["name"],
            )

        client = ctx.get_client(config)
        attempts = (
            (f"/api/v1/ws/{resolved_ws}/folders", {"name": name}),
            (f"/api/v1/ws/{resolved_ws}/project-folders", {"name": name}),
            (f"/api/v1/ws/{resolved_ws}/folders/create", {"name": name}),
        )

        last_error: dict[str, Any] | None = None

        for endpoint, body in attempts:
            try:
                data = await client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                last_error = _normalize_error(exc, method=method, endpoint=endpoint)
                continue

            folder_info: dict[str, Any] | None = None
            if isinstance(data, dict):
                # Extract folder identity from heterogeneous responses
                for candidate_key in ("folder", "project_folder", "data", "item"):
                    candidate = data.get(candidate_key)
                    if isinstance(candidate, dict) and (
                        candidate.get("id") or candidate.get("name")
                    ):
                        folder_info = {
                            "id": candidate.get("id"),
                            "name": candidate.get("name") or candidate.get("title"),
                            "slug": candidate.get("slug"),
                        }
                        break
                if folder_info is None:
                    # The response itself might be the folder
                    if data.get("id") or data.get("name"):
                        folder_info = {
                            "id": data.get("id"),
                            "name": data.get("name") or data.get("title"),
                            "slug": data.get("slug"),
                        }

            if folder_info is None:
                last_error = _make_error(
                    "unrecognized_folder_response",
                    status_code=None,
                    detail={"endpoint": endpoint, "raw": data},
                )
                continue

            return _normalize_success(
                method=method,
                endpoint=endpoint,
                data={"ok": True, "folder": folder_info},
            )

        if last_error is not None:
            return last_error
        return _make_error(
            "folder_create_failed",
            status_code=None,
            detail={
                "hint": "No endpoint succeeded; folder may already exist or API may be unavailable"
            },
        )

    @mcp_server.tool(annotations=_ann())
    async def otask_project_bootstrap(
        ws_slug: str,
        project_name: str,
        project_description: str | None = None,
        project_end_at: str | None = None,
        folder_name: str | None = None,
        member_ids: list[int] | list[str] | None = None,
        tasks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Create a project, folder, tasks, and subtasks in a single orchestrated call.

        Reduces ~20-25 separate MCP calls to 1-2 by handling folder resolution,
        project creation, parallel parent-task creation, and sequential subtask
        creation internally.

        ``tasks`` list format::

            {
                "name": "Task name",
                "description": "<p>...</p>",
                "priority_id": 4,
                "end_at": "2026-06-17",
                "performers": [10117, 11431],
                "subtasks": [
                    {"name": "Sub 1", "end_at": "2026-06-13", "performers": [10977]},
                    ...
                ]
            }

        Each subtask in the response includes ``parent_linked`` (bool). Only linked
        subtasks increment ``stats.subtasks_created``.
        """
        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint="/api/v1/ws/{ws_slug}/projects/create")

        if _is_missing(project_name):
            return _validation_error(
                method=method,
                endpoint=f"/api/v1/ws/{resolved_ws}/projects/create",
                error="Missing required field: project_name",
                missing_fields=["project_name"],
            )

        client = ctx.get_client(config)
        normalized_member_ids = normalize_member_ids(member_ids)
        stats: dict[str, Any] = {
            "project_created": False,
            "folder_created": False,
            "folder_used": False,
            "tasks_created": 0,
            "subtasks_created": 0,
            "subtasks_unlinked": 0,
            "errors": 0,
        }
        errors: list[dict[str, Any]] = []

        # ---- 1. Resolve or create folder ----
        resolved_folder_id: int | str | None = None
        folder_result: dict[str, Any] | None = None

        if folder_name is not None and not _is_missing(folder_name):
            try:
                folders, _source = await fetch_project_folders(client, resolved_ws)
            except Exception:
                folders = []
            match = None
            for folder in folders:
                fname = folder.get("name") or folder.get("title")
                if (
                    isinstance(fname, str)
                    and fname.strip().casefold() == str(folder_name).strip().casefold()
                ):
                    match = folder
                    break
            if match is not None:
                resolved_folder_id = normalize_optional_id(match.get("id"))
                folder_result = {
                    "id": match.get("id"),
                    "name": match.get("name") or match.get("title"),
                }
                stats["folder_used"] = True
            else:
                # Try to create
                create_attempts = (
                    (f"/api/v1/ws/{resolved_ws}/folders", {"name": folder_name}),
                    (f"/api/v1/ws/{resolved_ws}/project-folders", {"name": folder_name}),
                    (f"/api/v1/ws/{resolved_ws}/folders/create", {"name": folder_name}),
                )
                for f_endpoint, f_body in create_attempts:
                    try:
                        f_data = await client.request("POST", f_endpoint, json=f_body)
                    except OtaskAPIError:
                        continue
                    if isinstance(f_data, dict):
                        for ck in ("folder", "project_folder", "data", "item"):
                            candidate = f_data.get(ck)
                            if isinstance(candidate, dict) and (
                                candidate.get("id") or candidate.get("name")
                            ):
                                resolved_folder_id = normalize_optional_id(candidate.get("id"))
                                folder_result = {
                                    "id": candidate.get("id"),
                                    "name": candidate.get("name") or candidate.get("title"),
                                }
                                stats["folder_created"] = True
                                break
                        if resolved_folder_id is not None:
                            break
                        if f_data.get("id") or f_data.get("name"):
                            resolved_folder_id = normalize_optional_id(f_data.get("id"))
                            folder_result = {
                                "id": f_data.get("id"),
                                "name": f_data.get("name") or f_data.get("title"),
                            }
                            stats["folder_created"] = True
                            break
                # Proceed without folder if creation failed

        # ---- 2. Create project ----
        create_body = _compact_params(
            {
                "name": project_name,
                "description": project_description,
                "end_at": project_end_at,
                "member_ids": normalized_member_ids,
                "folder_id": resolved_folder_id,
            }
        )

        endpoint = f"/api/v1/ws/{resolved_ws}/projects/create"
        try:
            project_data = await client.request(method, endpoint, json=create_body)
        except OtaskAPIError as exc:
            if exc.status_code == 500:
                retry_body = _compact_params(
                    {"name": project_name, "description": project_description}
                )
                try:
                    project_data = await client.request(method, endpoint, json=retry_body)
                except OtaskAPIError as retry_exc:
                    return _normalize_error(retry_exc, method=method, endpoint=endpoint)
            else:
                return _normalize_error(exc, method=method, endpoint=endpoint)

        project_slug, project_id = extract_created_project_identity(project_data)
        if project_id is None and isinstance(project_data, dict):
            project_id = project_data.get("id")
        if project_slug is None and isinstance(project_data, dict):
            project_slug = project_data.get("slug")
        stats["project_created"] = True

        # ---- 3. Create parent tasks in parallel ----
        task_list: list[dict[str, Any]] = tasks or []
        parent_results: list[dict[str, Any] | None] = [None] * len(task_list)
        semaphore = asyncio.Semaphore(5)

        async def _create_parent(index: int, task_def: dict[str, Any]) -> None:
            async with semaphore:
                t_name = task_def.get("name")
                if _is_missing(t_name):
                    errors.append(
                        {"index": index, "error": "task name missing", "task_def": task_def}
                    )
                    stats["errors"] += 1
                    return
                t_body = _compact_params(
                    {
                        "name": t_name,
                        "project_id": project_id,
                        "priority_id": task_def.get("priority_id"),
                        "end_at": task_def.get("end_at"),
                        "description": task_def.get("description"),
                        "performers": task_def.get("performers"),
                    }
                )
                t_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/create"
                try:
                    t_data = await client.request("POST", t_endpoint, json=t_body)
                except OtaskAPIError as t_exc:
                    errors.append(
                        {
                            "index": index,
                            "task_name": t_name,
                            "error": str(t_exc),
                            "status_code": getattr(t_exc, "status_code", None),
                        }
                    )
                    stats["errors"] += 1
                    return

                t_slug, t_id = extract_created_task_identity(t_data)

                parent_results[index] = {
                    "id": t_id,
                    "slug": t_slug,
                    "name": t_name,
                    "priority_id": task_def.get("priority_id"),
                    "end_at": task_def.get("end_at"),
                    "performers": task_def.get("performers"),
                    "subtasks": [],
                }

        await asyncio.gather(*[_create_parent(i, td) for i, td in enumerate(task_list)])
        stats["tasks_created"] = sum(1 for r in parent_results if r is not None)

        # ---- 4. Create subtasks sequentially per parent, concurrently across parents ----

        async def _create_subtasks(
            parent_index: int,
            parent_record: dict[str, Any],
            subtask_defs: list[dict[str, Any]],
        ) -> None:
            parent_id = parent_record.get("id")
            if parent_id is None:
                for sd in subtask_defs:
                    errors.append(
                        {
                            "parent_index": parent_index,
                            "parent_name": parent_record.get("name"),
                            "subtask_name": sd.get("name"),
                            "error": "Parent task has no id; cannot set parent",
                        }
                    )
                    stats["errors"] += 1
                return

            for sd in subtask_defs:
                sub_name = sd.get("name")
                if _is_missing(sub_name):
                    errors.append(
                        {
                            "parent_index": parent_index,
                            "error": "subtask name missing",
                            "subtask_def": sd,
                        }
                    )
                    stats["errors"] += 1
                    continue

                sub_body = _compact_params(
                    {
                        "name": sub_name,
                        "project_id": project_id,
                        "priority_id": sd.get("priority_id"),
                        "end_at": sd.get("end_at"),
                        "description": sd.get("description"),
                        "performers": sd.get("performers"),
                    }
                )
                sub_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/create"
                try:
                    sub_data = await client.request("POST", sub_endpoint, json=sub_body)
                except OtaskAPIError as sub_exc:
                    errors.append(
                        {
                            "parent_index": parent_index,
                            "parent_name": parent_record.get("name"),
                            "subtask_name": sub_name,
                            "error": str(sub_exc),
                            "status_code": getattr(sub_exc, "status_code", None),
                        }
                    )
                    stats["errors"] += 1
                    continue

                child_slug, child_id = extract_created_task_identity(sub_data)

                if child_slug is None:
                    errors.append(
                        {
                            "parent_index": parent_index,
                            "parent_name": parent_record.get("name"),
                            "subtask_name": sub_name,
                            "error": "Subtask created but no slug returned; cannot link to parent",
                            "child_id": child_id,
                        }
                    )
                    stats["errors"] += 1
                    stats["subtasks_unlinked"] += 1
                    continue

                parent_linked = False
                link_error: str | None = None
                try:
                    await link_child_task_to_parent(
                        client,
                        ws_slug=resolved_ws,
                        child_slug=child_slug,
                        parent_id=parent_id,
                    )
                    parent_linked = True
                except OtaskAPIError as p_exc:
                    link_error = str(p_exc)
                    errors.append(
                        {
                            "parent_index": parent_index,
                            "parent_name": parent_record.get("name"),
                            "subtask_name": sub_name,
                            "error": f"Failed to link subtask to parent: {p_exc}",
                            "status_code": getattr(p_exc, "status_code", None),
                        }
                    )
                    stats["errors"] += 1

                child_record: dict[str, Any] = {
                    "id": child_id,
                    "slug": child_slug,
                    "name": sub_name,
                    "priority_id": sd.get("priority_id"),
                    "end_at": sd.get("end_at"),
                    "performers": sd.get("performers"),
                    "parent_linked": parent_linked,
                }
                if link_error is not None:
                    child_record["link_error"] = link_error

                parent_record["subtasks"].append(child_record)
                if parent_linked:
                    stats["subtasks_created"] += 1
                else:
                    stats["subtasks_unlinked"] += 1

        subtask_coros: list = []
        for i, record in enumerate(parent_results):
            if record is None:
                continue
            sub_defs = task_list[i].get("subtasks", []) if i < len(task_list) else []
            if not isinstance(sub_defs, list) or not sub_defs:
                continue
            subtask_coros.append(_create_subtasks(i, record, sub_defs))

        if subtask_coros:
            await asyncio.gather(*subtask_coros)

        # ---- 5. Build response ----
        project_info: dict[str, Any] = {
            "id": project_id,
            "slug": project_slug,
            "name": project_name,
        }
        extra: dict[str, Any] = {}
        if folder_result is not None:
            extra["folder"] = folder_result

        if stats["tasks_created"] == 0 and stats["errors"] == 0 and task_list:
            extra["hint"] = (
                "No tasks were created. The tasks parameter was provided but all "
                "creation attempts may have failed silently. Check the errors array."
            )
        elif stats["tasks_created"] == 0 and not task_list:
            extra["hint"] = (
                "No tasks were created because no tasks were provided. "
                "Pass tasks=[{\"name\":\"...\",\"subtasks\":[...]}] to create tasks "
                "in the same call. Use otask_task_create separately for manual control."
            )

        return _normalize_success(
            method=method,
            endpoint=endpoint,
            data={
                "ok": True,
                "project": project_info,
                "tasks": [r for r in parent_results if r is not None],
                "stats": stats,
                "errors": errors,
                **extra,
            },
        )

    async def _apply_project_followup_patch(
        client: Any,
        resolved_ws: str,
        create_payload: Any,
        *,
        folder_id: int | str | None,
        member_ids: list[int | str] | None,
        end_at: str | None,
        company_id: int | str | None,
        create_body: dict[str, Any],
        omitted_on_fallback: set[str] | None = None,
    ) -> dict[str, Any] | None:
        slug, _project_id = extract_created_project_identity(create_payload)
        if not slug:
            return None

        present_member_ids = extract_project_member_ids(create_payload)
        needs_member_sync = bool(
            member_ids and not all(member_id in present_member_ids for member_id in member_ids)
        )
        response_folder_id = (
            create_payload.get("folder_id") if isinstance(create_payload, dict) else None
        )
        followup_body = project_followup_needed(
            folder_id=folder_id,
            member_ids=member_ids if needs_member_sync else None,
            end_at=end_at,
            company_id=company_id,
            create_body=create_body,
            omitted_on_fallback=omitted_on_fallback,
        )
        if (
            folder_id is not None
            and response_folder_id not in (None, 0)
            and normalize_optional_id(folder_id) == normalize_optional_id(response_folder_id)
        ):
            followup_body.pop("folder_id", None)
        if not followup_body:
            return None

        try:
            patch_data, patch_method, patch_endpoint = await request_project_patch(
                client,
                resolved_ws,
                slug,
                followup_body,
            )
            return {
                "ok": True,
                "method": patch_method,
                "endpoint": patch_endpoint,
                "body": followup_body,
                "data": patch_data,
            }
        except OtaskAPIError as patch_exc:
            return _normalize_error(
                patch_exc,
                method="PATCH",
                endpoint=f"/api/v1/ws/{resolved_ws}/projects/{slug}",
            )

    async def _fetch_and_attach_project_board(
        client: Any,
        resolved_ws: str,
        data: Any,
        result: dict[str, Any],
    ) -> None:
        """Fetch the auto-created board for a new project and attach to ``_meta``.

        Project ``create`` responses do not include board info. This best-effort
        follow-up calls ``GET /projects/{slug}/boards`` and attaches the first board
        to ``result["_meta"]["board"]``.
        """
        project_slug, __ = extract_created_project_identity(data)
        if not project_slug:
            return
        try:
            board_data = await client.request(
                "GET",
                f"/api/v1/ws/{resolved_ws}/projects/{project_slug}/boards",
            )
        except OtaskAPIError:
            return
        board = extract_board_identity_from_payload(board_data)
        if board is not None:
            result.setdefault("_meta", {})["board"] = board

    @mcp_server.tool(annotations=_ann())
    async def otask_project_create(
        name: str | None = None,
        description: str | None = None,
        status_id: int | str | None = None,
        member_ids: list[int] | list[str] | None = None,
        board_id: int | str | None = None,
        folder_id: int | str | None = None,
        folder_name: str | None = None,
        end_at: str | None = None,
        company_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a new oTask project in a workspace.

        Optional ``folder_id`` or ``folder_name`` place the project in a sidebar
        folder. ``member_ids`` are user ids from ``otask_members_list``. If the
        create response omits members or folder, a follow-up project patch runs.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required project create field(s): name",
                missing_fields=["name"],
            )

        client = ctx.get_client(config)
        normalized_status_id = normalize_optional_id(status_id)
        normalized_board_id = normalize_optional_id(board_id)
        normalized_member_ids = normalize_member_ids(member_ids)
        normalized_company_id = normalize_optional_id(company_id)

        resolved_folder_id, folder_err = await resolve_project_folder_id(
            client,
            resolved_ws,
            folder_id=folder_id,
            folder_name=folder_name,
        )
        if folder_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint, error=folder_err, field="folder_name"
            )

        body = _compact_params(
            {
                "name": name,
                "description": description,
                "status_id": normalized_status_id,
                "member_ids": normalized_member_ids,
                "board_id": normalized_board_id,
                "folder_id": resolved_folder_id,
                "end_at": end_at,
                "company_id": normalized_company_id,
            }
        )

        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            if exc.status_code == 500:
                retry_body = _compact_params({"name": name, "description": description})
                if retry_body != body:
                    omitted_on_fallback = {key for key in body if key not in retry_body}
                    try:
                        data = await client.request(method, endpoint, json=retry_body)
                        result = _normalize_success(method=method, endpoint=endpoint, data=data)
                        result["fallback"] = True
                        result["fallback_reason"] = "project_create_optional_fields_retry"
                        if omitted_on_fallback:
                            result.setdefault("_meta", {})["omitted_on_fallback"] = sorted(
                                omitted_on_fallback
                            )
                        followup = await _apply_project_followup_patch(
                            client,
                            resolved_ws,
                            data,
                            folder_id=resolved_folder_id,
                            member_ids=normalized_member_ids,
                            end_at=end_at,
                            company_id=normalized_company_id,
                            create_body=retry_body,
                            omitted_on_fallback=omitted_on_fallback,
                        )
                        if followup is not None:
                            result["followup_patch"] = followup
                            if followup.get("ok") and followup.get("data") is not None:
                                data = followup["data"]
                                result["data"] = data
                        attach_create_response_meta(
                            result,
                            data,
                            project_identity=extract_created_project_identity(data),
                        )
                        await _fetch_and_attach_project_board(client, resolved_ws, data, result)
                        await _invalidate_cache_for_domain("project")
                        return result
                    except OtaskAPIError as retry_exc:
                        exc = retry_exc

                err = _normalize_error(exc, method=method, endpoint=endpoint)
                err["hint"] = (
                    "oTask API returned 500 on project create. This may be an upstream "
                    "regression (issue #17). Retry later or use an existing project."
                )
                err["upstream"] = True
                return err
            return _normalize_error(exc, method=method, endpoint=endpoint)

        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        followup = await _apply_project_followup_patch(
            client,
            resolved_ws,
            data,
            folder_id=resolved_folder_id,
            member_ids=normalized_member_ids,
            end_at=end_at,
            company_id=normalized_company_id,
            create_body=body,
        )
        if followup is not None:
            result["followup_patch"] = followup
            if followup.get("ok") and followup.get("data") is not None:
                data = followup["data"]
                result["data"] = data
        # Attach project identity BEFORE board fetch — board 404 must not swallow id/slug.
        attach_create_response_meta(
            result,
            data,
            project_identity=extract_created_project_identity(data),
        )
        await _fetch_and_attach_project_board(client, resolved_ws, data, result)
        await _invalidate_cache_for_domain("project")
        return result

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_project_patch(
        project_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        description: str | None = None,
        status_id: int | str | None = None,
        member_ids: list[int] | list[str] | None = None,
        folder_id: int | str | None = None,
        folder_name: str | None = None,
        end_at: str | None = None,
        company_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Partially update a project (folder, members, deadlines, metadata)."""

        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        client = ctx.get_client(config)
        resolved_folder_id, folder_err = await resolve_project_folder_id(
            client,
            resolved_ws,
            folder_id=folder_id,
            folder_name=folder_name,
        )
        if folder_err is not None:
            return _validation_error(
                method=method, endpoint=endpoint, error=folder_err, field="folder_name"
            )

        body = _compact_params(
            {
                "name": name,
                "description": description,
                "status_id": normalize_optional_id(status_id),
                "member_ids": normalize_member_ids(member_ids),
                "folder_id": resolved_folder_id,
                "end_at": end_at,
                "company_id": normalize_optional_id(company_id),
            }
        )
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Project patch body must not be empty",
            )

        try:
            data, used_method, used_endpoint = await request_project_patch(
                client,
                resolved_ws,
                project_slug,
                body,
            )
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=used_method, endpoint=used_endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_project_update(
        project_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Update an oTask project's name and/or description."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        body = _compact_params(
            {
                "name": name,
                "description": description,
            }
        )
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Project update body must not be empty",
            )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_project_close(
        project_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Close an oTask project."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/close"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json={}, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_project_delete(
        project_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete an oTask project permanently."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json={}, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        await _invalidate_cache_for_domain("project")
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_statistics(
        project_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch statistics for an oTask project."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/statistics"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_tasks(
        project_slug: str,
        ws_slug: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        """List tasks belonging to an oTask project."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        params = _compact_params(
            {
                "page": page,
                "per_page": per_page,
            }
        )
        client = ctx.get_client(config)
        data, err = await _do_request(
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_summary(
        project_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a summary of an oTask project."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/summary"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_project_update_tags(
        project_slug: str,
        ws_slug: str | None = None,
        tag_ids: list[int] | list[str] | None = None,
    ) -> dict[str, Any]:
        """Update tags on an oTask project."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-tags"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        body = _compact_params(
            {
                "tag_ids": tag_ids,
            }
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            if err.get("status_code") == 404:
                err["error_code"] = "endpoint_not_found"
                err["hint"] = (
                    "POST /projects/{slug}/update-tags returns 404 on many workspaces — the upstream "
                    "route appears unavailable. Attach tags via otask_task_patch(tags=…) on tasks instead."
                )
                err["_meta"] = {
                    "upstream_route": "unavailable",
                    "tool_status": "deprecated",
                    "alternative": "otask_task_patch",
                }
                return err
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_board_create(
        project_slug: str,
        name: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a new board in an oTask project."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required board create field(s): name",
                missing_fields=["name"],
            )

        body = _compact_params(
            {
                "name": name,
            }
        )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_board_update(
        project_slug: str,
        board_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Update an oTask board's name."""

        method = "PATCH"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, project_slug=project_slug, board_slug=board_slug
        )

        body = _compact_params(
            {
                "name": name,
            }
        )
        if not body:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Board update body must not be empty",
            )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_board_delete(
        project_slug: str,
        board_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete an oTask board permanently."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, project_slug=project_slug, board_slug=board_slug
        )

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_board_tasks(
        project_slug: str,
        board_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List tasks on an oTask board."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, project_slug=project_slug, board_slug=board_slug
        )

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ---------------------------------------------------------------------------
    # Tags CRUD
    # ---------------------------------------------------------------------------

    # ---------------------------------------------------------------------------
    # Task meta-operation tools
    # ---------------------------------------------------------------------------

    # ---------------------------------------------------------------------------
    # Import / Export
    # ---------------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_projects_export(
        ws_slug: str | None = None,
        format: str | None = None,
    ) -> dict[str, Any]:
        """Export projects from a workspace."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/export"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body = _compact_params({"format": format})
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body or None, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_projects_import_example(ws_slug: str | None = None) -> dict[str, Any]:
        """Download an example CSV for project import."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/example-import"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    # ---------------------------------------------------------------------------
    # Project Notes, Media, Applications, Payments
    # ---------------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_notes(
        project_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List notes attached to a project."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err

        # Flatten nested data.data structure if present
        if isinstance(data, dict) and "data" in data and isinstance(data["data"], dict):
            inner = data["data"]
            if "notes" in inner and isinstance(inner["notes"], list):
                data = inner["notes"]
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_project_note_create(
        project_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        text: str | None = None,
    ) -> dict[str, Any]:
        """Create a note in a project."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        if _is_missing(name) or (isinstance(name, str) and not name.strip()):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Note name must not be empty",
                missing_fields=["name"],
            )
        body = _compact_params({"name": name, "text": text})
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body or None, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_project_note_update(
        project_slug: str,
        note_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        text: str | None = None,
    ) -> dict[str, Any]:
        """Update a project note."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, project_slug=project_slug, note_slug=note_slug
        )

        body = _compact_params({"name": name, "text": text})
        if not body:
            return _validation_error(
                method=method, endpoint=endpoint, error="Update body must not be empty"
            )

        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_project_note_delete(
        project_slug: str,
        note_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a project note."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, project_slug=project_slug, note_slug=note_slug
        )

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_media(
        project_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List media files in a project."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/media"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_project_media_create_folder(
        project_slug: str,
        ws_slug: str | None = None,
        name: str | None = None,
        parent_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Create a folder inside a project's media storage."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/media/create-folder"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        body = _compact_params({"name": name, "parent_id": parent_id})
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body or None, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_project_media_destroy(
        project_slug: str,
        ws_slug: str | None = None,
        media_ids: list[int | str] | None = None,
    ) -> dict[str, Any]:
        """Delete media items from a project."""

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/media/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        body = _compact_params({"ids": media_ids} if media_ids else {})
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body or None, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_applications(
        project_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List applications (custom app tabs) in a project."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/applications"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_project_payments(
        project_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List payments associated with a project."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/payments"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_project_payment_create(
        project_slug: str,
        ws_slug: str | None = None,
        amount: float | int | None = None,
        description: str | None = None,
        date: str | None = None,
        type: str | None = None,
        type_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Create a payment in a project.

        ``type`` accepts ``expense`` (200), ``income`` (100), or numeric 100/200.
        Alias ``type_id`` is accepted instead of ``type``.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        effective_type = first_present(type, type_id)
        resolved_type_id: int | None = None
        if effective_type is not None:
            try:
                resolved_type_id = payment_type_id(effective_type)
            except TypeError:
                resolved_type_id = None

        body = _compact_params(
            {
                "amount": amount,
                "description": description,
                "payment_date": date,
                "type_id": resolved_type_id,
            }
        )
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body or None, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_project_update_description(
        project_slug: str,
        ws_slug: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Update the description of a project."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        body = _compact_params({"description": description})
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body or None, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_project_update_pinned(
        project_slug: str,
        ws_slug: str | None = None,
        pinned: bool | int | None = None,
    ) -> dict[str, Any]:
        """Pin or unpin a project."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-pinned"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, project_slug=project_slug)

        if pinned is None:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="pinned must be provided",
                field="pinned",
            )

        pinned_value = 1 if pinned in (True, 1, "1", "true", "True") else 0
        body = _compact_params({"value": pinned_value})
        client = ctx.get_client(config)
        data, err = await _do_request(
            client, config, method, endpoint, json=body or None, ws_slug=resolved_ws
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return {
        "otask_projects_list": otask_projects_list,
        "otask_project_get": otask_project_get,
        "otask_project_folders_list": otask_project_folders_list,
        "otask_project_folder_create": otask_project_folder_create,
        "otask_project_bootstrap": otask_project_bootstrap,
        "otask_project_boards_list": otask_project_boards_list,
        "otask_project_boards_compact_list": otask_project_boards_compact_list,
        "otask_project_board_columns_list": otask_project_board_columns_list,
        "otask_project_board_tasks_list": otask_project_board_tasks_list,
        "otask_board_snapshot": otask_board_snapshot,
        "otask_report_members": otask_report_members,
        "otask_report_projects": otask_report_projects,
        "otask_report_tasks": otask_report_tasks,
        "otask_report_subtasks": otask_report_subtasks,
        "otask_project_create": otask_project_create,
        "otask_project_patch": otask_project_patch,
        "otask_project_update": otask_project_update,
        "otask_project_close": otask_project_close,
        "otask_project_delete": otask_project_delete,
        "otask_project_statistics": otask_project_statistics,
        "otask_project_tasks": otask_project_tasks,
        "otask_project_summary": otask_project_summary,
        "otask_project_update_tags": otask_project_update_tags,
        "otask_board_create": otask_board_create,
        "otask_board_update": otask_board_update,
        "otask_board_delete": otask_board_delete,
        "otask_board_tasks": otask_board_tasks,
        "otask_projects_export": otask_projects_export,
        "otask_projects_import_example": otask_projects_import_example,
        "otask_project_notes": otask_project_notes,
        "otask_project_note_create": otask_project_note_create,
        "otask_project_note_update": otask_project_note_update,
        "otask_project_note_delete": otask_project_note_delete,
        "otask_project_media": otask_project_media,
        "otask_project_media_create_folder": otask_project_media_create_folder,
        "otask_project_media_destroy": otask_project_media_destroy,
        "otask_project_applications": otask_project_applications,
        "otask_project_payments": otask_project_payments,
        "otask_project_payment_create": otask_project_payment_create,
        "otask_project_update_description": otask_project_update_description,
        "otask_project_update_pinned": otask_project_update_pinned,
    }
