"""Autonomous extraction - storage domain tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from otask_mcp.tools._storage_helpers import (
    build_storage_create_folder_body,
    build_storage_upload_file_variants,
    extract_storage_root_folder_slug,
    normalize_optional_storage_slug,
)


def register_storage_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register storage tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)


    OtaskAPIError = helpers["OtaskAPIError"]

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _do_request(*args: Any, **kwargs: Any) -> Any:
        return helpers["_do_request"](*args, **kwargs)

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

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_storage_browse(
        ws_slug: str | None = None,
        folder_slug: str | None = None,
    ) -> dict[str, Any]:
        """Browse storage (root listing or a specific folder's contents)."""


        method = "GET"
        config = _config_factory()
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

        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
            return _normalize_success(method=method, endpoint=endpoint, data=data)
        except OtaskAPIError as exc:
            # Backward-compatible fallback for workspaces where /storages root returns 500
            # but /storages/media succeeds.
            if exc.status_code == 500 and normalized_folder_slug is None:
                fallback_endpoint = f"/api/v1/ws/{resolved_ws}/storages/media"
                try:
                    data = client.request(method, fallback_endpoint)
                    return _normalize_success(method=method, endpoint=fallback_endpoint, data=data)
                except OtaskAPIError as fallback_exc:
                    return _normalize_error(fallback_exc, method=method, endpoint=fallback_endpoint)
            return _normalize_error(exc, method=method, endpoint=endpoint)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_storage_create_folder(
        name: str | None = None,
        ws_slug: str | None = None,
        parent_slug: str | None = None,
    ) -> dict[str, Any]:
        """Create a folder in storage.

        If ``parent_slug`` is omitted, creates in workspace root folder.
        """

        method = "POST"
        config = _config_factory()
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
            client = _get_client(config)
            try:
                browse_data = client.request("GET", browse_endpoint)
            except OtaskAPIError as exc:
                if exc.status_code == 500:
                    browse_endpoint = f"/api/v1/ws/{resolved_ws}/storages/media"
                    try:
                        browse_data = client.request("GET", browse_endpoint)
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

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann())
    def otask_storage_upload(
        file_path: str | None = None,
        ws_slug: str | None = None,
        folder_slug: str | None = None,
    ) -> dict[str, Any]:
        """Upload a file to storage from a local path."""

        method = "POST"
        config = _config_factory()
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
        client = _get_client(config)
        last_error: Exception | None = None
        for files in file_variants:
            try:
                data = client.request(method, endpoint, files=files)
                return _normalize_success(method=method, endpoint=endpoint, data=data)
            except OtaskAPIError as exc:
                last_error = exc
                # Retry only for known server/payload mismatch statuses.
                if exc.status_code not in {400, 422, 500}:
                    return _normalize_error(exc, method=method, endpoint=endpoint)

        assert last_error is not None
        return _normalize_error(last_error, method=method, endpoint=endpoint)

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_storage_download(
        media_slug: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Download a file from storage (returns download URL or file data)."""

        method = "GET"
        config = _config_factory()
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

        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_storage_rename(
        media_slug: str | None = None,
        new_name: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Rename a file or folder in storage."""

        method = "POST"
        config = _config_factory()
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

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool(annotations=_ann(de=True, idi=True))
    def otask_storage_delete(
        media_ids: list[int] | list[str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Delete files/folders from storage (batch)."""

        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if not media_ids:
            return _validation_error(method=method, endpoint=endpoint, error="media_ids must not be empty")

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json={"lists": media_ids})
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    return {"otask_storage_browse": otask_storage_browse, "otask_storage_create_folder": otask_storage_create_folder, "otask_storage_upload": otask_storage_upload, "otask_storage_download": otask_storage_download, "otask_storage_rename": otask_storage_rename, "otask_storage_delete": otask_storage_delete}