"""Consolidated simple tools: article, storage, tag — action-dispatched."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from otask_mcp.tools._storage_helpers import (
    build_storage_create_folder_body,
    build_storage_upload_file_variants,
    normalize_optional_storage_slug,
)
from otask_mcp.tools._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit


def register_consolidated_simple_tools(
    mcp_server: FastMCP, *, helpers: dict[str, Any]
) -> dict[str, Any]:
    """Register three consolidated action-dispatched tools.

    Returns a dict of {tool_name: tool_function} for the three tools.
    """

    # -- local _ann (NOT from helpers) ------------------------------------
    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)

    # -- helper proxies ---------------------------------------------------
    OtaskAPIError = helpers["OtaskAPIError"]

    def _compact_params(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_params"](*args, **kwargs)

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _do_request(*args: Any, **kwargs: Any) -> Any:
        return helpers["_do_request"](*args, **kwargs)

    def _get_client(*args: Any, **kwargs: Any) -> Any:
        return helpers["_get_client"](*args, **kwargs)

    def _resolve_ws_slug(*args: Any, **kwargs: Any) -> Any:
        return helpers["_resolve_ws_slug"](*args, **kwargs)

    def _normalize_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_error"](*args, **kwargs)

    def _normalize_success(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_success"](*args, **kwargs)

    def _missing_ws_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_missing_ws_error"](*args, **kwargs)

    def _validation_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_validation_error"](*args, **kwargs)

    def _is_missing(*args: Any, **kwargs: Any) -> Any:
        return helpers["_is_missing"](*args, **kwargs)

    # =========================================================================
    # Tool 1: otask_article  (replaces 5 individual tools)
    # =========================================================================

    @mcp_server.tool(annotations=_ann())
    def otask_article(
        action: str,
        article_slug: str | None = None,
        name: str | None = None,
        content: str | None = None,
        parent_id: int | str | None = None,
        page: int | None = None,
        limit: int | None = None,
        per_page: int | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Consolidated KB article tool.

        Actions: list, get, create, update, delete.

        - list: optional pagination via ``limit``/``page`` ({pagination_doc})
        - get: requires article_slug
        - create: requires name (content optional, auto update-step)
        - update: requires article_slug, at least one of name/content
        - delete: requires article_slug (archive-then-delete flow)
        """.format(pagination_doc=LIST_PAGINATION_DOC)

        if action == "list":
            page, per_page = resolve_page_and_limit(page=page, limit=limit, per_page=per_page)
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/articles"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)
            params = _compact_params({"page": page, "per_page": per_page}) or None
            client = _get_client(config)
            data, err = _do_request(client, config, method, endpoint, params=params)
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "list"
            return result

        elif action == "get":
            if _is_missing(article_slug):
                return _validation_error(
                    method="GET",
                    endpoint="",
                    error="Missing required field: article_slug",
                    missing_fields=["article_slug"],
                )
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, article_slug=article_slug
            )
            client = _get_client(config)
            data, err = _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "get"
            return result

        elif action == "create":
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/articles"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

            if _is_missing(name):
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="Missing required article create field(s): name",
                    missing_fields=["name"],
                )

            body = _compact_params(
                {
                    "title": name,
                    "parent_id": parent_id,
                }
            )

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)

            # The oTask API silently ignores ``content`` on the create endpoint.
            # If content was provided, push it via the update endpoint.
            if content is not None and content.strip():
                created_slug: str | None = None
                if isinstance(data, dict):
                    nested = data.get("data")
                    if isinstance(nested, dict):
                        created_slug = nested.get("slug") or data.get("slug")
                    else:
                        created_slug = data.get("slug")
                if created_slug:
                    update_endpoint = (
                        f"/api/v1/ws/{resolved_ws}/articles/{created_slug}/update"
                    )
                    try:
                        data = client.request(
                            "POST", update_endpoint, json={"content": content}
                        )
                    except OtaskAPIError:
                        pass

            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "create"
            return result

        elif action == "update":
            if _is_missing(article_slug):
                return _validation_error(
                    method="POST",
                    endpoint="",
                    error="Missing required field: article_slug",
                    missing_fields=["article_slug"],
                )
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}/update"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, article_slug=article_slug
            )
            body = _compact_params(
                {
                    "title": name,
                    "content": content,
                }
            )
            if not body:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="Article update body must not be empty",
                )

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "update"
            return result

        elif action == "delete":
            if _is_missing(article_slug):
                return _validation_error(
                    method="DELETE",
                    endpoint="",
                    error="Missing required field: article_slug",
                    missing_fields=["article_slug"],
                )
            method = "DELETE"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/articles/{article_slug}"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, article_slug=article_slug
            )

            client = _get_client(config)

            # Step 1: Archive the article via the update endpoint.
            archive_endpoint = (
                f"/api/v1/ws/{resolved_ws}/articles/{article_slug}/update"
            )
            try:
                client.request(
                    "POST", archive_endpoint, json={"is_archive": True}
                )
            except OtaskAPIError as exc:
                return _normalize_error(
                    exc, method="POST", endpoint=archive_endpoint
                )

            # Step 2: Permanently delete via DELETE on the article resource.
            try:
                data = client.request(method, endpoint)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)

            result = _normalize_success(
                method=method, endpoint=endpoint, data=data
            )
            result.setdefault("_meta", {})["action"] = "delete"
            return result

        else:
            return _validation_error(
                method="",
                endpoint="",
                error=f"Unknown otask_article action: {action!r}. "
                "Valid actions: list, get, create, update, delete",
            )

    # =========================================================================
    # Tool 2: otask_storage  (replaces 6 individual tools)
    # =========================================================================

    @mcp_server.tool(annotations=_ann())
    def otask_storage(
        action: str,
        folder_slug: str | None = None,
        name: str | None = None,
        parent_slug: str | None = None,
        file_path: str | None = None,
        media_slug: str | None = None,
        new_name: str | None = None,
        media_ids: list[int] | list[str] | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Consolidated storage tool.

        Actions: browse, create_folder, upload, download, rename, delete.

        - browse: optional folder_slug to list a specific folder
        - create_folder: requires name (parent_slug optional)
        - upload: requires file_path (folder_slug optional)
        - download: requires media_slug
        - rename: requires media_slug and new_name
        - delete: requires media_ids (list)
        """

        if action == "browse":
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            normalized_folder_slug = normalize_optional_storage_slug(folder_slug)
            if normalized_folder_slug:
                endpoint_template = "/api/v1/ws/{ws_slug}/storages/{folder_slug}"
                if not resolved_ws:
                    return _missing_ws_error(
                        method=method, endpoint=endpoint_template
                    )
                endpoint = endpoint_template.format(
                    ws_slug=resolved_ws, folder_slug=normalized_folder_slug
                )
            else:
                endpoint_template = "/api/v1/ws/{ws_slug}/storages"
                if not resolved_ws:
                    return _missing_ws_error(
                        method=method, endpoint=endpoint_template
                    )
                endpoint = endpoint_template.format(ws_slug=resolved_ws)

            client = _get_client(config)
            try:
                data = client.request(method, endpoint)
                result = _normalize_success(method=method, endpoint=endpoint, data=data)
                result.setdefault("_meta", {})["action"] = "browse"
                return result
            except OtaskAPIError as exc:
                if exc.status_code == 500 and normalized_folder_slug is None:
                    fallback_endpoint = f"/api/v1/ws/{resolved_ws}/storages/media"
                    try:
                        data = client.request(method, fallback_endpoint)
                        result = _normalize_success(
                            method=method,
                            endpoint=fallback_endpoint,
                            data=data,
                        )
                        result.setdefault("_meta", {})["action"] = "browse"
                        return result
                    except OtaskAPIError as fallback_exc:
                        return _normalize_error(
                            fallback_exc,
                            method=method,
                            endpoint=fallback_endpoint,
                        )
                return _normalize_error(exc, method=method, endpoint=endpoint)

        elif action == "create_folder":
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
            body = build_storage_create_folder_body(name=name, parent_slug=parent_slug)

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "create_folder"
            return result

        elif action == "upload":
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
                endpoint = endpoint_template.format(
                    ws_slug=resolved_ws, folder_slug=normalized_folder_slug
                )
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

            file_variants = build_storage_upload_file_variants(
                filename=filename,
                file_bytes=file_bytes,
            )
            client = _get_client(config)
            last_error: Exception | None = None
            for files in file_variants:
                try:
                    data = client.request(method, endpoint, files=files)
                    result = _normalize_success(method=method, endpoint=endpoint, data=data)
                    result.setdefault("_meta", {})["action"] = "upload"
                    return result
                except OtaskAPIError as exc:
                    last_error = exc
                    if exc.status_code not in {400, 422, 500}:
                        return _normalize_error(exc, method=method, endpoint=endpoint)

            assert last_error is not None
            return _normalize_error(last_error, method=method, endpoint=endpoint)

        elif action == "download":
            method = "GET"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/{media_slug}/download"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            if _is_missing(media_slug):
                return _validation_error(
                    method=method,
                    endpoint=endpoint_template.format(
                        ws_slug=resolved_ws, media_slug=""
                    ),
                    error="Missing required storage download field(s): media_slug",
                    missing_fields=["media_slug"],
                )
            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, media_slug=media_slug
            )

            client = _get_client(config)
            data, err = _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "download"
            return result

        elif action == "rename":
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/{media_slug}/editname"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)

            # Validate before formatting endpoint
            missing: list[str] = []
            if _is_missing(media_slug):
                missing.append("media_slug")
            if _is_missing(new_name):
                missing.append("new_name")
            if missing:
                endpoint = endpoint_template.format(
                    ws_slug=resolved_ws, media_slug=media_slug or ""
                )
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error=f"Missing required storage rename field(s): {', '.join(missing)}",
                    missing_fields=missing,
                )

            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, media_slug=media_slug
            )
            body = {"name": new_name}

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "rename"
            return result

        elif action == "delete":
            method = "DELETE"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/storages/media/destroy"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(ws_slug=resolved_ws)

            if not media_ids:
                return _validation_error(
                    method=method,
                    endpoint=endpoint,
                    error="media_ids must not be empty",
                )

            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json={"ids": media_ids})
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "delete"
            return result

        else:
            return _validation_error(
                method="",
                endpoint="",
                error=f"Unknown otask_storage action: {action!r}. "
                "Valid actions: browse, create_folder, upload, download, rename, delete",
            )

    # =========================================================================
    # Tool 3: otask_tag  (replaces 4 individual tools)
    # =========================================================================

    @mcp_server.tool(annotations=_ann())
    def otask_tag(
        action: str,
        tag_id: int | str | None = None,
        name: str | None = None,
        color: str | None = None,
        model_type: str | None = None,
        position: float | int | str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Consolidated tag tool.

        Actions: create, update, delete, change_position.

        - create: requires name and model_type
        - update: requires tag_id, at least one of name/color
        - delete: requires tag_id
        - change_position: requires tag_id and position
        """

        if action == "create":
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
            _MODEL_SHORTCUTS: dict[str, str] = {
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
                    error="Missing required field: model_type. Use one of: "
                    "Task, Project, CrmDeal, CrmContact, CrmCompany, CrmTask",
                    missing_fields=["model_type"],
                )

            body = _compact_params(
                {"name": name, "color": color, "model_type": resolved_model}
            )
            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "create"
            return result

        elif action == "update":
            if _is_missing(tag_id):
                return _validation_error(
                    method="PUT",
                    endpoint="",
                    error="Missing required field: tag_id",
                    missing_fields=["tag_id"],
                )
            method = "PUT"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/update"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, tag_id=tag_id
            )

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
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "update"
            return result

        elif action == "delete":
            if _is_missing(tag_id):
                return _validation_error(
                    method="DELETE",
                    endpoint="",
                    error="Missing required field: tag_id",
                    missing_fields=["tag_id"],
                )
            method = "DELETE"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/destroy"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, tag_id=tag_id
            )

            client = _get_client(config)
            data, err = _do_request(client, config, method, endpoint)
            if err is not None:
                return err
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "delete"
            return result

        elif action == "change_position":
            missing_fields: list[str] = []
            if _is_missing(tag_id):
                missing_fields.append("tag_id")
            if _is_missing(position):
                missing_fields.append("position")
            if missing_fields:
                return _validation_error(
                    method="POST",
                    endpoint="",
                    error=f"Missing required field(s): {', '.join(missing_fields)}",
                    missing_fields=missing_fields,
                )
            method = "POST"
            config = _config_factory()
            resolved_ws = _resolve_ws_slug(config, ws_slug)
            endpoint_template = "/api/v1/ws/{ws_slug}/tags/{tag_id}/change-position"
            if not resolved_ws:
                return _missing_ws_error(method=method, endpoint=endpoint_template)
            endpoint = endpoint_template.format(
                ws_slug=resolved_ws, tag_id=tag_id
            )

            body = {"position": position}
            client = _get_client(config)
            try:
                data = client.request(method, endpoint, json=body)
            except OtaskAPIError as exc:
                return _normalize_error(exc, method=method, endpoint=endpoint)
            result = _normalize_success(method=method, endpoint=endpoint, data=data)
            result.setdefault("_meta", {})["action"] = "change_position"
            return result

        else:
            return _validation_error(
                method="",
                endpoint="",
                error=f"Unknown otask_tag action: {action!r}. "
                "Valid actions: create, update, delete, change_position",
            )

    return {
        "otask_article": otask_article,
        "otask_storage": otask_storage,
        "otask_tag": otask_tag,
    }
