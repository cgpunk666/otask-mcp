"""Task list/read MCP tools."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from mcp.server.fastmcp import FastMCP

from ..client import OtaskAPIError
from ..server_core import (
    _compact_params,
    _compact_task,
    _do_request,
    _extract_compact_pagination,
    _extract_response_meta,
    _extract_task_items,
    _extract_ws_slug_from_endpoint,
    _is_missing,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._envelopes import (
    build_tasks_list_params,
    clamp_tasks_list_payload,
    first_present,
    strip_task_search_params,
)
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit
from ._pagination import paginate_all as _paginate_all
from ._tasks_helpers import (
    TaskToolsShared,
    build_digest_section,
    collect_task_tool_exports,
    compact_tree_node,
    fetch_task_subtasks,
    finalize_task_list_rows,
    list_tasks_with_search_fallback,
    parse_dt,
    resolve_task_identifier,
    summarize_tree_counts,
    task_done_flag,
    task_has_performer,
    task_in_review,
    task_is_stale,
)
from ._tasks_helpers import (
    ann as _ann,
)
from .compact_output import apply_compact_output as _apply_compact_output


def register_tasks_list_tools(mcp_server: FastMCP, *, shared: TaskToolsShared) -> dict[str, Any]:
    """Register tools; ``shared`` holds ctx and registration-time caches."""

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_tasks_list(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        separate_subtasks: bool | int | str | None = None,
        project: str | int | None = None,
        project_id: str | int | None = None,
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
        f"""List tasks in a workspace with optional filters (raw API payload).

        For token-efficient listing use ``otask_tasks_compact_list``. This tool
        returns full task objects (typically ~89% larger payloads).

        {LIST_PAGINATION_DOC}

        Agent guidance:
        - Prefer ``otask_tasks_compact_list`` for routine triage and browsing.
        - Use this raw endpoint for advanced/debug cases where full upstream
          payload shape is required.
        - Avoid workspace-wide unfiltered scans; scope by project/performer/date.
        - ``search`` maps to the API ``query`` parameter for title/text search.
        - When ``project`` is set (recommended), kanban columns are refreshed from
          the project board API because ``GET /tasks`` may return a stale
          ``board_column_id``. Use ``column_value='done'`` to list completed tasks.
        """

        requested_page_size = limit if limit is not None else per_page
        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        project = first_present(project, project_id)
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
        client = shared.ctx.get_client(config)
        data, err, filter_meta = await list_tasks_with_search_fallback(
            client,
            config,
            method=method,
            endpoint=endpoint,
            params=params,
            project=project,
            search=search,
            date_from=end_at_from,
            date_to=end_at_to,
            column_value=column_value,
            status_id=status_id,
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
    async def otask_tasks_compact_list(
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
        archived: bool = False,
        format: str = "json",
        fields: list[str] | None = None,
        max_items: int | None = None,
    ) -> dict[str, Any]:
        f"""List tasks with server-side filters and return lightweight task records.

        {LIST_PAGINATION_DOC}

        ``date_from`` and ``date_to`` map to oTask deadline filters.
        ``search`` filters by task title (server param + client-side fallback).

        Optional optimizations:
        - ``strict_performer=True``: keep only tasks where ``performer`` is in task performers.
        - ``max_pages``: auto-fetch several pages in one tool call and merge results.
        - ``format``: output format — "json" (default), "compact", or "summary".
        - ``fields``: optional list of field names for projection (e.g. ["slug", "title", "status"]).
        - ``max_items``: cap number of returned items after pagination.
        - ``archived``: when ``True``, return only archived tasks (passes ``status=archive`` to API).
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        method = "GET"
        config = shared.ctx.config_factory()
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
        if archived:
            base_params["status"] = "archive"
        filter_meta: dict[str, Any] = {}

        client = shared.ctx.get_client(config)

        # --- auto_paginate path: delegate to paginate_all helper ---
        if auto_paginate:
            pag_params = dict(base_params)
            # Remove page/per_page from params; paginator manages them
            pag_params.pop("per_page", None)
            pag_params.pop("page", None)

            effective_page_size = per_page if isinstance(per_page, int) and per_page > 0 else 50
            effective_max_pages = max_pages if isinstance(max_pages, int) and max_pages > 0 else 20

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

            all_raw_items, list_meta = await finalize_task_list_rows(
                client,
                config,
                _extract_ws_slug_from_endpoint(endpoint),
                [item for item in all_raw_items if isinstance(item, dict)],
                project=project,
                search=search,
                date_from=date_from,
                date_to=date_to,
                column_value=column_value,
                status_id=status_id,
            )
            filter_meta.update(list_meta)
            if search and not all_raw_items:
                fallback_params = strip_task_search_params(pag_params)
                pag_result, pag_err = await _paginate_all(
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
                    all_raw_items, fallback_meta = await finalize_task_list_rows(
                        client,
                        config,
                        _extract_ws_slug_from_endpoint(endpoint),
                        all_raw_items,
                        project=project,
                        search=search,
                        date_from=date_from,
                        date_to=date_to,
                        column_value=column_value,
                        status_id=status_id,
                    )
                    if all_raw_items:
                        filter_meta["search_refetched"] = True
                        filter_meta.update(fallback_meta)

            items = [_compact_task(task) for task in all_raw_items]
            result = _normalize_success(
                method=method, endpoint=endpoint,
                data={"count": len(items), "items": items},
            )
            result["params"] = _compact_params({**base_params, "page": page, "auto_paginate": True})
            _meta: dict[str, Any] = {
                "pagination": {
                    "pages_fetched": pag_result.get("pages_fetched", 0) if pag_result else 0,
                    "total": pag_result.get("total") if pag_result else None,
                    "truncated": pag_result.get("truncated", False) if pag_result else False,
                },
            }
            if filter_meta:
                _meta.update(filter_meta)
            result["_meta"] = _meta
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

        # Clamp client-side when API ignores per_page (upstream issue).
        # Only clamp when NOT using multi-page auto-pagination via max_pages,
        # since max_pages is explicitly requesting multiple pages to be merged.
        if not auto_paginate and pages_to_fetch <= 1 and isinstance(per_page, int) and per_page > 0:
            if len(all_tasks) > per_page:
                all_tasks = all_tasks[:per_page]

        all_tasks, list_meta = await finalize_task_list_rows(
            client,
            config,
            _extract_ws_slug_from_endpoint(endpoint),
            all_tasks,
            project=project,
            search=search,
            date_from=date_from,
            date_to=date_to,
            column_value=column_value,
            status_id=status_id,
        )
        filter_meta.update(list_meta)
        if search and not all_tasks:
            fallback_base_params = strip_task_search_params(base_params)
            fallback_tasks: list[dict[str, Any]] = []
            for idx in range(pages_to_fetch):
                current_page = (start_page + idx) if start_page is not None else None
                fallback_params = _compact_params({**fallback_base_params, "page": current_page})
                fallback_data, fallback_err = await _do_request(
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
            all_tasks, fallback_meta = await finalize_task_list_rows(
                client,
                config,
                _extract_ws_slug_from_endpoint(endpoint),
                fallback_tasks,
                project=project,
                search=search,
                date_from=date_from,
                date_to=date_to,
                column_value=column_value,
                status_id=status_id,
            )
            if all_tasks:
                filter_meta["search_refetched"] = True
                filter_meta.update(fallback_meta)

        items = [_compact_task(task) for task in all_tasks]
        pagination: dict[str, Any] = dict(pagination_last)
        pagination["fetched_pages"] = fetched_pages
        compact_data: dict[str, Any] = {
            "count": len(items),
            "items": items,
        }
        if include_raw:
            compact_data["raw"] = all_raw_pages if pages_to_fetch > 1 else (all_raw_pages[0] if all_raw_pages else None)

        result = _normalize_success(method=method, endpoint=endpoint, data=compact_data)
        result["params"] = _compact_params({**base_params, "page": page})
        _meta_single: dict[str, Any] = {"meta": meta_last, "pagination": pagination}
        if filter_meta:
            _meta_single.update(filter_meta)
        result["_meta"] = _meta_single
        return _apply_compact_output(result, format=format, fields=fields, max_items=max_items)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_tasks_for_member(
        performer: int | str | None = None,
        user_id: int | str | None = None,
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
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        performer = first_present(performer, user_id)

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
                result = await _resolve_member(performer_query, resolved_ws, config=config)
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
            client = shared.ctx.get_client(config)
            data, err = await _do_request(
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
                    "aggregates": {"by_project": by_project, "by_column": by_column},
                },
            )
            out["_meta"] = {
                "meta": _extract_response_meta(data),
                "pagination": {
                    **_extract_compact_pagination(data),
                    "truncated": len(items) > len(limited_items),
                },
            }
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
        compact = await otask_tasks_compact_list(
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
                "aggregates": {"by_project": by_project_compact, "by_column": by_column_compact},
            },
        )
        out["_meta"] = {
            "meta": data_dict.get("meta", {}),
            "pagination": pagination_data,
        }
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
    async def otask_task_get(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Fetch an oTask task by slug."""

        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint, ws_slug=resolved_ws)

        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_tasks_digest(
        ws_slug: str | None = None,
        limit_per_section: int = 20,
        project: str | int | None = None,
        performer: str | int | None = None,
        include_raw: bool = False,
    ) -> dict[str, Any]:
        """Return bounded digest slices for overdue/unassigned/review/stale tasks."""

        method = "GET"
        config = shared.ctx.config_factory()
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
        client = shared.ctx.get_client(config)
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

        tasks = _extract_task_items(data)
        tasks, _digest_meta = await finalize_task_list_rows(
            client,
            config,
            resolved_ws,
            tasks,
            project=project,
        )
        now_utc = datetime.now(UTC)
        overdue = [
            task for task in tasks if (dt := parse_dt(task.get("end_at") or task.get("localtz_end_at"))) is not None and dt < now_utc
        ]
        no_performer = [task for task in tasks if not task_has_performer(task)]
        in_review = [task for task in tasks if task_in_review(task)]
        stale = [task for task in tasks if task_is_stale(task, now_utc=now_utc)]

        payload = {
            "scope": _compact_params({"project": project, "performer": performer}),
            "limit_per_section": limit_per_section,
            "total_tasks_scanned": len(tasks),
            "overdue": build_digest_section(overdue, limit=limit_per_section, include_raw=include_raw),
            "no_performer": build_digest_section(no_performer, limit=limit_per_section, include_raw=include_raw),
            "in_review": build_digest_section(in_review, limit=limit_per_section, include_raw=include_raw),
            "stale": build_digest_section(stale, limit=limit_per_section, include_raw=include_raw),
        }
        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_tree(
        task_slug: str | None = None,
        task_id: int | str | None = None,
        project_slug: str | None = None,
        depth: int = 2,
        compact: bool = True,
        include_done: bool = True,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Build a bounded task/subtask tree with compact deterministic output.

        Provide ``task_slug`` or ``task_id`` for a single-root tree, or
        ``project_slug`` to return a forest of all root-level task trees.
        """
        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get-children"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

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

        client = shared.ctx.get_client(config)

        # Shared tree-building visitor
        async def _visit(node_task: dict[str, Any], remaining_depth: int, visited: set[str]) -> dict[str, Any]:
            node_slug = str(node_task.get("slug") or node_task.get("id") or "")
            node = compact_tree_node(node_task, include_raw=not compact)
            if remaining_depth <= 1 or not node_slug:
                return node

            if node_slug in visited:
                return node
            visited.add(node_slug)

            try:
                children_data = await client.request(method, endpoint, json={"task_slug": node_slug})
                child_tasks = _extract_task_items(children_data)
            except OtaskAPIError:
                try:
                    child_tasks, _ = await fetch_task_subtasks(client, resolved_ws, node_slug)
                except OtaskAPIError:
                    visited.discard(node_slug)
                    return node
            children_nodes: list[dict[str, Any]] = []
            for child_task in child_tasks:
                if not include_done and task_done_flag(child_task):
                    continue
                children_nodes.append(await _visit(child_task, remaining_depth - 1, visited))

            children_nodes.sort(key=lambda item: (str(item.get("slug") or ""), str(item.get("id") or "")))
            node["children"] = children_nodes
            visited.discard(node_slug)
            return node

        # ---- project_slug branch: forest of root trees ----
        if project_slug is not None and task_slug is None and task_id is None:
            tasks_endpoint = f"/api/v1/ws/{resolved_ws}/projects/{project_slug}/tasks"
            tasks_data, tasks_err = await _do_request(
                client, config, "GET", tasks_endpoint,
                ws_slug=_extract_ws_slug_from_endpoint(tasks_endpoint),
            )
            if tasks_err is not None:
                return tasks_err

            all_tasks = _extract_task_items(tasks_data)
            root_tasks = [
                task for task in all_tasks
                if isinstance(task, dict) and task.get("parent_id") is None
            ]

            forest: list[dict[str, Any]] = []
            total_counters: dict[str, int] = {"total": 0, "done": 0, "open": 0, "overdue": 0}

            for root_task in root_tasks:
                visited: set[str] = set()
                tree = await _visit(root_task, depth, visited)
                forest.append(tree)
                counters = summarize_tree_counts(tree)
                for key in total_counters:
                    total_counters[key] = total_counters.get(key, 0) + counters.get(key, 0)

            payload = {
                "forest": forest,
                "root_count": len(forest),
                "depth": depth,
                "compact": compact,
                "include_done": include_done,
                "counters": total_counters,
            }
            return _normalize_success(method=method, endpoint=tasks_endpoint, data=payload)

        # ---- task_slug / task_id branch: single-root tree ----
        resolved_task_ref, id_err = await resolve_task_identifier(
            task_slug,
            task_id,
            method=method,
            endpoint=endpoint,
            client=client,
            ws_slug=resolved_ws,
        )
        if id_err is not None:
            return id_err
        assert resolved_task_ref is not None
        task_slug = resolved_task_ref

        root_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
        root_data, err = await _do_request(client, config, "GET", root_endpoint, ws_slug=resolved_ws)

        if err is not None:
            return err

        root_item: dict[str, Any] | None = None
        if isinstance(root_data, dict):
            if any(key in root_data for key in ("id", "slug", "name", "title")):
                root_item = root_data
            else:
                nested_items = _extract_task_items(root_data)
                if nested_items:
                    root_item = nested_items[0]
                else:
                    data_value = root_data.get("data")
                    if isinstance(data_value, dict):
                        root_item = data_value

        if root_item is None:
            return _validation_error(
                method="GET",
                endpoint=root_endpoint,
                error="Root task payload is missing or unsupported",
            )

        seen: set[str] = set()
        tree = await _visit(root_item, depth, seen)
        counters = summarize_tree_counts(tree)
        payload = {
            "root": tree,
            "depth": depth,
            "compact": compact,
            "include_done": include_done,
            "counters": counters,
        }
        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    # ── Paginated task list endpoints ────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_list_get(
        ws_slug: str | None = None,
        project_id: int | str | None = None,
        query: str | None = None,
        page: int | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """Paginated task list fetch using the POST list/get endpoint.

        Returns the first page of tasks with pagination metadata.
        ``page`` and ``limit`` control pagination (default page=1, limit=50).
        ``project_id`` scopes results to a project; ``query`` filters by title/text.
        Use ``otask_task_list_get_more`` with the returned cursor for subsequent pages.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        body: dict[str, Any] = {}
        if project_id is not None:
            body["project_id"] = project_id
        if query is not None:
            body["query"] = query
        if page is not None:
            body["page"] = page
        else:
            body["page"] = 1
        if limit is not None:
            body["limit"] = limit
        else:
            body["limit"] = 50

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_list_get_more(
        cursor: str,
        ws_slug: str | None = None,
        project_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Fetch the next page of paginated task results using a cursor.

        ``cursor`` is the pagination cursor returned by ``otask_task_list_get``.
        ``project_id`` must match the original request if it was provided.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get-more"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(cursor):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="cursor is required",
                missing_fields=["cursor"],
            )

        body: dict[str, Any] = {"cursor": cursor}
        if project_id is not None:
            body["project_id"] = project_id

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_list_get_children(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Fetch the direct children of a task via the paginated list/get-children endpoint.

        ``task_slug`` is the slug (or id) of the parent task.
        Returns the direct subtask children without recursive expansion.
        For recursive tree building, use ``otask_task_tree`` instead.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/list/get-children"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(task_slug):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="task_slug is required",
                missing_fields=["task_slug"],
            )

        body: dict[str, Any] = {"task_slug": task_slug}
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return collect_task_tool_exports(locals())
