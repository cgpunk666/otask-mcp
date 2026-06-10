"""Post-1.6.0 catalog gap closure — async tools for deferred API endpoints."""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from ..client import OtaskAPIError
from ..context import ToolContext
from ..server_core import (
    _compact_params,
    _do_request,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit
from ._tasks_helpers import TaskToolsShared, collect_task_tool_exports
from ._tasks_helpers import ann as _ann


def _ctx_ann(ro: bool = False, de: bool = False, idi: bool = False) -> _TA:
    return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=True)


async def _simple(
    ctx: ToolContext,
    *,
    method: str,
    endpoint_template: str,
    ws_slug: str | None = None,
    path_params: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    files: Any | None = None,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    config = ctx.config_factory()
    resolved_ws = _resolve_ws_slug(config, ws_slug)
    fmt: dict[str, str] = {"ws_slug": resolved_ws or ""}
    if path_params:
        fmt.update(path_params)
    if not resolved_ws and "{ws_slug}" in endpoint_template:
        return _missing_ws_error(method=method, endpoint=endpoint_template)
    endpoint = endpoint_template.format(**fmt)
    client = ctx.get_client(config)
    try:
        payload = await client.request(
            method,
            endpoint,
            params=params,
            json=json_body,
            files=files,
            data=data,
        )
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=endpoint)
    return _normalize_success(method=method, endpoint=endpoint, data=payload)


def register_post160_ctx_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Workspace/project/finance/storage/article gaps (ToolContext)."""

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_projects_grouped_by_manager(
        ws_slug: str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        f"""List projects grouped by manager columns (manager kanban UI).

        {LIST_PAGINATION_DOC}
        """

        page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
        params = _compact_params({"page": page, "per_page": per_page})
        return await _simple(
            ctx,
            method="GET",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/grouped-by-manager",
            ws_slug=ws_slug,
            params=params or None,
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_projects_grouped_by_manager_load_more(
        ws_slug: str | None = None,
        column_id: int | str | None = None,
        page: int | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Load more projects for a manager kanban column."""

        body = dict(json_body or {})
        if column_id is not None:
            body.setdefault("column_id", column_id)
        if page is not None:
            body.setdefault("page", page)
        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/grouped-by-manager/load-more",
            ws_slug=ws_slug,
            json_body=_compact_params(body) or None,
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_projects_import(
        ws_slug: str | None = None,
        file_path: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Import projects from a file (pass ``file_path`` or ``json_body`` for API-specific fields)."""

        if file_path:
            local = Path(file_path)
            if not local.is_file():
                return _validation_error(
                    method="POST",
                    endpoint="/api/v1/ws/{ws_slug}/projects/import",
                    error=f"File not found: {file_path}",
                )
            filename = local.name
            content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            return await _simple(
                ctx,
                method="POST",
                endpoint_template="/api/v1/ws/{ws_slug}/projects/import",
                ws_slug=ws_slug,
                files={"file": (filename, local.read_bytes(), content_type)},
                data=_compact_params(json_body or {}),
            )
        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/import",
            ws_slug=ws_slug,
            json_body=json_body,
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_change_position(
        project_slug: str,
        position: int | str | None = None,
        folder_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Change sort position of a project and/or move it to a sidebar folder."""

        return await _simple(
            ctx,
            method="PUT",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/change-position",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
            json_body=_compact_params({"position": position, "folder_id": folder_id}),
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_move_kanban(
        project_slug: str,
        kanban_column_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Move a project into a workspace project kanban column."""

        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/move-kanban",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
            json_body=_compact_params({"kanban_column_id": kanban_column_id, "column_id": kanban_column_id}),
        )

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_project_files_summary(
        project_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List project files for the project summary panel."""

        return await _simple(
            ctx,
            method="GET",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/files",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_boards_change_position(
        project_slug: str,
        board_positions: list[dict[str, Any]] | dict[str, Any],
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Reorder boards within a project."""

        body = board_positions if isinstance(board_positions, dict) else {"boards": board_positions}
        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/change-position",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
            json_body=body,
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_media_download_generate(
        project_slug: str,
        media_slugs: list[str] | None = None,
        ws_slug: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Generate a bulk download for project media files/folders."""

        body = dict(json_body or {})
        if media_slugs:
            body.setdefault("media", media_slugs)
        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/media/mediaDownloadGenerate",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
            json_body=_compact_params(body) or None,
        )

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_project_media_item(
        project_slug: str,
        media_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Browse a single project media folder or file metadata."""

        return await _simple(
            ctx,
            method="GET",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media_slug}",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug, "media_slug": media_slug},
        )

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_project_media_download(
        project_slug: str,
        media_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get download URL/info for a project media file."""

        return await _simple(
            ctx,
            method="GET",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media_slug}/download",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug, "media_slug": media_slug},
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_media_rename(
        project_slug: str,
        media_slug: str,
        name: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Rename a project media file or folder."""

        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media_slug}/editname",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug, "media_slug": media_slug},
            json_body={"name": name},
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_media_upload(
        project_slug: str,
        media_slug: str,
        file_path: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Upload a file into a project media folder."""

        local = Path(file_path)
        if not local.is_file():
            return _validation_error(
                method="POST",
                endpoint="/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media_slug}/upload",
                error=f"File not found: {file_path}",
            )
        filename = local.name
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        if not resolved_ws:
            return _missing_ws_error(method="POST", endpoint="/api/v1/ws/{ws_slug}/projects/.../upload")
        endpoint = (
            f"/api/v1/ws/{resolved_ws}/projects/{project_slug}/media/{media_slug}/upload"
        )
        client = ctx.get_client(config)
        try:
            data = await client.request(
                "POST",
                endpoint,
                files={"file": (filename, local.read_bytes(), content_type)},
            )
        except OtaskAPIError as exc:
            return _normalize_error(exc, method="POST", endpoint=endpoint)
        return _normalize_success(method="POST", endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_notes_reorder(
        project_slug: str,
        note_slugs: list[str],
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Reorder project notes (block notebooks)."""

        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/update-list",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
            json_body={"notes": note_slugs},
        )

    @mcp_server.tool(annotations=_ctx_ann(idi=True))
    async def otask_project_note_update_pinned(
        project_slug: str,
        note_slug: str,
        pinned: bool = True,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Pin or unpin a project note."""

        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/update-pinned",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug, "note_slug": note_slug},
            json_body={"pinned": pinned},
        )

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_project_note_pdf_download(
        project_slug: str,
        note_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Export a project note to PDF (download metadata/URL)."""

        return await _simple(
            ctx,
            method="GET",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/notes/{note_slug}/pdf/download",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug, "note_slug": note_slug},
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_application_create(
        project_slug: str,
        name: str,
        ws_slug: str | None = None,
        url: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a project application widget entry."""

        body = dict(json_body or {})
        body.setdefault("name", name)
        if url:
            body.setdefault("url", url)
        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/applications",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
            json_body=_compact_params(body),
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_application_update(
        project_slug: str,
        application_slug: str,
        ws_slug: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update a project application widget."""

        if not json_body:
            return _validation_error(
                method="PUT",
                endpoint="/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}",
                error="json_body must not be empty",
            )
        return await _simple(
            ctx,
            method="PUT",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug, "application_slug": application_slug},
            json_body=json_body,
        )

    @mcp_server.tool(annotations=_ctx_ann(de=True))
    async def otask_project_application_delete(
        project_slug: str,
        application_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a project application widget."""

        return await _simple(
            ctx,
            method="DELETE",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug, "application_slug": application_slug},
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_application_change_position(
        project_slug: str,
        application_slugs: list[str],
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Reorder project application widgets."""

        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/change-position",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
            json_body={"applications": application_slugs},
        )

    @mcp_server.tool(annotations=_ctx_ann(idi=True))
    async def otask_project_application_update_pinned(
        project_slug: str,
        application_slug: str,
        pinned: bool = True,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Pin or unpin a project application widget."""

        return await _simple(
            ctx,
            method="POST",
            endpoint_template=(
                "/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/"
                "{application_slug}/update-pinned"
            ),
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug, "application_slug": application_slug},
            json_body={"pinned": pinned},
        )

    @mcp_server.tool(annotations=_ctx_ann(de=True))
    async def otask_project_tasks_bulk_destroy(
        project_slug: str,
        task_slugs: list[str],
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Bulk-delete tasks on a project."""

        return await _simple(
            ctx,
            method="DELETE",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks/destroy",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
            json_body={"tasks": task_slugs},
        )

    @mcp_server.tool(annotations=_ctx_ann(de=True))
    async def otask_project_payments_bulk_destroy(
        project_slug: str,
        payment_slugs: list[str],
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Bulk-delete payments on a project."""

        return await _simple(
            ctx,
            method="DELETE",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/destroy",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug},
            json_body={"payments": payment_slugs},
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_project_payment_update(
        project_slug: str,
        payment_slug: str,
        ws_slug: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update a payment attached to a project."""

        if not json_body:
            return _validation_error(
                method="POST",
                endpoint="/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/{payment_slug}/update",
                error="json_body must not be empty",
            )
        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/projects/{project_slug}/payments/{payment_slug}/update",
            ws_slug=ws_slug,
            path_params={"project_slug": project_slug, "payment_slug": payment_slug},
            json_body=json_body,
        )

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_article_children(
        article_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List child articles under a knowledge-base article."""

        return await _simple(
            ctx,
            method="GET",
            endpoint_template="/api/v1/ws/{ws_slug}/articles/{article_slug}/children",
            ws_slug=ws_slug,
            path_params={"article_slug": article_slug},
        )

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_payments_members(ws_slug: str | None = None) -> dict[str, Any]:
        """List workspace members for payment assignment pickers."""

        return await _simple(
            ctx,
            method="GET",
            endpoint_template="/api/v1/ws/{ws_slug}/payments/members",
            ws_slug=ws_slug,
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_storage_media_download_generate(
        media_slugs: list[str],
        ws_slug: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Generate a zip download for multiple storage files/folders."""

        body = dict(json_body or {})
        body.setdefault("media", media_slugs)
        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/storages/media/download-generate",
            ws_slug=ws_slug,
            json_body=_compact_params(body),
        )

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_team_requests_list() -> dict[str, Any]:
        """List pending cross-team invitations for the current user."""

        config = ctx.config_factory()
        endpoint = "/api/v1/teams/requests"
        client = ctx.get_client(config)
        try:
            data = await client.request("GET", endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method="GET", endpoint=endpoint)
        return _normalize_success(method="GET", endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_team_request_accept(request_id: int | str) -> dict[str, Any]:
        """Accept a cross-team invitation."""

        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/teams/requests/{request_id}/accept",
            path_params={"request_id": str(request_id)},
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_team_request_cancel(request_id: int | str) -> dict[str, Any]:
        """Decline a cross-team invitation."""

        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/teams/requests/{request_id}/cancel",
            path_params={"request_id": str(request_id)},
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_workspace_create(
        name: str,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a new workspace (team space)."""

        body = dict(json_body or {})
        body.setdefault("name", name)
        config = ctx.config_factory()
        endpoint = "/api/v1/ws/create"
        client = ctx.get_client(config)
        try:
            data = await client.request("POST", endpoint, json=_compact_params(body))
        except OtaskAPIError as exc:
            return _normalize_error(exc, method="POST", endpoint=endpoint)
        return _normalize_success(method="POST", endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_workspaces_change_position(
        workspace_slugs: list[str],
    ) -> dict[str, Any]:
        """Reorder workspaces for the current user."""

        config = ctx.config_factory()
        endpoint = "/api/v1/ws/change-position"
        client = ctx.get_client(config)
        try:
            data = await client.request("POST", endpoint, json={"workspaces": workspace_slugs})
        except OtaskAPIError as exc:
            return _normalize_error(exc, method="POST", endpoint=endpoint)
        return _normalize_success(method="POST", endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ctx_ann(de=True))
    async def otask_workspace_destroy(ws_slug: str) -> dict[str, Any]:
        """Permanently delete a workspace (destructive)."""

        return await _simple(
            ctx,
            method="DELETE",
            endpoint_template="/api/v1/ws/{ws_slug}/destroy",
            ws_slug=ws_slug,
        )

    @mcp_server.tool(annotations=_ctx_ann())
    async def otask_workspace_update(
        ws_slug: str,
        json_body: dict[str, Any] | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Update workspace settings."""

        body = dict(json_body or {})
        if name:
            body.setdefault("name", name)
        if not body:
            return _validation_error(
                method="POST",
                endpoint="/api/v1/ws/{ws_slug}/update",
                error="json_body or name required",
            )
        return await _simple(
            ctx,
            method="POST",
            endpoint_template="/api/v1/ws/{ws_slug}/update",
            ws_slug=ws_slug,
            json_body=_compact_params(body),
        )

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_workspace_leave(ws_slug: str | None = None) -> dict[str, Any]:
        """Leave a workspace (current user)."""

        return await _simple(
            ctx,
            method="GET",
            endpoint_template="/api/v1/ws/{ws_slug}/leave",
            ws_slug=ws_slug,
        )

    @mcp_server.tool(annotations=_ctx_ann(ro=True, idi=True))
    async def otask_workspace_panel_summary(ws_slug: str | None = None) -> dict[str, Any]:
        """Legacy dashboard panel summary (prefer ``otask_workspace_overview``)."""

        result = await _simple(
            ctx,
            method="GET",
            endpoint_template="/api/v1/ws/{ws_slug}/panel/summary",
            ws_slug=ws_slug,
        )
        if result.get("ok"):
            result.setdefault("_meta", {})["alternative_tool"] = "otask_workspace_overview"
        return result

    return {
        k: v
        for k, v in locals().items()
        if k.startswith("otask_") and callable(v)
    }


def register_post160_task_tools(mcp_server: FastMCP, *, shared: TaskToolsShared) -> dict[str, Any]:
    """Task-domain post-1.6.0 gaps."""

    @mcp_server.tool(annotations=_ann())
    async def otask_custom_field_option_update(
        field_id: int | str,
        option_id: int | str,
        value: str | None = None,
        color: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Update an option on a task custom field (select/multiselect)."""

        method = "PATCH"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}/options/{option_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, field_id=field_id, option_id=option_id
        )
        body = _compact_params({"value": value, "color": color})
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="value or color required")
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_custom_field_attach(
        task_slug: str,
        field_id: int | str,
        value: Any | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Attach a workspace custom field to a task."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{field_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, task_slug=task_slug, field_id=field_id
        )
        body = _compact_params({"value": value}) if value is not None else None
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_custom_field_set_value(
        task_slug: str,
        field_id: int | str,
        value: Any,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Set the value of a custom field on a task."""

        method = "PUT"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{field_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, task_slug=task_slug, field_id=field_id
        )
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json={"value": value})
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_task_custom_field_detach(
        task_slug: str,
        field_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Detach a custom field from a task."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/custom-fields/{field_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, task_slug=task_slug, field_id=field_id
        )
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_check_change_status(
        task_slug: str,
        status_id: int | str | None = None,
        board_column_id: int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Check whether the current user may change task status."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/check/change-status"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        body = _compact_params({"status_id": status_id, "board_column_id": board_column_id})
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_task_parent_search(
        task_slug: str,
        query: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Search candidate parent tasks (API parent-picker)."""

        method = "GET"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/search"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, task_slug=task_slug)
        params = _compact_params({"query": query}) or None
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, params=params)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_task_file_delete(
        task_slug: str,
        file_slug: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a file attachment from a task."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/{file_slug}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, task_slug=task_slug, file_slug=file_slug
        )
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_interval_update(
        task_slug: str,
        interval_id: int | str,
        ws_slug: str | None = None,
        json_body: dict[str, Any] | None = None,
        start_at: str | None = None,
        end_at: str | None = None,
        comment: str | None = None,
    ) -> dict[str, Any]:
        """Update a time-tracking interval on a task."""

        method = "PUT"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{interval_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, task_slug=task_slug, interval_id=interval_id
        )
        body = dict(json_body or {})
        for key, val in (("start_at", start_at), ("end_at", end_at), ("comment", comment)):
            if val is not None:
                body[key] = val
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="No fields to update")
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_task_interval_delete(
        task_slug: str,
        interval_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete a time-tracking interval."""

        method = "DELETE"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{interval_id}"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, task_slug=task_slug, interval_id=interval_id
        )
        client = shared.ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_interval_update_comment(
        task_slug: str,
        interval_id: int | str,
        comment: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Update only the comment on a time interval."""

        method = "PATCH"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = (
            "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{interval_id}/update-comment"
        )
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(
            ws_slug=resolved_ws, task_slug=task_slug, interval_id=interval_id
        )
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json={"comment": comment})
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_calendar_load_more(
        ws_slug: str | None = None,
        json_body: dict[str, Any] | None = None,
        day: str | None = None,
        column_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Load more tasks for a weekly calendar column."""

        body = dict(json_body or {})
        if day:
            body.setdefault("day", day)
        if column_id is not None:
            body.setdefault("column_id", column_id)
        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/calendar/days"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=_compact_params(body) or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_month_calendar_load_more(
        ws_slug: str | None = None,
        json_body: dict[str, Any] | None = None,
        day: str | None = None,
        month: str | None = None,
    ) -> dict[str, Any]:
        """Load more tasks for a day in the month calendar."""

        body = dict(json_body or {})
        if day:
            body.setdefault("day", day)
        if month:
            body.setdefault("month", month)
        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/month-calendar/days"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=_compact_params(body) or None)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_tasks_import(
        ws_slug: str | None = None,
        file_path: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Bulk-import tasks from a file."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/import"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = shared.ctx.get_client(config)
        if file_path:
            local = Path(file_path)
            if not local.is_file():
                return _validation_error(method=method, endpoint=endpoint, error=f"File not found: {file_path}")
            filename = local.name
            content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            try:
                data = await client.request(
                    method,
                    endpoint,
                    files={"file": (filename, local.read_bytes(), content_type)},
                    data=_compact_params(json_body or {}),
                )
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            return _normalize_success(method=method, endpoint=endpoint, data=data)
        try:
            data = await client.request(method, endpoint, json=json_body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    async def otask_task_upload_temp(
        file_path: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Upload a file to temporary storage (for subsequent task/import flows)."""

        method = "POST"
        config = shared.ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks/upload"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        local = Path(file_path)
        if not local.is_file():
            return _validation_error(method=method, endpoint=endpoint, error=f"File not found: {file_path}")
        filename = local.name
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        client = shared.ctx.get_client(config)
        try:
            data = await client.request(
                method,
                endpoint,
                files={"file": (filename, local.read_bytes(), content_type)},
            )
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return collect_task_tool_exports(locals())
