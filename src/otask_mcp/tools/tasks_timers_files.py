"""Task timers, files, calendar MCP tools."""

from __future__ import annotations

from datetime import UTC, datetime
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
    build_interval_add_body,
    build_task_reminder_body_variants,
)
from ._tasks_helpers import (
    TaskToolsShared,
    collect_task_tool_exports,
    extract_task_object,
    fetch_task_subtasks,
    normalize_reminder_set_error,
    reminder_date_validation_error,
)
from ._tasks_helpers import (
    ann as _ann,
)


def register_tasks_timers_files_tools(mcp_server: FastMCP, *, shared: TaskToolsShared) -> dict[str, Any]:
    """Register tools; ``shared`` holds ctx and registration-time caches."""

    @mcp_server.tool(annotations=_ann())
    async def otask_task_timer_start(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Start the timer on an oTask task."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/start-timer"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_timer_stop(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Stop the timer on an oTask task."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/stop-timer"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_intervals(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """Get time tracking intervals for an oTask task."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/get"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_interval_add(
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
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        resolved_user_id = user_id
        if resolved_user_id is None:
            get_endpoint = f"/api/v1/ws/{resolved_ws}/tasks/{task_slug}"
            client = shared.ctx.get_client(config)
            try:
                current_data = await client.request("GET", get_endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method="GET", endpoint=get_endpoint)
            task_obj = extract_task_object(current_data)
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
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_files_list(task_slug: str, ws_slug: str | None = None) -> dict[str, Any]:
        """List files attached to an oTask task."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/get"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_file_upload(
        task_slug: str,
        file_path: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Upload a local file to an oTask task."""

        import mimetypes
        from pathlib import Path as _Path

        method = "POST"
        config = shared.ctx.config_factory()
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

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(
                method,
                endpoint,
                files={"file": (filename, file_bytes, content_type)},
            )
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_calendar(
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
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/calendar"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"date_from": date_from, "date_to": date_to}) or None
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, params=params)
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
                data = await client.request("GET", fallback_endpoint, params=fallback_params)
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

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_set_reminder(
        task_slug: str,
        remind_at: str | None = None,
        date: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Set a reminder on an oTask task.

        Pass ``remind_at`` (ISO datetime/date) or ``date`` (YYYY-MM-DD). Both map to
        upstream field ``date`` (``d.m.Y`` preferred, ISO retried) and ``time`` when
        an ISO datetime is provided.

        Note: the upstream reminder endpoint may return 422 for certain date formats.
        This tool retries with 4 transport/format combinations and returns detailed
        diagnostics on failure.
        """

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        effective = (date or remind_at or "").strip()
        if not effective:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="remind_at or date is required",
                field="remind_at",
            )

        body_variants = build_task_reminder_body_variants(effective)
        strategies: list[tuple[str, str, dict[str, str]]] = [
            ("form", "dmy", body_variants["dmy"]),
            ("form", "iso", body_variants["iso"]),
            ("json", "dmy", body_variants["dmy"]),
            ("json", "iso", body_variants["iso"]),
        ]

        client = shared.ctx.get_client(config)
        attempts: list[dict[str, Any]] = []
        last_date_exc: OtaskAPIError | None = None
        for transport, fmt, body in strategies:
            try:
                if transport == "form":
                    data = await client.request(method, endpoint, data=body)
                else:
                    data = await client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                attempts.append(
                    {
                        "transport": transport,
                        "format": fmt,
                        "body": body,
                        "status_code": exc.status_code,
                    }
                )
                if reminder_date_validation_error(exc):
                    last_date_exc = exc
                    continue
                return _normalize_error(exc, method=method, endpoint=endpoint)
            else:
                result = _normalize_success(method=method, endpoint=endpoint, data=data)
                result["_meta"] = {
                    "remind_at": effective,
                    "request_body": body,
                    "transport": transport,
                    "date_format": fmt,
                }
                return result

        if last_date_exc is not None:
            return normalize_reminder_set_error(
                last_date_exc,
                method=method,
                endpoint=endpoint,
                remind_at=effective,
                body_variants=body_variants,
                attempts=attempts,
                normalize_error=_normalize_error,
            )
        return _validation_error(
            method=method,
            endpoint=endpoint,
            error="Failed to set reminder",
            field="remind_at",
        )

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_remove_reminder(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Remove a reminder from an oTask task."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_month_calendar(
        month: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get monthly task calendar for an oTask workspace (format: YYYY-MM)."""

        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/month-calendar"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"month": month})

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, params=params or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_search_within(
        task_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Search subtasks/items within a specific task."""

        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        if _is_missing(task_slug):
            return _validation_error(method=method, endpoint=endpoint, error="task_slug must not be empty")

        client = shared.ctx.get_client(config)
        try:
            subtasks, _task_obj = await fetch_task_subtasks(client, resolved_ws, task_slug)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        payload = {"count": len(subtasks), "items": subtasks}
        result = _normalize_success(method=method, endpoint=endpoint, data=payload)
        result["source"] = "task_get.subtasks"
        return result

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_media_download(
        task_slug: str,
        media_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get download info for a media attachment on a task."""

        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/media/{media_slug}/download"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug, media_slug=media_slug)

        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_update_picture(
        task_slug: str,
        type: str,
        file_path: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Update the cover picture for a task."""

        import mimetypes
        from pathlib import Path as _Path

        method = "POST"
        config = shared.ctx.config_factory()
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

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(
                method,
                endpoint,
                data={"type": type},
                files={"file": (filename, file_bytes, content_type)},
            )
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_task_move_calendar(
        task_slug: str,
        ws_slug: str | None = None,
        date: str | None = None,
    ) -> dict[str, Any]:
        """Move a task to a different date on the calendar."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move-calendar"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        body = _compact_params({"date": date})
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_attach_from_url(
        task_slug: str,
        url: str,
        name: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Download a file from a URL and attach it to an oTask task."""
        import mimetypes
        from urllib.parse import unquote as _unquote
        from urllib.parse import urlparse as _urlparse

        import httpx as _httpx

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)

        # Download file from URL
        try:
            async with _httpx.AsyncClient(timeout=120.0, follow_redirects=True) as dl_client:
                dl_resp = await dl_client.get(url)
                dl_resp.raise_for_status()
        except _httpx.HTTPError as exc:
            status_code: int | None = None
            if isinstance(exc, _httpx.HTTPStatusError):
                status_code = exc.response.status_code
            return _normalize_error(
                OtaskAPIError(
                    status_code=status_code,
                    method="GET",
                    path=url,
                    message=f"Failed to download file from URL: {exc}",
                ),
                method="GET",
                endpoint=url,
            )

        file_bytes = dl_resp.content
        if not file_bytes:
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Downloaded file is empty",
            )

        # Determine filename: explicit name > Content-Disposition > URL basename
        if name:
            filename = name
        else:
            disposition = dl_resp.headers.get("content-disposition", "")
            if "filename=" in disposition:
                # Extract filename from Content-Disposition
                parts = disposition.split("filename=")
                if len(parts) > 1:
                    filename = parts[1].split(";")[0].strip(' "')
                else:
                    filename = _unquote(_urlparse(url).path.split("/")[-1]) or "downloaded_file"
            else:
                filename = _unquote(_urlparse(url).path.split("/")[-1]) or "downloaded_file"
            if not filename or filename == "/":
                filename = "downloaded_file"

        content_type = dl_resp.headers.get(
            "content-type",
            mimetypes.guess_type(filename)[0] or "application/octet-stream",
        )

        client = shared.ctx.get_client(config)
        try:
            data = await client.request(
                method,
                endpoint,
                files={"file": (filename, file_bytes, content_type)},
            )
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return collect_task_tool_exports(locals())
