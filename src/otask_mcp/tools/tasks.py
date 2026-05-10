"""Task-domain MCP tools registration for oTask."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from mcp.server.fastmcp import FastMCP

from ..config import OtaskConfig
from mcp.types import ToolAnnotations as _TA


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
            return current
        return {}

    def _extract_created_task_identity(payload: Any) -> tuple[str | None, int | str | None]:
        """Extract created task slug/id from heterogeneous nested create responses."""

        if not isinstance(payload, dict):
            return (None, None)

        def _pick(dct: dict[str, Any]) -> tuple[str | None, int | str | None]:
            slug_raw = dct.get("slug")
            child_slug = str(slug_raw).strip() if isinstance(slug_raw, str) and str(slug_raw).strip() else None
            child_id = dct.get("id")
            return child_slug, child_id

        for container in (
            payload,
            payload.get("data") if isinstance(payload.get("data"), dict) else None,
            payload.get("task") if isinstance(payload.get("task"), dict) else None,
            payload.get("item") if isinstance(payload.get("item"), dict) else None,
            payload.get("result") if isinstance(payload.get("result"), dict) else None,
        ):
            if not isinstance(container, dict):
                continue
            slug, child_id = _pick(container)
            if slug:
                return slug, child_id

        stack: list[Any] = [payload]
        seen: set[int] = set()
        slugless_id: int | str | None = None
        max_nodes = 128
        while stack and max_nodes > 0:
            max_nodes -= 1
            node = stack.pop()
            node_id = id(node)
            if node_id in seen:
                continue
            seen.add(node_id)
            if isinstance(node, dict):
                slug, child_id = _pick(node)
                if slug:
                    return slug, child_id
                if slugless_id is None and child_id is not None:
                    slugless_id = child_id
                for value in node.values():
                    if isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(node, list):
                for item in node:
                    if isinstance(item, (dict, list)):
                        stack.append(item)

        return None, slugless_id

    board_column_cache: dict[tuple[str, str], int | str] = {}

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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
        auto_paginate: bool = False,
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
            return result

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
        task_slug: str,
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

        if _is_missing(task_slug):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="task_slug must not be empty",
                field="task_slug",
            )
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
            except OtaskAPIError:
                visited.discard(node_slug)
                return node

            child_tasks = _extract_task_items(children_data)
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
        performers: list[int] | list[str] | None = None,
    ) -> dict[str, Any]:
        """Create an oTask task after validating required fields locally.
    
        Only ``name`` is required. ``board_id``, ``board_column_id``, and
        ``end_at`` are optional — many oTask projects use simple task lists
        without kanban boards. When ``board_id`` is provided but
        ``board_column_id`` is not, the first column of the board is used
        automatically (fetched via the project boards endpoint).
    
        ``project_id`` accepts either a UUID string or an integer.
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
    
        # --- Normalize project_id (UUID or integer) ---
        normalized_project_id = project_id
        if project_id is not None and isinstance(project_id, str):
            try:
                normalized_project_id = int(project_id)
            except ValueError:
                # Looks like a UUID — pass it through as-is
                pass
    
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
        custom_fields: dict[str, Any] | list[Any] | None = None,
        performers: list[int] | list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a subtask and link it to a parent task in one call.

        Combines task creation + parent linking. ``name`` and ``parent_slug`` are required.
        The child task inherits the parent's project if ``project_id`` is not specified.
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

        project_inherited = False

        # --- If project_id not given, inherit from parent task ---
        resolved_project_id = project_id
        if project_id is None:
            parent_lookup = "/api/v1/ws/{ws_slug}/tasks/{slug}".format(
                ws_slug=resolved_ws, slug=parent_slug
            )
            client = _get_client(config)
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
                    resolved_project_id = _pid
                    project_inherited = True

        # --- Normalize project_id (UUID or integer) ---
        normalized_project_id = resolved_project_id
        if resolved_project_id is not None and isinstance(resolved_project_id, str):
            try:
                normalized_project_id = int(resolved_project_id)
            except ValueError:
                pass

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
        client = _get_client(config)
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
        task_slug: str,
        name: str | None = None,
        description: str | None = None,
        priority_id: int | str | None = None,
        performers: list[int] | list[str] | None = None,
        end_at: str | None = None,
        board_column_id: int | str | None = None,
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
        **performers**: array of user_id integers from ``otask_members_list``.
        """

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        # Validate: at least one updatable field must be provided
        provided_fields = _compact_params(
            {
                "name": name,
                "description": description,
                "priority_id": priority_id,
                "performers": performers,
                "end_at": end_at,
                "board_column_id": board_column_id,
            }
        )
        if not provided_fields:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="At least one field to patch must be provided (name, description, priority_id, performers, end_at, or board_column_id)",
            )

        client = _get_client(config)

        if merge:
            # Step 1: GET current task state
            get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
            try:
                current_data = client.request("GET", get_endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method="GET", endpoint=get_endpoint)

            # Step 2: Extract current values from response
            task_obj = _extract_task_object(current_data)

            # Extract current performers as list of ids
            current_performers_raw = task_obj.get("performers")
            current_performers: list[int] = []
            if isinstance(current_performers_raw, list):
                for p in current_performers_raw:
                    if isinstance(p, dict) and p.get("id") is not None:
                        pid = p["id"]
                        if isinstance(pid, int):
                            current_performers.append(pid)
                        elif isinstance(pid, str) and pid.isdigit():
                            current_performers.append(int(pid))

            # Extract current priority_id
            current_priority_raw = task_obj.get("priority")
            current_priority_id: int | str | None = None
            if isinstance(current_priority_raw, dict):
                current_priority_id = current_priority_raw.get("id")
            elif current_priority_raw is not None:
                current_priority_id = current_priority_raw

            # Extract current board_column_id
            current_column_id: int | str | None = None
            # Try nested object fields first (board_column, column, status, statuses_options)
            for _field in ("board_column", "column", "status", "statuses_options"):
                _raw = task_obj.get(_field)
                if isinstance(_raw, dict) and _raw.get("id") is not None:
                    current_column_id = _raw["id"]
                    break
                elif isinstance(_raw, (int, str)) and _raw is not None:
                    current_column_id = _raw
                    break
            # Fallback to direct scalar fields
            if current_column_id is None:
                current_column_id = (
                    task_obj.get("board_column_id")
                    or task_obj.get("column_id")
                    or task_obj.get("status_id")
                )

            # Build previous_values for meta
            previous_values: dict[str, Any] = {}
            if "name" in provided_fields:
                previous_values["name"] = task_obj.get("name")
            if "description" in provided_fields:
                previous_values["description"] = task_obj.get("description")
            if "priority_id" in provided_fields:
                previous_values["priority_id"] = current_priority_id
            if "performers" in provided_fields:
                previous_values["performers"] = current_performers
            if "end_at" in provided_fields:
                previous_values["end_at"] = task_obj.get("end_at")
            if "board_column_id" in provided_fields:
                previous_values["board_column_id"] = current_column_id

            # Step 3: Build merged body (current values + overrides)
            merged_performers = performers if performers is not None else current_performers
            # Normalize performers to list of ints
            normalized_performers: list[int] = []
            for p in merged_performers:
                if isinstance(p, int):
                    normalized_performers.append(p)
                elif isinstance(p, str) and p.isdigit():
                    normalized_performers.append(int(p))

            body: dict[str, Any] = {
                "name": name if name is not None else task_obj.get("name"),
                "description": description if description is not None else task_obj.get("description"),
                "priority_id": priority_id if priority_id is not None else current_priority_id,
                "performers": normalized_performers,
                "end_at": end_at if end_at is not None else task_obj.get("end_at"),
                "board_column_id": board_column_id if board_column_id is not None else current_column_id,
            }

            # Include project_id and board_id from current task if present
            if task_obj.get("project_id") is not None:
                body["project_id"] = task_obj["project_id"]
            elif isinstance(task_obj.get("project"), dict) and task_obj["project"].get("id") is not None:
                body["project_id"] = task_obj["project"]["id"]

            if task_obj.get("board_id") is not None:
                body["board_id"] = task_obj["board_id"]

            # Remove None values from the body
            body = _compact_params(body)

            # Step 4: Send the merged update
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)

            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {
                "changed_fields": list(provided_fields.keys()),
                "previous_values": previous_values,
                "merge": True,
            }
            return result

        else:
            # merge=False: send only provided fields directly
            body = provided_fields
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result["_meta"] = {
                "changed_fields": list(provided_fields.keys()),
                "merge": False,
            }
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

        # Some oTask installations reject partial updates without name (422).
        # Keep backward compatibility by auto-merging current name when absent.
        merged_name = False
        if "name" not in body:
            get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
            client = _get_client(config)
            try:
                current_data = client.request("GET", get_endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method="GET", endpoint=get_endpoint)

            task_obj = _extract_task_object(current_data)
            current_name = task_obj.get("name")
            if isinstance(current_name, str) and current_name.strip():
                body["name"] = current_name
                merged_name = True

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        if merged_name:
            result["_meta"] = {"merge": True, "auto_merged_fields": ["name"]}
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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

    @mcp_server.tool(annotations=_ann())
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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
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
    
        body = _compact_params({"name": name, "color": color, "model_type": resolved_model})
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

    @mcp_server.tool(annotations=_ann())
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

    @mcp_server.tool(annotations=_ann(idi=True))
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
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/search"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
    
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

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
            if exc.status_code == 404 and task_slug:
                fallback_method = "GET"
                fallback_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}/search"
                try:
                    fallback_data = client.request(fallback_method, fallback_endpoint)
                    result = _normalize_success(method=method, endpoint=endpoint, data=fallback_data)
                    result["fallback"] = True
                    result["fallback_endpoint"] = fallback_endpoint
                    return result
                except OtaskAPIError:
                    pass
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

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
            or name.startswith("otask_task_column_")
            or name.startswith("otask_task_columns")
            or name.startswith("otask_workspace_")
        )
    }
    return exported
