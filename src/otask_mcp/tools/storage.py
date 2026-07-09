"""Autonomous extraction - storage domain tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from otask_mcp.tools._storage_helpers import (
    build_media_id_slug_map,
    build_storage_create_folder_body,
    build_storage_upload_file_variants,
    extract_storage_root_folder_slug,
    normalize_optional_storage_slug,
    split_media_identifiers,
)

from ..client import OtaskAPIError
from ..context import ToolContext
from ..server_core import (
    _do_request,
    _is_missing,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)


def register_storage_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register storage tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)



    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_storage_browse(
        ws_slug: str | None = None,
        folder_slug: str | None = None,
    ) -> dict[str, Any]:
        """Browse storage (root listing or a specific folder's contents)."""


        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        normalized_folder_slug = normalize_optional_storage_slug(folder_slug)
        if normalized_folder_slug:
            endpoint_template = "/api/v1/ws/{ws_slug}/storages/{folder_slug}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws, folder_slug=normalized_folder_slug)
        else:
            endpoint_template = "/api/v1/ws/{ws_slug}/storages"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint)
            return _normalize_success(method=method, endpoint=endpoint, data=data)
        except OtaskAPIError as exc:
            # Backward-compatible fallback for workspaces where /storages root returns 500
            # but /storages/media succeeds.
            if exc.status_code == 500 and normalized_folder_slug is None:
                fallback_endpoint = f"/api/v1/ws/{resolved_ws}/storages/media"
                try:
                    data = await client.request(method, fallback_endpoint)
                    return _normalize_success(method=method, endpoint=fallback_endpoint, data=data)
                except OtaskAPIError as fallback_exc:
                    return _normalize_error(fallback_exc, method=method, endpoint=fallback_endpoint)
            return _normalize_error(exc, method=method, endpoint=endpoint)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_storage_create_folder(
        name: str | None = None,
        ws_slug: str | None = None,
        parent_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a folder in storage.

        If ``parent_slug`` is omitted, creates in workspace root folder.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/create-folder"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(name):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required storage folder create field(s): name",
                missing_fields=["name"],
            )

        assert name is not None
        resolved_parent_slug = normalize_optional_storage_slug(parent_slug)
        if resolved_parent_slug is None:
            browse_endpoint = f"/api/v1/ws/{resolved_ws}/storages"
            client = ctx.get_client(config)
            try:
                browse_data = await client.request("GET", browse_endpoint)
            except OtaskAPIError as exc:
                if exc.status_code == 500:
                    browse_endpoint = f"/api/v1/ws/{resolved_ws}/storages/media"
                    try:
                        browse_data = await client.request("GET", browse_endpoint)
                    except OtaskAPIError as fallback_exc:
                        return _normalize_error(
                            fallback_exc,
                            method="GET",
                            endpoint=browse_endpoint,
                        )
                else:
                    return _normalize_error(exc, method="GET", endpoint=browse_endpoint)

            resolved_parent_slug = extract_storage_root_folder_slug(browse_data)
            if resolved_parent_slug is None:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="Could not resolve workspace root storage folder; pass parent_slug explicitly",
                )

        body = build_storage_create_folder_body(name=name, parent_slug=resolved_parent_slug)

        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)

        # Bug #81: The create-folder API returns data: null (no slug).
        # Browse the parent folder to find the newly created folder by name
        # and return its full object (with slug).
        try:
            browse_endpoint = f"/api/v1/ws/{resolved_ws}/storages/{resolved_parent_slug}"
            browse_data = await client.request("GET", browse_endpoint)
            found_folder = None
            if isinstance(browse_data, dict):
                items = browse_data.get("data", [])
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, dict) and item.get("name") == name:
                            found_folder = item
                            break
            if found_folder is not None:
                return _normalize_success(method=method, endpoint=endpoint, data=found_folder)
        except Exception:
            pass

        # Fallback: return the original response with a warning
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        result["_warning"] = (
            "Folder created via API but the response did not include a slug. "
            "Browse the parent folder with otask_storage_browse to find the new folder."
        )
        return result

    @mcp_server.tool(annotations=_ann())
    async def otask_storage_upload(
        file_path: str | None = None,
        ws_slug: str | None = None,
        folder_slug: str | None = None,
    ) -> dict[str, Any]:
        """Upload a file to storage from a local path.

        Note: the upstream storage upload endpoint returns HTTP 500 for ALL
        requests due to a YandexCloud integration issue on the oTask server
        side. This is a pure upstream bug — no client-side workaround is
        available. The tool retries with alternative payload structures in
        case the cause is MIME-type or encoding related, but most 500 errors
        will persist regardless of the payload format. When the underlying
        service is healthy this tool works normally.
        """

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        normalized_folder_slug = normalize_optional_storage_slug(folder_slug)
        if normalized_folder_slug:
            endpoint_template = "/api/v1/ws/{ws_slug}/storages/{folder_slug}/upload"
        else:
            endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/upload"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        if normalized_folder_slug:
            endpoint = endpoint_template.format(ws_slug=resolved_ws, folder_slug=normalized_folder_slug)
        else:
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if _is_missing(file_path):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error="Missing required storage upload field(s): file_path",
                missing_fields=["file_path"],
            )

        # Read file from local filesystem
        import os

        assert file_path is not None  # guaranteed by _is_missing check above
        expanded_path = os.path.expanduser(file_path)
        if not os.path.isfile(expanded_path):
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error=f"File not found: {file_path}",
            )

        filename = os.path.basename(expanded_path)
        with open(expanded_path, "rb") as fobj:
            file_bytes = fobj.read()

        file_variants = build_storage_upload_file_variants(filename=filename, file_bytes=file_bytes)
        client = ctx.get_client(config)
        last_error: OtaskAPIError | None = None
        for files in file_variants:
            try:
                data = await client.request(method, endpoint, files=files)
                return _normalize_success(method=method, endpoint=endpoint, data=data)
            except OtaskAPIError as exc:
                last_error = exc
                # Retry only for known server/payload mismatch statuses.
                if exc.status_code not in {400, 422, 500}:
                    return _normalize_error(exc, method=method, endpoint=endpoint)

        assert last_error is not None
        return _normalize_error(last_error, method=method, endpoint=endpoint)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    async def otask_storage_download(
        media_slug: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Download a file from storage (returns download URL or file data)."""

        method = "GET"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/{media_slug}/download"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        if _is_missing(media_slug):
            return _validation_error(
                method=method,
                endpoint=endpoint_template.format(ws_slug=resolved_ws, media_slug=""),
                error="Missing required storage download field(s): media_slug",
                missing_fields=["media_slug"],
            )
        endpoint = endpoint_template.format(ws_slug=resolved_ws, media_slug=media_slug)

        client = ctx.get_client(config)
        data, err = await _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_storage_rename(
        media_slug: str | None = None,
        new_name: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Rename a file or folder in storage."""

        method = "POST"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/{media_slug}/editname"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)

        # Validate before formatting endpoint to avoid KeyError on media_slug
        missing: list[str] = []
        if _is_missing(media_slug):
            missing.append("media_slug")
        if _is_missing(new_name):
            missing.append("new_name")
        if missing:
            endpoint = endpoint_template.format(ws_slug=resolved_ws, media_slug=media_slug or "")
            return _validation_error(
                method=method,
                endpoint=endpoint,
                error=f"Missing required storage rename field(s): {', '.join(missing)}",
                missing_fields=missing,
            )

        endpoint = endpoint_template.format(ws_slug=resolved_ws, media_slug=media_slug)
        body = {"newName": new_name}

        client = ctx.get_client(config)
        try:
            data = await client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    async def otask_storage_delete(
        media_ids: list[int] | list[str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete files/folders from storage (batch).

        ``media_ids`` expects storage slugs (UUID-like, from ``otask_storage_browse``).
        Numeric ids are auto-resolved to slugs via a browse preflight; unresolvable
        numeric ids return a validation error instead of an upstream 404.
        """

        method = "DELETE"
        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if not media_ids:
            return _validation_error(method=method, endpoint=endpoint, error="media_ids must not be empty")

        slugs, numeric_ids = split_media_identifiers(media_ids)
        client = ctx.get_client(config)
        resolved_from_ids: dict[str, str] = {}

        if numeric_ids:
            browse_endpoint = f"/api/v1/ws/{resolved_ws}/storages"
            browse_data: Any = None
            try:
                browse_data = await client.request("GET", browse_endpoint)
            except OtaskAPIError as exc:
                if exc.status_code == 500:
                    fallback_endpoint = f"/api/v1/ws/{resolved_ws}/storages/media"
                    try:
                        browse_data = await client.request("GET", fallback_endpoint)
                    except OtaskAPIError:
                        browse_data = None
                else:
                    browse_data = None

            id_slug_map = build_media_id_slug_map(browse_data) if browse_data is not None else {}
            unresolved = [mid for mid in numeric_ids if mid not in id_slug_map]
            if unresolved:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error=(
                        "media_ids must be storage slugs, not numeric ids. "
                        f"Could not resolve numeric id(s) to slug: {', '.join(unresolved)}. "
                        "Use the 'slug' field from otask_storage_browse."
                    ),
                    field="media_ids",
                )
            for mid in numeric_ids:
                resolved_from_ids[mid] = id_slug_map[mid]
                slugs.append(id_slug_map[mid])

        try:
            data = await client.request(method, endpoint, json={"lists": slugs})
        except OtaskAPIError as exc:
            err = _normalize_error(exc, method=method, endpoint=endpoint)
            if exc.status_code == 404:
                err["hint"] = (
                    "Storage delete expects slugs from otask_storage_browse "
                    "(field 'slug'), not numeric ids."
                )
            return err
        result = _normalize_success(method=method, endpoint=endpoint, data=data)
        if resolved_from_ids:
            result.setdefault("_meta", {})["resolved_media_ids"] = resolved_from_ids
        return result

    return {"otask_storage_browse": otask_storage_browse, "otask_storage_create_folder": otask_storage_create_folder, "otask_storage_upload": otask_storage_upload, "otask_storage_download": otask_storage_download, "otask_storage_rename": otask_storage_rename, "otask_storage_delete": otask_storage_delete}