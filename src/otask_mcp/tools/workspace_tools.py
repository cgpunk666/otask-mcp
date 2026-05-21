"""Workspace-level maintenance tools for oTask MCP."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from otask_mcp.tools._envelopes import extract_project_items, unwrap_list
from otask_mcp.tools._pagination import paginate_all

_DEFAULT_ENTITY_TYPES = ("tasks", "projects", "payments", "articles", "storage")


def _entity_name(item: dict[str, Any]) -> str:
    for key in ("name", "title"):
        value = item.get(key)
        if isinstance(value, str):
            return value
    return ""


def _entity_ref(item: dict[str, Any]) -> str | None:
    slug = item.get("slug")
    if isinstance(slug, str) and slug.strip():
        return slug.strip()
    entity_id = item.get("id")
    if entity_id is not None:
        return str(entity_id)
    return None


def _entity_matches_prefix(name: str, prefix: str) -> bool:
    if not name or not prefix:
        return False
    return prefix.casefold() in name.casefold()


def register_workspace_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register workspace maintenance tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)

    OtaskAPIError = helpers["OtaskAPIError"]

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _do_request(*args: Any, **kwargs: Any) -> Any:
        return helpers["_do_request"](*args, **kwargs)

    def _extract_ws_slug_from_endpoint(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_ws_slug_from_endpoint"](*args, **kwargs)

    def _get_client(*args: Any, **kwargs: Any) -> Any:
        return helpers["_get_client"](*args, **kwargs)

    def _missing_ws_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_missing_ws_error"](*args, **kwargs)

    def _normalize_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_error"](*args, **kwargs)

    def _resolve_ws_slug(*args: Any, **kwargs: Any) -> Any:
        return helpers["_resolve_ws_slug"](*args, **kwargs)

    def _validation_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_validation_error"](*args, **kwargs)

    def _collect_entities_by_prefix(
        client: Any,
        config: Any,
        *,
        resolved_ws: str,
        entity_type: str,
        prefix: str,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        list_specs: dict[str, tuple[str, str, str, tuple[str, ...]]] = {
            "tasks": ("GET", f"/api/v1/ws/{resolved_ws}/tasks", "data", ("tasks", "items", "records", "data")),
            "projects": ("GET", f"/api/v1/ws/{resolved_ws}/panel/projects", "data", ("projects", "items", "records", "data")),
            "payments": ("GET", f"/api/v1/ws/{resolved_ws}/payments", "data", ("payments", "items", "records", "data")),
            "articles": ("GET", f"/api/v1/ws/{resolved_ws}/articles", "data", ("articles", "items", "records", "data")),
            "storage": ("GET", f"/api/v1/ws/{resolved_ws}/storages/media", "data", ("media", "folders", "items", "records", "data")),
        }
        method, endpoint, data_key, list_keys = list_specs[entity_type]

        data, error = paginate_all(
            _do_request,
            client,
            config,
            method,
            endpoint,
            data_key=data_key,
            ws_slug=_extract_ws_slug_from_endpoint(endpoint),
        )
        if error is not None and entity_type == "storage":
            fallback_endpoint = f"/api/v1/ws/{resolved_ws}/storages"
            data, error = paginate_all(
                _do_request,
                client,
                config,
                method,
                fallback_endpoint,
                data_key=data_key,
                ws_slug=_extract_ws_slug_from_endpoint(fallback_endpoint),
            )
        if error is not None:
            return [], [f"{entity_type}: {error.get('error', 'list failed')}"]

        if entity_type == "projects":
            items = [item for item in extract_project_items(data) if isinstance(item, dict)]
        else:
            items = [item for item in unwrap_list(data, keys=list_keys) if isinstance(item, dict)]
        matched: list[dict[str, Any]] = []
        for item in items:
            name = _entity_name(item)
            if _entity_matches_prefix(name, prefix):
                ref = _entity_ref(item)
                if ref is None:
                    continue
                matched.append(
                    {
                        "id": item.get("id"),
                        "slug": item.get("slug"),
                        "name": name,
                        "ref": ref,
                    }
                )
        return matched, []

    def _delete_entity(
        client: Any,
        *,
        resolved_ws: str,
        entity_type: str,
        ref: str,
        entity_id: Any,
    ) -> str | None:
        try:
            if entity_type == "tasks":
                client.request("DELETE", f"/api/v1/ws/{resolved_ws}/tasks/{ref}/destroy")
                return None
            if entity_type == "projects":
                client.request("POST", f"/api/v1/ws/{resolved_ws}/projects/{ref}/destroy", json={})
                return None
            if entity_type == "payments":
                payment_id = entity_id if entity_id is not None else ref
                client.request(
                    "DELETE",
                    f"/api/v1/ws/{resolved_ws}/payments/destroy",
                    json={"lists": [payment_id]},
                )
                return None
            if entity_type == "articles":
                archive_endpoint = f"/api/v1/ws/{resolved_ws}/articles/{ref}/update"
                client.request("POST", archive_endpoint, json={"is_archive": True})
                client.request("DELETE", f"/api/v1/ws/{resolved_ws}/articles/{ref}")
                return None
            if entity_type == "storage":
                delete_id = entity_id if entity_id is not None else ref
                client.request(
                    "DELETE",
                    f"/api/v1/ws/{resolved_ws}/storages/media/destroy",
                    json={"lists": [delete_id]},
                )
                return None
        except OtaskAPIError as exc:
            return exc.message or f"HTTP {exc.status_code}"
        return f"Unsupported entity type '{entity_type}'"

    @mcp_server.tool(annotations=_ann(idi=True))
    def otask_workspace_cleanup(
        ws_slug: str,
        prefix: str,
        entity_types: list[str] | None = None,
        confirm: bool = False,
    ) -> dict[str, Any]:
        """Delete workspace entities whose name contains ``prefix`` (case-insensitive).

        ``entity_types`` may include ``tasks``, ``projects``, ``payments``,
        ``articles``, and ``storage`` (all types when omitted). Set
        ``confirm=True`` to delete; otherwise returns a dry-run preview only.
        """

        if not prefix or not prefix.strip():
            return _validation_error(
                method="LOCAL",
                endpoint="otask_workspace_cleanup",
                error="prefix must not be empty",
                field="prefix",
            )

        normalized_prefix = prefix.strip()
        selected_types = entity_types or list(_DEFAULT_ENTITY_TYPES)
        normalized_types: list[str] = []
        for entity_type in selected_types:
            key = entity_type.strip().lower()
            if key not in _DEFAULT_ENTITY_TYPES:
                return _validation_error(
                    method="LOCAL",
                    endpoint="otask_workspace_cleanup",
                    error=f"Unsupported entity type '{entity_type}'",
                    field="entity_types",
                )
            if key not in normalized_types:
                normalized_types.append(key)

        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        if not resolved_ws:
            return _missing_ws_error(method="LOCAL", endpoint="otask_workspace_cleanup")

        client = _get_client(config)
        found: dict[str, list[dict[str, Any]]] = {key: [] for key in normalized_types}
        errors: list[str] = []
        deleted: dict[str, int] = {key: 0 for key in normalized_types}

        for entity_type in normalized_types:
            matches, list_errors = _collect_entities_by_prefix(
                client,
                config,
                resolved_ws=resolved_ws,
                entity_type=entity_type,
                prefix=normalized_prefix,
            )
            found[entity_type] = matches
            errors.extend(list_errors)

            if confirm:
                for item in matches:
                    delete_error = _delete_entity(
                        client,
                        resolved_ws=resolved_ws,
                        entity_type=entity_type,
                        ref=str(item["ref"]),
                        entity_id=item.get("id"),
                    )
                    if delete_error:
                        errors.append(f"{entity_type}:{item.get('ref')}: {delete_error}")
                    else:
                        deleted[entity_type] += 1

        return {
            "ok": True,
            "dry_run": not confirm,
            "ws_slug": resolved_ws,
            "prefix": normalized_prefix,
            "found": found,
            "deleted": deleted,
            "errors": errors,
        }

    return {"otask_workspace_cleanup": otask_workspace_cleanup}
