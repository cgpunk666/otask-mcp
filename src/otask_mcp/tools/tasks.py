"""Task-domain MCP tools registration for oTask."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from mcp.server.fastmcp import FastMCP

from ..config import OtaskConfig
from mcp.types import ToolAnnotations as _TA
from ._envelopes import (
    DEFAULT_TAG_COLOR,
    build_interval_add_body,
    build_task_reminder_body,
    build_task_tags_update_body,
    build_tasks_list_params,
    clamp_tasks_list_payload,
    extract_boards_from_payload,
    extract_created_task_identity,
    extract_status_columns_from_calendar,
    extract_subtasks_from_task,
    extract_tag_ids_from_task,
    extract_tags_from_list_payload,
    lookup_project_id_by_slug,
    lookup_task_slug_by_id,
    looks_like_task_uuid,
    looks_like_uuid,
    merge_task_patch_body,
    merge_task_update_body,
    post_filter_tasks,
    resolve_priority_id,
    resolve_tag_ids_by_name,
    strip_task_search_params,
)
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit


def register_task_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register task-domain tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)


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

    def _paginate_all(*args: Any, **kwargs: Any) -> Any:
        return helpers["_paginate_all"](*args, **kwargs)

    def _apply_compact_output(*args: Any, **kwargs: Any) -> Any:
        return helpers["_apply_compact_output"](*args, **kwargs)

    def _resolve_ws_slug(*args: Any, **kwargs: Any) -> Any:
        return helpers["_resolve_ws_slug"](*args, **kwargs)

    def _validation_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_validation_error"](*args, **kwargs)

    def _extract_task_object(payload: Any) -> dict[str, Any]:
        """Best-effort extraction of a task-like object from nested API payloads."""

        if not isinstance(payload, dict):
            return {}

        current: Any = payload
        for _ in range(4):
            if not isinstance(current, dict):
                break
            inner = current.get("data")
            if isinstance(inner, dict):
                current = inner
                continue
            break

        if isinstance(current, dict):
            nested_task = current.get("task")
            if isinstance(nested_task, dict):
                return nested_task
            nested_item = current.get("item")
            if isinstance(nested_item, dict) and nested_item.get("id") is not None:
                return nested_item
            return current
        return {}

    def _extract_created_task_identity(payload: Any) -> tuple[str | None, int | str | None]:
        """Extract created task slug/id from heterogeneous nested create responses."""

        return extract_created_task_identity(payload)

    def _fetch_task_subtasks(
        client: Any,
        ws_slug: str,
        task_slug: str,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Load subtasks from ``GET /tasks/{slug}`` instead of the broken list route."""

        get_endpoint = f"/api/v1/ws/{ws_slug}/tasks/{task_slug}"
        current_data = client.request("GET", get_endpoint)
        task_obj = _extract_task_object(current_data)
        parent_id = task_obj.get("id")
        subtasks = extract_subtasks_from_task(task_obj)
        if parent_id is not None:
            subtasks = [
                item
                for item in subtasks
                if item.get("parent_id") == parent_id or str(item.get("parent_id")) == str(parent_id)
            ]
        return subtasks, task_obj

    board_column_cache: dict[tuple[str, str], int | str] = {}

    _STATUS_COLUMN_PATTERNS: dict[str, tuple[str, ...]] = {
        "done": (
            "done",
            "complete",
            "completed",
            "closed",
            "finished",
            "resolved",
            "готово",
            "заверш",
            "закрыт",
            "выполн",
            "сделано",
        ),
        "in_progress": (
            "in progress",
            "in_progress",
            "inprogress",
            "progress",
            "doing",
            "work",
            "working",
            "active",
            "в работе",
            "в процессе",
            "работ",
            "исполн",
        ),
        "review": (
            "review",
            "code review",
            "ревью",
            "проверк",
            "на проверке",
            "reviewing",
        ),
        "todo": (
            "todo",
            "to do",
            "to-do",
            "backlog",
            "new",
            "open",
            "нов",
            "новые",
            "открыт",
            "ожид",
            "к выполнению",
            "заплан",
        ),
    }

    def _resolve_task_identifier(
        task_slug: str | int | None,
        task_id: int | str | None,
        *,
        method: str,
        endpoint: str,
        client: Any | None = None,
        ws_slug: str | None = None,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Accept ``task_slug`` or ``task_id`` and return a URL path segment."""

        if not _is_missing(task_slug):
            return str(task_slug), None
        if task_id is not None and not _is_missing(task_id):
            task_id_text = str(task_id)
            if looks_like_task_uuid(task_id_text):
                return task_id_text, None
            if client is not None and ws_slug:
                resolved_slug = lookup_task_slug_by_id(
                    client,
                    ws_slug,
                    task_id,
                    extract_task_items=_extract_task_items,
                    extract_response_meta=_extract_response_meta,
                )
                if resolved_slug:
                    return resolved_slug, None
            return task_id_text, None
        return None, _validation_error(
            method=method,
            endpoint=endpoint,
            error="task_slug or task_id must be provided",
            field="task_slug",
        )

    def _replace_task_items_in_payload(payload: Any, tasks: list[dict[str, Any]]) -> Any:
        """Write filtered task rows back into the upstream list envelope."""

        if isinstance(payload, list):
            return tasks
        if isinstance(payload, dict):
            updated = dict(payload)
            for key in ("data", "tasks", "items", "results"):
                if isinstance(updated.get(key), list):
                    updated[key] = tasks
                    return updated
            updated["data"] = tasks
            return updated
        return tasks

    def _list_tasks_with_search_fallback(
        client: Any,
        config: Any,
        *,
        method: str,
        endpoint: str,
        params: dict[str, Any],
        project: str | int | None,
        search: str | None,
        date_from: str | None,
        date_to: str | None,
        ws_slug: str | None,
    ) -> tuple[Any, dict[str, Any] | None, dict[str, Any]]:
        """Fetch tasks, applying client-side search when upstream filters fail."""

        meta: dict[str, Any] = {}
        data, err = _do_request(
            client,
            config,
            method,
            endpoint,
            params=params,
            ws_slug=ws_slug,
        )
        if err is not None:
            return None, err, meta

        tasks = _extract_task_items(data)
        filtered_tasks, client_filtered = post_filter_tasks(
            tasks,
            project=project,
            search=search,
            date_from=date_from,
            date_to=date_to,
        )
        if search and not filtered_tasks:
            fallback_params = strip_task_search_params(params)
            fallback_data, fallback_err = _do_request(
                client,
                config,
                method,
                endpoint,
                params=fallback_params,
                ws_slug=ws_slug,
            )
            if fallback_err is None:
                fallback_tasks = _extract_task_items(fallback_data)
                refiltered, client_filtered = post_filter_tasks(
                    fallback_tasks,
                    project=project,
                    search=search,
                    date_from=date_from,
                    date_to=date_to,
                )
                if refiltered:
                    data = _replace_task_items_in_payload(fallback_data, refiltered)
                    meta["search_refetched"] = True
                    meta["filtered_client_side"] = True
                    return data, None, meta

        if client_filtered:
            data = _replace_task_items_in_payload(data, filtered_tasks)
            meta["filtered_client_side"] = True
        return data, None, meta

    def _resolve_project_id(
        project_id: int | str | None,
        project_slug: str | None,
        *,
        client: Any,
        ws_slug: str,
        method: str,
        endpoint: str,
    ) -> tuple[int | None, dict[str, Any] | None]:
        """Accept integer id, numeric string, UUID slug, or ``project_slug`` alias."""

        ref = project_id if project_id is not None else project_slug
        if ref is None or _is_missing(ref):
            return None, None

        if isinstance(ref, int):
            return ref, None

        text = str(ref).strip()
        if text.isdigit():
            return int(text), None

        if looks_like_uuid(text) or project_slug is not None:
            resolved = lookup_project_id_by_slug(client, ws_slug, text)
            if resolved is not None:
                return resolved, None
            return None, _validation_error(
                method=method,
                endpoint=endpoint,
                error=f"Project not found for slug: {text}",
                field="project_id" if project_id is not None else "project_slug",
            )

        resolved = lookup_project_id_by_slug(client, ws_slug, text)
        if resolved is not None:
            return resolved, None
        return None, _validation_error(
            method=method,
            endpoint=endpoint,
            error=f"Project not found: {text}",
            field="project_id" if project_id is not None else "project_slug",
        )

    def _column_display_name(column: dict[str, Any]) -> str:
        return str(column.get("name") or column.get("title") or "").strip().casefold()

    def _column_identifier(column: dict[str, Any]) -> int | str | None:
        return column.get("id") or column.get("task_column_id")

    def _column_matches_patterns(column: dict[str, Any], patterns: tuple[str, ...]) -> bool:
        name = _column_display_name(column)
        normalized_name = name.replace("_", " ").replace("-", " ")
        return any(
            pattern in name or pattern in normalized_name
            for pattern in patterns
        )

    def _column_type(column: dict[str, Any]) -> str:
        return str(column.get("type") or "").strip().casefold()

    _STATUS_TO_COLUMN_TYPES: dict[str, tuple[str, ...]] = {
        "done": ("completed",),
        "complete": ("completed",),
        "completed": ("completed",),
        "finish": ("completed",),
        "finished": ("completed",),
        "closed": ("completed",),
        "завершено": ("completed",),
        "закрыто": ("completed",),
        "in_progress": ("in_progress",),
        "inprogress": ("in_progress",),
        "active": ("in_progress",),
        "в_работе": ("in_progress",),
        "todo": ("new",),
        "new": ("new",),
        "open": ("new",),
        "новые": ("new",),
        "review": ("review",),
    }

    def _find_board_column_by_type(
        columns: list[dict[str, Any]],
        column_types: tuple[str, ...],
    ) -> int | str | None:
        normalized_types = {column_type.casefold() for column_type in column_types}
        for column in columns:
            if _column_type(column) in normalized_types:
                col_id = _column_identifier(column)
                if col_id is not None:
                    return col_id
        return None

    def _find_final_board_column(columns: list[dict[str, Any]]) -> int | str | None:
        by_type = _find_board_column_by_type(columns, ("completed",))
        if by_type is not None:
            return by_type
        for column in columns:
            if column.get("is_final") or column.get("final") or column.get("is_done"):
                col_id = _column_identifier(column)
                if col_id is not None:
                    return col_id
        for column in reversed(columns):
            if _column_matches_patterns(column, _STATUS_COLUMN_PATTERNS["done"]):
                col_id = _column_identifier(column)
                if col_id is not None:
                    return col_id
        if columns:
            return _column_identifier(columns[-1])
        return None

    def _find_board_column_for_status(
        columns: list[dict[str, Any]],
        status: str,
    ) -> int | str | None:
        normalized = status.strip().casefold().replace("-", "_").replace(" ", "_")
        column_types = _STATUS_TO_COLUMN_TYPES.get(normalized)
        if column_types is not None:
            by_type = _find_board_column_by_type(columns, column_types)
            if by_type is not None:
                return by_type
        if normalized == "done":
            return _find_final_board_column(columns)
        patterns = _STATUS_COLUMN_PATTERNS.get(
            normalized,
            (normalized.replace("_", " "),),
        )
        for column in columns:
            if _column_matches_patterns(column, patterns):
                col_id = _column_identifier(column)
                if col_id is not None:
                    return col_id
        return None

    def _reminder_date_validation_error(exc):  # type: ignore[valid-type]
        """Return True if exc is a 422 with 'date' validation failure."""
        if exc.status_code != 422:
            return False
        body = exc.body if isinstance(exc.body, dict) else {}
        errors = body.get("errors")
        if isinstance(errors, dict) and "date" in errors:
            return True
        message = str(body.get("message") or exc.message or "").casefold()
        return "date" in message or "дата" in message

    def _extract_columns_from_boards(
        boards: list[dict[str, Any]],
        board_id: int | str | None,
    ) -> list[dict[str, Any]]:
        target_board_id = str(board_id) if board_id is not None else None
        for board in boards:
            if target_board_id is not None and str(board.get("id") or board.get("slug")) != target_board_id:
                continue
            columns = (
                board.get("columns")
                or board.get("statuses")
                or board.get("task_columns")
                or board.get("board_columns")
                or []
            )
            if isinstance(columns, dict):
                columns = list(columns.values())
            if isinstance(columns, list) and columns:
                return [column for column in columns if isinstance(column, dict)]
        return []

    def _columns_have_type(columns: list[dict[str, Any]]) -> bool:
        return any(_column_type(column) for column in columns)

    def _fetch_calendar_status_columns(
        client: Any,
        config: OtaskConfig,
        ws_slug: str,
    ) -> list[dict[str, Any]]:
        month = datetime.now(UTC).strftime("%Y-%m")
        calendar_endpoint = f"/api/v1/ws/{ws_slug}/tasks/month-calendar"
        calendar_data, calendar_err = _do_request(
            client,
            config,
            "GET",
            calendar_endpoint,
            params={"month": month},
        )
        if calendar_err is None and calendar_data is not None:
            return extract_status_columns_from_calendar(calendar_data)
        return []

    def _fetch_board_columns_for_task(
        client: Any,
        config: OtaskConfig,
        ws_slug: str,
        task_obj: dict[str, Any],
    ) -> list[dict[str, Any]]:
        board_id = task_obj.get("board_id")
        if board_id is None:
            board_obj = task_obj.get("board")
            if isinstance(board_obj, dict):
                board_id = board_obj.get("id")

        if board_id is not None:
            try:
                data = client.request("GET", f"/api/v1/ws/{ws_slug}/boards")
                boards = _extract_items(
                    data,
                    candidate_keys=("boards", "items", "records", "data"),
                )
                columns = _extract_columns_from_boards(boards, board_id)
                if columns:
                    return columns
            except OtaskAPIError:
                pass

        project_ref = task_obj.get("project")
        project_slug: str | int | None = None
        if isinstance(project_ref, dict):
            project_slug = project_ref.get("slug") or project_ref.get("id")
        elif project_ref is not None:
            project_slug = project_ref

        synthesized_columns: list[dict[str, Any]] = []
        if project_slug is not None:
            boards_endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
            boards_data, boards_err = _do_request(client, config, "GET", boards_endpoint)
            primary_data = None if boards_err is not None else boards_data
            boards = extract_boards_from_payload(primary_data) if primary_data is not None else []
            if boards:
                endpoint_columns = _extract_columns_from_boards(boards, board_id)
                if endpoint_columns:
                    return endpoint_columns
            if not boards:
                summary_endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}/summary"
                summary_data, summary_err = _do_request(client, config, "GET", summary_endpoint)
                if summary_err is None:
                    boards = extract_boards_from_payload(summary_data)
            if not boards:
                tasks_endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks"
                tasks_data, tasks_err = _do_request(client, config, "GET", tasks_endpoint)
                if tasks_err is None:
                    boards = extract_boards_from_payload(tasks_data)
            if boards:
                synthesized_columns = _extract_columns_from_boards(boards, board_id)

        calendar_columns = _fetch_calendar_status_columns(client, config, ws_slug)
        if calendar_columns and (
            not synthesized_columns or not _columns_have_type(synthesized_columns)
        ):
            return calendar_columns
        return synthesized_columns

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_tasks_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        separate_subtasks: bool | int | str | None = None,
        project: str | int | None = None,
        performer: str | int | None = None,
        tag: str | int | None = None,
        priority: str | int | None = None,
        column_value: str | int | None = None,
        status_id: int | str | None = None,
        search: str | None = None,
        end_at_from: str | None = None,
        end_at_to: str | None = None,
        start_at_from: str | None = None,
        start_at_to: str | None = None,
        created_at_from: str | None = None,
        created_at_to: str | None = None,
    ) -> dict[str, Any]:
        """List tasks in a workspace with optional filters (raw API payload).

        For token-efficient listing use ``otask_tasks_compact_list``. This tool
        returns full task objects (typically ~89% larger payloads).

        {pagination_doc}

        Agent guidance:
        - Prefer ``otask_tasks_compact_list`` for routine triage and browsing.
        - Use this raw endpoint for advanced/debug cases where full upstream
          payload shape is required.
        - Avoid workspace-wide unfiltered scans; scope by project/performer/date.
        - ``search`` maps to the API ``query`` parameter for title/text search.
        """.format(pagination_doc=LIST_PAGINATION_DOC)
    
        requested_page_size = limit if limit is not None else per_page
        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = build_tasks_list_params(
            compact_params=_compact_params,
            per_page=per_page,
            separate_subtasks=separate_subtasks,
            project=project,
            performer=performer,
            tag=tag,
            priority=priority,
            column_value=column_value,
            status_id=status_id,
            date_from=end_at_from,
            date_to=end_at_to,
            start_at_from=start_at_from,
            start_at_to=start_at_to,
            created_at_from=created_at_from,
            created_at_to=created_at_to,
            search=search,
        )
        params = _compact_params({**params, "page": page})
        client = _get_client(config)
        data, err, filter_meta = _list_tasks_with_search_fallback(
            client,
            config,
            method=method,
            endpoint=endpoint,
            params=params,
            project=project,
            search=search,
            date_from=end_at_from,
            date_to=end_at_to,
            ws_slug=_extract_ws_slug_from_endpoint(endpoint),
        )
        if err is not None:
            return err

        if requested_page_size is not None:
            data = clamp_tasks_list_payload(data, page=page, per_page=per_page)

        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        if filter_meta:
            result["_meta"] = filter_meta
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_tasks_compact_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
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
        search: str | None = None,
        include_raw: bool = False,
        strict_performer: bool = False,
        max_pages: int | None = None,
        auto_paginate: bool = False,
        format: str = "json",
        fields: list[str] | None = None,
        max_items: int | None = None,
    ) -> dict[str, Any]:
        """List tasks with server-side filters and return lightweight task records.

        {pagination_doc}

        ``date_from`` and ``date_to`` map to oTask deadline filters.
        ``search`` filters by task title (server param + client-side fallback).

        Optional optimizations:
        - ``strict_performer=True``: keep only tasks where ``performer`` is in task performers.
        - ``max_pages``: auto-fetch several pages in one tool call and merge results.
        - ``format``: output format — "json" (default), "compact", or "summary".
        - ``fields``: optional list of field names for projection (e.g. ["slug", "title", "status"]).
        - ``max_items``: cap number of returned items after pagination.
        """.format(pagination_doc=LIST_PAGINATION_DOC)

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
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

        base_params = build_tasks_list_params(
            compact_params=_compact_params,
            per_page=per_page,
            separate_subtasks=separate_subtasks,
            project=project,
            performer=performer,
            tag=tag,
            priority=priority,
            column_value=column_value,
            status_id=status_id,
            date_from=date_from,
            date_to=date_to,
            start_at_from=start_at_from,
            start_at_to=start_at_to,
            created_at_from=created_at_from,
            created_at_to=created_at_to,
            search=search,
        )
        filter_meta: dict[str, Any] = {}

        client = _get_client(config)

        # --- auto_paginate path: delegate to paginate_all helper ---
        if auto_paginate:
            pag_params = dict(base_params)
            # Remove page/per_page from params; paginator manages them
            pag_params.pop("per_page", None)
            pag_params.pop("page", None)

            effective_page_size = per_page if isinstance(per_page, int) and per_page > 0 else 50
            effective_max_pages = max_pages if isinstance(max_pages, int) and max_pages > 0 else 20

            pag_result, pag_err = _paginate_all(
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

            all_raw_items: list[Any] = pag_result.get("items", []) if pag_result else []

            # Apply strict_performer filtering if requested
            requested_performer_id = str(performer) if performer is not None else None
            if strict_performer and requested_performer_id is not None:
                filtered_items: list[Any] = []
                for raw_item in all_raw_items:
                    if not isinstance(raw_item, dict):
                        continue
                    compact = _compact_task(raw_item)
                    performers_compact = compact.get("performers")
                    if not isinstance(performers_compact, list):
                        continue
                    p_ids = {
                        str(item.get("id"))
                        for item in performers_compact
                        if isinstance(item, dict) and item.get("id") is not None
                    }
                    if requested_performer_id in p_ids:
                        filtered_items.append(raw_item)
                all_raw_items = filtered_items

            all_raw_items, client_filtered = post_filter_tasks(
                [item for item in all_raw_items if isinstance(item, dict)],
                project=project,
                search=search,
                date_from=date_from,
                date_to=date_to,
            )
            if search and not all_raw_items:
                fallback_params = strip_task_search_params(pag_params)
                pag_result, pag_err = _paginate_all(
                    _do_request,
                    client,
                    config,
                    method,
                    endpoint,
                    params=fallback_params,
                    page_size=effective_page_size,
                    max_pages=effective_max_pages,
                    data_key="data",
                    ws_slug=_extract_ws_slug_from_endpoint(endpoint),
                )
                if pag_err is None:
                    all_raw_items = [
                        item for item in (pag_result.get("items", []) if pag_result else [])
                        if isinstance(item, dict)
                    ]
                    all_raw_items, client_filtered = post_filter_tasks(
                        all_raw_items,
                        project=project,
                        search=search,
                        date_from=date_from,
                        date_to=date_to,
                    )
                    if all_raw_items:
                        filter_meta["search_refetched"] = True
            if client_filtered:
                filter_meta["filtered_client_side"] = True

            items = [_compact_task(task) for task in all_raw_items]
            pag_compact_data = {
                "count": len(items),
                "items": items,
                "pagination": {
                    "pages_fetched": pag_result.get("pages_fetched", 0) if pag_result else 0,
                    "total": pag_result.get("total") if pag_result else None,
                    "truncated": pag_result.get("truncated", False) if pag_result else False,
                },
            }

            result = _normalize_success(method=method, endpoint=endpoint, data=pag_compact_data)
            result["params"] = _compact_params({**base_params, "page": page, "auto_paginate": True})
            if filter_meta:
                result["_meta"] = filter_meta
            return _apply_compact_output(result, format=format, fields=fields, max_items=max_items)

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

        all_tasks, client_filtered = post_filter_tasks(
            all_tasks,
            project=project,
            search=search,
            date_from=date_from,
            date_to=date_to,
        )
        if search and not all_tasks:
            fallback_base_params = strip_task_search_params(base_params)
            fallback_tasks: list[dict[str, Any]] = []
            for idx in range(pages_to_fetch):
                current_page = (start_page + idx) if start_page is not None else None
                fallback_params = _compact_params({**fallback_base_params, "page": current_page})
                fallback_data, fallback_err = _do_request(
                    client,
                    config,
                    method,
                    endpoint,
                    params=fallback_params,
                    ws_slug=_extract_ws_slug_from_endpoint(endpoint),
                )
                if fallback_err is not None:
                    break
                fallback_tasks.extend(_extract_task_items(fallback_data))
            all_tasks, client_filtered = post_filter_tasks(
                fallback_tasks,
                project=project,
                search=search,
                date_from=date_from,
                date_to=date_to,
            )
            if all_tasks:
                filter_meta["search_refetched"] = True
        if client_filtered:
            filter_meta["filtered_client_side"] = True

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
        if filter_meta:
            result["_meta"] = filter_meta
        return _apply_compact_output(result, format=format, fields=fields, max_items=max_items)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_tasks_for_member(
        performer: int | str,
        project: str | int | None = None,
        board: str | int | None = None,
        open_only: bool = False,
        strict_performer: bool = True,
        max_items: int = 200,
        include_subtasks: bool = False,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Scenario-first task lookup for a member with optional project/board scoping."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(performer):
            return _validation_error(method=method, endpoint=endpoint, error="performer must not be empty", field="performer")
        if max_items < 1:
            return _validation_error(method=method, endpoint=endpoint, error="max_items must be >= 1", field="max_items")

        max_items = min(max_items, 500)

        performer_query = str(performer).strip()
        performer_id: int | str | None
        member_resolution: dict[str, Any] | None = None
        if isinstance(performer, int) or performer_query.isdigit():
            performer_id = performer if isinstance(performer, int) else int(performer_query)
        else:
            from ..tools._member_resolver import resolve_member as _resolve_member
            try:
                result = _resolve_member(performer_query, resolved_ws, config=config)
            except ValueError as exc:
                return _validation_error(method=method, endpoint=endpoint, error=str(exc), field="performer")
            if "error" in result:
                return result["error"]
            if result.get("ambiguous"):
                return _validation_error(
                    method=method, endpoint=endpoint,
                    error=f"performer '{performer_query}' is ambiguous",
                    field="performer", matches=result.get("matches", []),
                )
            resolved = result.get("resolved")
            if not resolved:
                return _validation_error(
                    method=method, endpoint=endpoint,
                    error=f"member not found for performer '{performer_query}'",
                    field="performer",
                )
            performer_id = resolved.get("user_id")
            if performer_id is None:
                return _validation_error(
                    method=method, endpoint=endpoint,
                    error=f"resolved member '{performer_query}' has no user_id",
                    field="performer",
                )
            member_resolution = {
                "query": performer_query,
                "user_id": performer_id,
                "name": resolved.get("name"),
                "email": resolved.get("email"),
                "slug": resolved.get("slug"),
            }

        status_filter: int | str | None = "active" if open_only else None

        if project is not None and board is not None:
            board_endpoint = f"/api/v1/ws/{resolved_ws}/projects/{project}/boards/{board}"
            board_params = _compact_params(
                {
                    "performer": performer_id,
                    "separate_subtasks": include_subtasks,
                    "status_id": status_filter,
                }
            )
            client = _get_client(config)
            data, err = _do_request(
                client,
                config,
                method,
                board_endpoint,
                params=board_params,
                ws_slug=resolved_ws,
            )
            if err is not None:
                return err

            raw_tasks = _extract_task_items(data)
            items = [_compact_task(task) for task in raw_tasks]
            if strict_performer:
                wanted = str(performer_id)
                items = [
                    item
                    for item in items
                    if isinstance(item.get("performers"), list)
                    and wanted
                    in {
                        str(x.get("id"))
                        for x in item.get("performers", [])
                        if isinstance(x, dict) and x.get("id") is not None
                    }
                ]

            limited_items = items[:max_items]
            by_project: dict[str, int] = {}
            by_column: dict[str, int] = {}
            for item in limited_items:
                project_name = (
                    item.get("project", {}).get("name")
                    if isinstance(item.get("project"), dict)
                    else None
                ) or "(none)"
                by_project[project_name] = by_project.get(project_name, 0) + 1
                column_name = item.get("column_name") or "(none)"
                by_column[str(column_name)] = by_column.get(str(column_name), 0) + 1

            out = _normalize_success(
                method=method,
                endpoint=board_endpoint,
                data={
                    "count": len(limited_items),
                    "items": limited_items,
                    "meta": _extract_response_meta(data),
                    "pagination": {
                        **_extract_compact_pagination(data),
                        "truncated": len(items) > len(limited_items),
                    },
                    "aggregates": {"by_project": by_project, "by_column": by_column},
                },
            )
            out["filters"] = {
                "performer": performer_id,
                "project": project,
                "board": board,
                "open_only": open_only,
                "strict_performer": strict_performer,
                "include_subtasks": include_subtasks,
                "max_items": max_items,
            }
            if member_resolution is not None:
                out["member_resolution"] = member_resolution
            return out

        per_page = min(max_items, 100)
        max_pages = max(1, (max_items + per_page - 1) // per_page)
        compact = otask_tasks_compact_list(
            ws_slug=resolved_ws,
            page=1,
            per_page=per_page,
            separate_subtasks=include_subtasks,
            project=project,
            performer=performer_id,
            status_id=status_filter,
            strict_performer=strict_performer,
            max_pages=max_pages,
            include_raw=False,
        )
        if not compact.get("ok"):
            return compact

        data_obj = compact.get("data")
        data_dict: dict[str, Any] = data_obj if isinstance(data_obj, dict) else {}
        items_any = data_dict.get("items")
        items_compact: list[dict[str, Any]] = [item for item in items_any if isinstance(item, dict)] if isinstance(items_any, list) else []
        limited_items = items_compact[:max_items]
        by_project_compact: dict[str, int] = {}
        by_column_compact: dict[str, int] = {}
        for item in limited_items:
            project_name = (
                item.get("project", {}).get("name")
                if isinstance(item.get("project"), dict)
                else None
            ) or "(none)"
            by_project_compact[project_name] = by_project_compact.get(project_name, 0) + 1
            column_name = item.get("column_name") or "(none)"
            by_column_compact[str(column_name)] = by_column_compact.get(str(column_name), 0) + 1

        pagination_payload = data_dict.get("pagination")
        pagination_data: dict[str, Any] = {"truncated": len(items_compact) > len(limited_items)}
        if isinstance(pagination_payload, dict):
            for key, value in pagination_payload.items():
                if isinstance(key, str):
                    pagination_data[key] = value

        out = _normalize_success(
            method=method,
            endpoint=endpoint,
            data={
                "count": len(limited_items),
                "items": limited_items,
                "meta": data_dict.get("meta", {}),
                "pagination": pagination_data,
                "aggregates": {"by_project": by_project_compact, "by_column": by_column_compact},
            },
        )
        out["filters"] = {
            "performer": performer_id,
            "project": project,
            "board": board,
            "open_only": open_only,
            "strict_performer": strict_performer,
            "include_subtasks": include_subtasks,
            "max_items": max_items,
        }
        if member_resolution is not None:
            out["member_resolution"] = member_resolution
        return out

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    def _task_done_flag(task: dict[str, Any]) -> bool:
        """Best-effort done/completed detector across common oTask payload shapes."""

        for key in ("is_done", "done", "completed", "is_completed", "closed"):
            value = task.get(key)
            if isinstance(value, bool):
                return value

        status_value = (
            task.get("status")
            or task.get("task_status")
            or task.get("board_status")
            or task.get("stage")
            or task.get("state")
        )
        if isinstance(status_value, dict):
            status_text = str(
                status_value.get("name")
                or status_value.get("title")
                or status_value.get("slug")
                or ""
            ).strip().casefold()
            if status_text:
                done_tokens = (
                    "done",
                    "completed",
                    "complete",
                    "closed",
                    "finish",
                    "finished",
                    "готово",
                    "заверш",
                    "закры",
                    "сделано",
                    "выполн",
                )
                return any(token in status_text for token in done_tokens)
        return False

    def _compact_tree_node(task: dict[str, Any], *, include_raw: bool) -> dict[str, Any]:
        """Build deterministic tree-node payload for task hierarchy scenarios."""

        compact_task = _compact_task(task)
        node: dict[str, Any] = {
            "id": compact_task.get("id"),
            "slug": compact_task.get("slug"),
            "title": compact_task.get("title"),
            "status_name": compact_task.get("status_name"),
            "column_name": compact_task.get("column_name"),
            "done": _task_done_flag(task),
            "children": [],
        }
        if include_raw:
            node["task"] = task
        return node

    def _summarize_tree_counts(node: dict[str, Any]) -> dict[str, int]:
        """Return total/open/done counters for the already-built tree."""

        total = 1
        done = 1 if bool(node.get("done")) else 0
        children = node.get("children")
        if isinstance(children, list):
            for child in children:
                if not isinstance(child, dict):
                    continue
                child_counts = _summarize_tree_counts(child)
                total += child_counts["total"]
                done += child_counts["done"]
        return {"total": total, "done": done, "open": max(total - done, 0)}

    def _sort_compact_tasks(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(
            items,
            key=lambda item: (
                str(item.get("end_at") or ""),
                str(item.get("status_name") or ""),
                str(item.get("column_name") or ""),
                str(item.get("title") or ""),
                str(item.get("slug") or ""),
                str(item.get("id") or ""),
            ),
        )

    def _parse_dt(value: Any) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

    def _task_has_performer(task: dict[str, Any]) -> bool:
        compact = _compact_task(task)
        performers = compact.get("performers")
        return isinstance(performers, list) and len(performers) > 0

    def _task_in_review(task: dict[str, Any]) -> bool:
        compact = _compact_task(task)
        haystack = f"{compact.get('status_name') or ''} {compact.get('column_name') or ''}".casefold()
        return any(token in haystack for token in ("review", "qa", "verify", "verification", "провер", "ревью", "тест"))

    def _task_is_stale(task: dict[str, Any], *, now_utc: datetime) -> bool:
        stale_before = now_utc - timedelta(days=14)
        for key in ("updated_at", "localtz_updated_at", "created_at", "localtz_created_at"):
            dt = _parse_dt(task.get(key))
            if dt is not None:
                return dt <= stale_before
        return False

    def _build_digest_section(tasks: list[dict[str, Any]], *, limit: int, include_raw: bool) -> dict[str, Any]:
        compact_items = _sort_compact_tasks([_compact_task(task) for task in tasks])
        limited = compact_items[:limit]
        section: dict[str, Any] = {"count": len(compact_items), "items": limited, "truncated": len(compact_items) > limit}
        if include_raw:
            section["raw"] = tasks[:limit]
        return section

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_tasks_digest(
        ws_slug: str | None = None,
        limit_per_section: int = 20,
        project: str | int | None = None,
        performer: str | int | None = None,
        include_raw: bool = False,
    ) -> dict[str, Any]:
        """Return bounded digest slices for overdue/unassigned/review/stale tasks."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if limit_per_section < 1:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="limit_per_section must be >= 1",
                field="limit_per_section",
            )
        limit_per_section = min(limit_per_section, 100)

        params = _compact_params({"project": project, "performer": performer, "per_page": 100, "separate_subtasks": True})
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

        tasks = _extract_task_items(data)
        now_utc = datetime.now(UTC)
        overdue = [
            task for task in tasks if (dt := _parse_dt(task.get("end_at") or task.get("localtz_end_at"))) is not None and dt < now_utc
        ]
        no_performer = [task for task in tasks if not _task_has_performer(task)]
        in_review = [task for task in tasks if _task_in_review(task)]
        stale = [task for task in tasks if _task_is_stale(task, now_utc=now_utc)]

        payload = {
            "scope": _compact_params({"project": project, "performer": performer}),
            "limit_per_section": limit_per_section,
            "total_tasks_scanned": len(tasks),
            "overdue": _build_digest_section(overdue, limit=limit_per_section, include_raw=include_raw),
            "no_performer": _build_digest_section(no_performer, limit=limit_per_section, include_raw=include_raw),
            "in_review": _build_digest_section(in_review, limit=limit_per_section, include_raw=include_raw),
            "stale": _build_digest_section(stale, limit=limit_per_section, include_raw=include_raw),
        }
        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_workspace_overview(
        ws_slug: str | None = None,
        include_samples: bool = True,
        sample_limit: int = 10,
    ) -> dict[str, Any]:
        """Return bounded, deterministic workspace summary with optional samples.

        The response includes ``reference_data`` with hardcoded lookup tables
        (task priorities, project priorities, payment types) that the oTask API
        does not expose via dedicated endpoints.
        """

        method = "GET"
        config = _config_factory()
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

        client = _get_client(config)
        members_endpoint = f"/api/v1/ws/{resolved_ws}/members"
        projects_endpoint = f"/api/v1/ws/{resolved_ws}/panel/projects"
        tasks_endpoint = f"/api/v1/ws/{resolved_ws}/tasks"

        members_data, members_err = _do_request(client, config, method, members_endpoint, params={"per_page": sample_limit}, ws_slug=resolved_ws)
        if members_err is not None:
            return members_err
        projects_data, projects_err = _do_request(client, config, method, projects_endpoint, params={"per_page": sample_limit}, ws_slug=resolved_ws)
        if projects_err is not None:
            return projects_err
        tasks_data, tasks_err = _do_request(client, config, method, tasks_endpoint, params={"per_page": 100}, ws_slug=resolved_ws)
        if tasks_err is not None:
            return tasks_err

        member_items = _extract_items(members_data, candidate_keys=("members", "items", "records", "data"))
        project_items = _extract_items(projects_data, candidate_keys=("projects", "items", "records", "data"))
        task_items = _extract_task_items(tasks_data)
        now_utc = datetime.now(UTC)

        done_count = sum(1 for task in task_items if _task_done_flag(task))
        overdue_count = sum(
            1
            for task in task_items
            if (dt := _parse_dt(task.get("end_at") or task.get("localtz_end_at"))) is not None and dt < now_utc
        )
        no_performer_count = sum(1 for task in task_items if not _task_has_performer(task))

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
                "tasks": _sort_compact_tasks([_compact_task(task) for task in task_items])[:sample_limit],
            }

        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_task_tree(
        task_slug: str | None = None,
        task_id: int | str | None = None,
        depth: int = 2,
        compact: bool = True,
        include_done: bool = True,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Build a bounded task/subtask tree with compact deterministic output."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get-children"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        resolved_task_ref, id_err = _resolve_task_identifier(
            task_slug,
            task_id,
            method=method,
            endpoint=endpoint,
            client=_get_client(config),
            ws_slug=resolved_ws,
        )
        if id_err is not None:
            return id_err
        assert resolved_task_ref is not None
        task_slug = resolved_task_ref

        if depth < 1:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="depth must be >= 1",
                field="depth",
            )
        max_depth = 6
        if depth > max_depth:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error=f"depth must be <= {max_depth}",
                field="depth",
            )

        client = _get_client(config)
        root_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
        try:
            root_data = client.request("GET", root_endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method="GET", endpoint=root_endpoint)

        root_task: dict[str, Any] | None = None
        if isinstance(root_data, dict):
            if any(key in root_data for key in ("id", "slug", "name", "title")):
                root_task = root_data
            else:
                nested_items = _extract_task_items(root_data)
                if nested_items:
                    root_task = nested_items[0]
                else:
                    data_value = root_data.get("data")
                    if isinstance(data_value, dict):
                        root_task = data_value

        if root_task is None:
            return _validation_error(
                method="GET",
                endpoint=root_endpoint,
                error="Root task payload is missing or unsupported",
            )

        visited: set[str] = set()

        def _visit(node_task: dict[str, Any], remaining_depth: int) -> dict[str, Any]:
            node_slug = str(node_task.get("slug") or node_task.get("id") or "")
            node = _compact_tree_node(node_task, include_raw=not compact)
            if remaining_depth <= 1 or not node_slug:
                return node

            if node_slug in visited:
                return node
            visited.add(node_slug)

            try:
                children_data = client.request(method, endpoint, json={"task_slug": node_slug})
                child_tasks = _extract_task_items(children_data)
            except OtaskAPIError:
                # Fallback: use GET /tasks/{slug} and extract subtasks
                try:
                    child_tasks, _ = _fetch_task_subtasks(client, resolved_ws, node_slug)
                except OtaskAPIError:
                    visited.discard(node_slug)
                    return node
            children_nodes: list[dict[str, Any]] = []
            for child_task in child_tasks:
                if not include_done and _task_done_flag(child_task):
                    continue
                children_nodes.append(_visit(child_task, remaining_depth - 1))

            children_nodes.sort(key=lambda item: (str(item.get("slug") or ""), str(item.get("id") or "")))
            node["children"] = children_nodes
            visited.discard(node_slug)
            return node

        tree = _visit(root_task, depth)
        counters = _summarize_tree_counts(tree)
        payload = {
            "root": tree,
            "depth": depth,
            "compact": compact,
            "include_done": include_done,
            "counters": counters,
        }
        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    @mcp_server.tool(annotations=_ann())
    def otask_task_create(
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
    
        client = _get_client(config)
        normalized_project_id, project_err = _resolve_project_id(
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

    # ------------------------------------------------------------------
    # otask_task_create_subtask  –  one-shot create + link parent
    # ------------------------------------------------------------------

    @mcp_server.tool(annotations=_ann())
    def otask_task_create_subtask(
        name: str | None = None,
        parent_slug: str | None = None,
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
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/create"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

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

        client = _get_client(config)
        project_inherited = False
        effective_project_id = project_id
        effective_project_slug = project_slug

        if effective_project_id is None and effective_project_slug is None:
            parent_lookup = "/api/v1/ws/{ws_slug}/tasks/{slug}".format(
                ws_slug=resolved_ws, slug=parent_slug
            )
            try:
                parent_data = client.request("GET", parent_lookup)
            except OtaskAPIError:
                parent_data = None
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
                )
                if _pid is not None:
                    effective_project_id = _pid
                    project_inherited = True

        normalized_project_id, project_err = _resolve_project_id(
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
            resolved_board_column_id = _auto_discover_board_column_id(
                config, resolved_ws, board_id
            )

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
        try:
            create_data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        # Extract slug / id of created task
        child_slug, child_id = _extract_created_task_identity(create_data)

        if not child_slug:
            # Creation succeeded but no slug — return what we have
            result = _normalize_success(method=method, endpoint=endpoint, data=create_data)
            result["parent_linked"] = False
            result["error"] = "could not link: no child slug returned from create"
            return result

        # --- Step 2: Resolve parent_slug → parent_id ---
        assert parent_slug is not None  # validated above
        resolved_parent_id: int | None = None
        if parent_slug.isdigit():
            resolved_parent_id = int(parent_slug)
        else:
            parent_lookup = "/api/v1/ws/{ws_slug}/tasks/{slug}".format(
                ws_slug=resolved_ws, slug=parent_slug
            )
            client2 = _get_client(config)
            try:
                task_data = client2.request("GET", parent_lookup)
            except OtaskAPIError as exc:
                # Partial success: created but cannot resolve parent
                return {
                    "ok": True,
                    "child": {"slug": child_slug, "name": name, "id": child_id},
                    "parent_linked": False,
                    "error": f"could not link: parent lookup failed: {exc}",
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

        if resolved_parent_id is None:
            return {
                "ok": True,
                "child": {"slug": child_slug, "name": name, "id": child_id},
                "parent_linked": False,
                "error": f"could not link: could not resolve parent_slug '{parent_slug}' to id",
                "_meta": {"project_inherited": project_inherited},
            }

        # --- Step 3: Link child → parent ---
        link_endpoint = "/api/v1/ws/{ws_slug}/tasks/{child_slug}/parent".format(
            ws_slug=resolved_ws, child_slug=child_slug
        )
        link_body = _compact_params({"parent_id": resolved_parent_id})
        client3 = _get_client(config)
        try:
            client3.request("POST", link_endpoint, json=link_body)
        except OtaskAPIError as exc:
            return {
                "ok": True,
                "child": {"slug": child_slug, "name": name, "id": child_id},
                "parent_linked": False,
                "error": f"could not link: {exc}",
                "_meta": {"project_inherited": project_inherited},
            }

        return {
            "ok": True,
            "child": {"slug": child_slug, "name": name, "id": child_id},
            "parent_linked": True,
            "parent_slug": parent_slug,
            "_meta": {"project_inherited": project_inherited},
        }

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_task_patch(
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
        """

        method = "POST"
        config = _config_factory()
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

        lookup_client = None
        if _is_missing(task_slug) and task_id is not None and not _is_missing(task_id):
            task_id_text = str(task_id)
            if not looks_like_task_uuid(task_id_text):
                lookup_client = _get_client(config)

        resolved_task_ref, id_err = _resolve_task_identifier(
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

        client = lookup_client or _get_client(config)

        resolved_board_column_id = board_column_id
        status_applied = False
        if status is not None and board_column_id is None:
            get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
            try:
                status_task_data = client.request("GET", get_endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method="GET", endpoint=get_endpoint)

            status_task_obj = _extract_task_object(status_task_data)
            columns = _fetch_board_columns_for_task(
                client,
                config,
                resolved_ws,
                status_task_obj,
            )
            resolved_board_column_id = _find_board_column_for_status(columns, status)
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
        if not provided_fields:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="At least one field to patch must be provided (name, description, priority_id, priority, performers, end_at, board_column_id, or status)",
            )

        if merge:
            # Step 1: GET current task state
            get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
            try:
                current_data = client.request("GET", get_endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method="GET", endpoint=get_endpoint)

            # Step 2: Extract current values from response
            task_obj = _extract_task_object(current_data)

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
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)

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
            return result

        else:
            # merge=False: send only provided fields directly
            body = provided_fields
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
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
            return result

    @mcp_server.tool(annotations=_ann(idi=True))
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

        get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
        client = _get_client(config)
        try:
            current_data = client.request("GET", get_endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method="GET", endpoint=get_endpoint)

        task_obj = _extract_task_object(current_data)
        merged_body = merge_task_update_body(task_obj, body)
        try:
            data = client.request(method, endpoint, json=merged_body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        auto_merged = sorted(set(merged_body.keys()) - set(body.keys()))
        if auto_merged:
            result["_meta"] = {"merge": True, "auto_merged_fields": auto_merged}
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann())
    def otask_comment_add(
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
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/store"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        if _is_missing(comment) and text is not None and not _is_missing(text):
            comment = text
        if _is_missing(comment):
            return _validation_error(method=method, endpoint=endpoint, error="comment must not be empty")
        body = _compact_params({"comment": comment, "parent_id": parent_id})
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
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

    @mcp_server.tool(annotations=_ann(idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann())
    def otask_task_interval_add(
        task_slug: str,
        start_at: str | None = None,
        end_at: str | None = None,
        comment: str | None = None,
        user_id: int | str | None = None,
        date: str | None = None,
        seconds: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Add a manual time interval to an oTask task.

        The ``date`` field uses the ``d.m.Y`` format (e.g. ``22.05.2026``).
        If ``date`` is omitted but ``start_at`` is provided, the date portion
        is extracted automatically.
        """
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        resolved_user_id = user_id
        if resolved_user_id is None:
            get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
            client = _get_client(config)
            try:
                current_data = client.request("GET", get_endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method="GET", endpoint=get_endpoint)
            task_obj = _extract_task_object(current_data)
            performers = task_obj.get("performers")
            if isinstance(performers, list):
                for performer in performers:
                    if isinstance(performer, dict) and performer.get("id") is not None:
                        resolved_user_id = performer["id"]
                        break
                    if isinstance(performer, int):
                        resolved_user_id = performer
                        break

        body = build_interval_add_body(
            start_at=start_at,
            end_at=end_at,
            comment=comment,
            user_id=resolved_user_id,
            date=date,
            seconds=seconds,
            compact_params=_compact_params,
        )
        if not body.get("user_id"):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="user_id is required (pass explicitly or ensure task has performers)",
                missing_fields=["user_id"],
            )
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_task_files_list(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """List files attached to an oTask task."""
    
        method = "POST"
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

    @mcp_server.tool(annotations=_ann())
    def otask_task_file_upload(
        task_slug: str,
        file_path: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Upload a local file to an oTask task."""
    
        import mimetypes
        from pathlib import Path as _Path
    
        method = "POST"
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_task_calendar(
        ws_slug: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> dict[str, Any]:
        """Get weekly task calendar for an oTask workspace.

        Upstream weekly ``/tasks/calendar`` is unavailable on many workspaces.
        When that route returns 404, this tool falls back to
        ``/tasks/month-calendar`` for the month containing ``date_from`` (or the
        current month). Prefer ``otask_task_month_calendar`` for explicit month views.
        """
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/calendar"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"date_from": date_from, "date_to": date_to}) or None
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, params=params)
        except OtaskAPIError as exc:
            if exc.status_code != 404:
                return _normalize_error(exc, method=method, endpoint=endpoint)

            month_source = date_from or date_to
            if month_source and len(month_source) >= 7:
                month = month_source[:7]
            else:
                month = datetime.now(UTC).strftime("%Y-%m")

            fallback_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/month-calendar"
            fallback_params = {"month": month}
            try:
                data = client.request("GET", fallback_endpoint, params=fallback_params)
            except OtaskAPIError as fallback_exc:
                err = _normalize_error(fallback_exc, method="GET", endpoint=fallback_endpoint)
                err["alternative_tool"] = "otask_task_month_calendar"
                err["_meta"] = {
                    "weekly_calendar_unavailable": True,
                    "alternative_tool": "otask_task_month_calendar",
                }
                return err

            result = _normalize_success(method="GET", endpoint=fallback_endpoint, data=data)
            result["_meta"] = {
                "fallback": "month_calendar",
                "requested_weekly_endpoint": endpoint,
                "alternative_tool": "otask_task_month_calendar",
                "month": month,
            }
            return result
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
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

    @mcp_server.tool(annotations=_ann())
    def otask_custom_fields_create(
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
    
        body: dict[str, Any] = {"name": name, "type": type}
        if show_in_cards is not None:
            body["show_in_cards"] = show_in_cards
        if always_show_in_task is not None:
            body["always_show_in_task"] = always_show_in_task
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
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

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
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

    @mcp_server.tool(annotations=_ann())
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

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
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

    def _load_workspace_tags(client: Any, ws_slug: str) -> list[dict[str, Any]]:
        endpoint = f"/api/v1/ws/{ws_slug}/kanbans/tags"
        data = client.request("GET", endpoint)
        return extract_tags_from_list_payload(data)

    def _load_task_for_tags(
        client: Any,
        ws_slug: str,
        task_slug: str,
    ) -> tuple[dict[str, Any], str, dict[str, Any] | None]:
        get_endpoint = f"/api/v1/ws/{ws_slug}/tasks/{task_slug}"
        try:
            current_data = client.request("GET", get_endpoint)
        except OtaskAPIError as exc:
            return {}, get_endpoint, _normalize_error(exc, method="GET", endpoint=get_endpoint)
        task_obj = _extract_task_object(current_data)
        if not task_obj:
            return {}, get_endpoint, _validation_error(
                method="GET",
                endpoint=get_endpoint,
                error="Task payload did not contain a task object",
            )
        return task_obj, get_endpoint, None

    def _normalize_tag_id_list(tag_ids: list[int] | list[str] | None) -> list[int]:
        if not tag_ids:
            return []
        normalized: list[int] = []
        for raw in tag_ids:
            if raw is None:
                continue
            try:
                normalized.append(int(raw))
            except (TypeError, ValueError):
                continue
        return normalized

    def _resolve_requested_tag_ids(
        client: Any,
        ws_slug: str,
        *,
        tag_ids: list[int] | list[str] | None = None,
        tag_names: list[str] | None = None,
        method: str,
        endpoint: str,
    ) -> tuple[list[int], dict[str, Any] | None]:
        resolved_ids = _normalize_tag_id_list(tag_ids)
        if tag_names:
            available_tags = _load_workspace_tags(client, ws_slug)
            matched_ids, missing_names = resolve_tag_ids_by_name(available_tags, tag_names)
            if missing_names:
                return [], _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error=f"Unknown tag name(s): {', '.join(missing_names)}",
                    missing_fields=["tag_names"],
                    data={"unknown_tag_names": missing_names},
                )
            for tag_id in matched_ids:
                if tag_id not in resolved_ids:
                    resolved_ids.append(tag_id)
        if not resolved_ids:
            return [], _validation_error(
                method=method,
                endpoint=endpoint,
                error="Provide at least one tag via tag_ids and/or tag_names",
                missing_fields=["tag_ids", "tag_names"],
            )
        return resolved_ids, None

    def _update_task_tags(
        client: Any,
        ws_slug: str,
        task_slug: str,
        tag_ids: list[int],
    ) -> dict[str, Any]:
        method = "POST"
        update_endpoint = f"/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
        task_obj, get_endpoint, task_err = _load_task_for_tags(client, ws_slug, task_slug)
        if task_err is not None:
            return task_err

        body = build_task_tags_update_body(task_obj, tag_ids)
        try:
            data = client.request(method, update_endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=update_endpoint)

        result = _normalize_success(method=method, endpoint=update_endpoint, data=data)
        updated_task = _extract_task_object(data)
        if updated_task:
            result["tags"] = updated_task.get("tags", [])
            result["tag_ids"] = extract_tag_ids_from_task(updated_task)
        result["_meta"] = {
            "operation": "replace_tags",
            "requested_tag_ids": tag_ids,
            "source_get_endpoint": get_endpoint,
        }
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_tags_list(
        ws_slug: str | None = None,
        model_type: str | None = None,
    ) -> dict[str, Any]:
        """List workspace tags (via kanban tags catalog).

        Optionally filter by ``model_type`` such as ``Task`` or ``Project``.
        Use returned ``id`` values with ``otask_task_tag_add`` / ``otask_task_tag_remove``,
        or pass ``tag_names`` and let those tools resolve names automatically.
        """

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
    def otask_task_tags_list(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List tags currently attached to a task."""

        method = "GET"
        config = _config_factory()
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

        client = _get_client(config)
        task_obj, _, task_err = _load_task_for_tags(client, resolved_ws, task_slug)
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
    def otask_task_tag_add(
        task_slug: str,
        ws_slug: str | None = None,
        tag_ids: list[int] | list[str] | None = None,
        tag_names: list[str] | None = None,
    ) -> dict[str, Any]:
        """Attach one or more existing tags to a task.

        Tags are applied via ``POST /tasks/{slug}/update`` with a full ``tags`` id list.
        Pass ``tag_ids`` and/or ``tag_names`` (resolved through ``otask_tags_list``).
        """

        config = _config_factory()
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

        client = _get_client(config)
        requested_ids, resolve_err = _resolve_requested_tag_ids(
            client,
            resolved_ws,
            tag_ids=tag_ids,
            tag_names=tag_names,
            method="POST",
            endpoint=endpoint,
        )
        if resolve_err is not None:
            return resolve_err

        task_obj, _, task_err = _load_task_for_tags(client, resolved_ws, task_slug)
        if task_err is not None:
            return task_err

        current_ids = extract_tag_ids_from_task(task_obj)
        merged_ids = list(current_ids)
        for tag_id in requested_ids:
            if tag_id not in merged_ids:
                merged_ids.append(tag_id)
        return _update_task_tags(client, resolved_ws, task_slug, merged_ids)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_task_tag_remove(
        task_slug: str,
        ws_slug: str | None = None,
        tag_ids: list[int] | list[str] | None = None,
        tag_names: list[str] | None = None,
    ) -> dict[str, Any]:
        """Detach one or more tags from a task.

        Accepts ``tag_ids`` and/or ``tag_names``. Replaces the task's tag set via
        ``POST /tasks/{slug}/update``.
        """

        config = _config_factory()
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

        client = _get_client(config)
        requested_ids, resolve_err = _resolve_requested_tag_ids(
            client,
            resolved_ws,
            tag_ids=tag_ids,
            tag_names=tag_names,
            method="POST",
            endpoint=endpoint,
        )
        if resolve_err is not None:
            return resolve_err

        task_obj, _, task_err = _load_task_for_tags(client, resolved_ws, task_slug)
        if task_err is not None:
            return task_err

        remaining_ids = [
            tag_id for tag_id in extract_tag_ids_from_task(task_obj) if tag_id not in requested_ids
        ]
        return _update_task_tags(client, resolved_ws, task_slug, remaining_ids)

    @mcp_server.tool(annotations=_ann())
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
    
        body = _compact_params(
            {
                "name": name,
                "color": color if color is not None else DEFAULT_TAG_COLOR,
                "model_type": resolved_model,
            }
        )
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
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

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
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

    @mcp_server.tool(annotations=_ann())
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

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_task_move(
        task_slug: str,
        board_column_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Move an oTask task to a different kanban column."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        update_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
        move_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=move_template)
        move_endpoint = move_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        update_endpoint = update_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        move_body = _compact_params({"board_column_id": board_column_id})
    
        client = _get_client(config)
        try:
            data = client.request(method, move_endpoint, json=move_body)
        except OtaskAPIError as exc:
            if exc.status_code != 404:
                return _normalize_error(exc, method=method, endpoint=move_endpoint)

            get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
            try:
                current_data = client.request("GET", get_endpoint)
            except OtaskAPIError as get_exc:
                return _normalize_error(get_exc, method="GET", endpoint=get_endpoint)

            task_obj = _extract_task_object(current_data)
            merged_body = merge_task_patch_body(task_obj, {"board_column_id": board_column_id})
            try:
                data = client.request("POST", update_endpoint, json=merged_body)
            except OtaskAPIError as update_exc:
                err = _normalize_error(update_exc, method="POST", endpoint=update_endpoint)
                err["hint"] = (
                    "Kanban move endpoint unavailable; tried POST /tasks/{slug}/update with "
                    "merged board_column_id. Verify column id via otask_project_boards_compact_list."
                )
                err["alternative_tool"] = "otask_project_boards_compact_list"
                return err

            result = _normalize_success(method="POST", endpoint=update_endpoint, data=data)
            result["fallback"] = True
            result["fallback_from"] = move_endpoint
            return result

        return _normalize_success(method=method, endpoint=move_endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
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

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_task_set_parent(
        task_slug: str,
        parent_slug: str | None = None,
        parent_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Set the parent task for an oTask task (create subtask relationship).
        Accept parent_slug or parent_id; resolves slug to id automatically."""
    
        method = "POST"
        config = _config_factory()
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
                lookup_endpoint = "/api/v1/ws/{ws_slug}/tasks/{parent_slug}".format(
                    ws_slug=resolved_ws, parent_slug=parent_slug
                )
                client = _get_client(config)
                try:
                    task_data = client.request("GET", lookup_endpoint)
                except OtaskAPIError as exc:
                    return _normalize_error(exc, method="GET", endpoint=lookup_endpoint)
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
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_task_set_reminder(
        task_slug: str,
        remind_at: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Set a reminder on an oTask task.

        ``remind_at`` is mapped to upstream JSON fields ``date`` (and ``time`` when
        an ISO datetime is provided).
        """
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = build_task_reminder_body(remind_at)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            if _reminder_date_validation_error(exc):
                try:
                    data = client.request(method, endpoint, data=body)
                except OtaskAPIError as retry_exc:
                    return _normalize_error(retry_exc, method=method, endpoint=endpoint)
            else:
                return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_task_columns(
        action: str = "list",
        task_column_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List or read task columns (custom board columns) for a workspace.

        ``action`` controls the behaviour:

        - ``list`` (default): return all columns for the workspace.
        - ``read``: return a single column by id (requires ``task_column_id``).
        """
    
        config = _config_factory()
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
            client = _get_client(config)
            try:
                data = client.request(method, endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            return _normalize_success(method=method, endpoint=endpoint, data=data)
    
        # Default: list all columns via POST (oTask filter-style endpoint)
        method = "POST"
        endpoint = base_template.format(ws_slug=resolved_ws)
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    def otask_task_column_create(
        name: str | None = None,
        ws_slug: str | None = None,
        color: str | None = None,
        board_id: int | str | None = None,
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
    
        body = _compact_params({"name": name, "color": color, "board_id": board_id})
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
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

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_task_checklist_change_status(
        task_slug: str,
        checklist_item_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Toggle a task checklist item status."""
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/check/{checklist_item_id}/change-status"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug, checklist_item_id=checklist_item_id)
    
        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_task_update_recurring(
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
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-recurring"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        body = _compact_params(recurring) if recurring else {}
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="recurring body must not be empty")
        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_task_search_within(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Search subtasks/items within a specific task."""
    
        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        if _is_missing(task_slug):
            return _validation_error(method=method, endpoint=endpoint, error="task_slug must not be empty")

        client = _get_client(config)
        try:
            subtasks, _task_obj = _fetch_task_subtasks(client, resolved_ws, task_slug)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        payload = {"count": len(subtasks), "items": subtasks}
        result = _normalize_success(method=method, endpoint=endpoint, data=payload)
        result["source"] = "task_get.subtasks"
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_task_update_picture(
        task_slug: str,
        type: str,
        file_path: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Update the cover picture for a task."""
    
        import mimetypes
        from pathlib import Path as _Path
    
        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update-picture"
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
                data={"type": type},
                files={"file": (filename, file_bytes, content_type)},
            )
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_task_list_get_children(
        ws_slug: str | None = None,
        task_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get child subtasks for the raw detailed list-view workflow.

        Intended as a companion to ``otask_task_list_get`` when reconstructing
        list-view trees. For normal retrieval, resolve candidates with
        ``otask_tasks_compact_list`` and then use targeted ``otask_task_get``.
        """
    
        method = "GET"
        config = _config_factory()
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

        client = _get_client(config)
        try:
            subtasks, _task_obj = _fetch_task_subtasks(client, resolved_ws, task_slug)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        payload = {"count": len(subtasks), "items": subtasks}
        result = _normalize_success(method=method, endpoint=endpoint, data=payload)
        result["source"] = "task_get.subtasks"
        return result

    @mcp_server.tool(annotations=_ann(idi=True))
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
            or name.startswith("otask_tags_")
            or name.startswith("otask_task_column_")
            or name.startswith("otask_task_columns")
            or name.startswith("otask_workspace_")
        )
    }
    return exported
