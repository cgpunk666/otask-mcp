"""Workspace-level maintenance tools for oTask MCP."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from otask_mcp.tools._crm_bulk_delete import (
    _coerce_numeric_id,
    find_companies_still_present,
)
from otask_mcp.tools._envelopes import extract_project_items, unwrap_list
from otask_mcp.tools._pagination import paginate_all

from ..client import OtaskAPIError
from ..context import ToolContext
from ..server_core import (
    _do_request,
    _extract_ws_slug_from_endpoint,
    _missing_ws_error,
    _resolve_ws_slug,
    _validation_error,
)

_DEFAULT_ENTITY_TYPES = (
    "tasks",
    "projects",
    "payments",
    "articles",
    "storage",
    "crm_companies",
    "crm_deals",
)

_LIST_SPECS: dict[str, tuple[str, str, str, tuple[str, ...], dict[str, Any] | None]] = {
    "tasks": ("GET", "/api/v1/ws/{ws_slug}/tasks", "data", ("tasks", "items", "records", "data"), None),
    "projects": ("GET", "/api/v1/ws/{ws_slug}/panel/projects", "data", ("projects", "items", "records", "data"), None),
    "payments": ("GET", "/api/v1/ws/{ws_slug}/payments", "data", ("payments", "items", "records", "data"), None),
    "articles": ("GET", "/api/v1/ws/{ws_slug}/articles", "data", ("articles", "items", "records", "data"), None),
    "storage": ("GET", "/api/v1/ws/{ws_slug}/storages/media", "data", ("media", "folders", "items", "records", "data"), None),
    "crm_companies": ("POST", "/api/v1/ws/{ws_slug}/crm/companies", "data", ("companies", "items", "records", "data"), {}),
}


def _entity_name(item: dict[str, Any]) -> str:
    for key in ("name", "title", "description", "folderNew", "filename", "file_name"):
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


def _normalize_list_items(data: Any, *, entity_type: str, list_keys: tuple[str, ...]) -> list[dict[str, Any]]:
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        raw_items = data["items"]
    elif entity_type == "projects":
        raw_items = extract_project_items(data)
    else:
        raw_items = unwrap_list(data, keys=list_keys)
    return [item for item in raw_items if isinstance(item, dict)]


def _match_entities(items: list[dict[str, Any]], prefix: str) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    for item in items:
        name = _entity_name(item)
        if not _entity_matches_prefix(name, prefix):
            continue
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
    return matched


def register_workspace_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register workspace maintenance tools on the provided FastMCP instance."""

    def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
        return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)

    async def _collect_crm_deals_by_prefix(
        client: Any,
        config: Any,
        *,
        resolved_ws: str,
        prefix: str,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        errors: list[str] = []
        matched: list[dict[str, Any]] = []
        try:
            funnels_data = await client.request("GET", f"/api/v1/ws/{resolved_ws}/crm/funnels")
        except OtaskAPIError as exc:
            return [], [f"crm_deals: {exc.message or 'funnel list failed'}"]

        funnel_items = [
            item
            for item in unwrap_list(funnels_data, keys=("funnels", "data", "items", "records"))
            if isinstance(item, dict) and item.get("id") is not None
        ]
        if not funnel_items:
            return [], ["crm_deals: no funnels found"]

        for funnel in funnel_items:
            funnel_id = funnel.get("id")
            endpoint = f"/api/v1/ws/{resolved_ws}/crm/funnels/{funnel_id}/deals/list"
            data, error = await paginate_all(
                _do_request,
                client,
                config,
                "POST",
                endpoint,
                json_body={},
                data_key="data",
                list_keys=("deals", "items", "records", "data"),
                ws_slug=resolved_ws,
            )
            if error is not None:
                errors.append(f"crm_deals(funnel={funnel_id}): {error.get('error', 'list failed')}")
                continue
            items = _normalize_list_items(
                data,
                entity_type="crm_deals",
                list_keys=("deals", "items", "records", "data"),
            )
            matched.extend(_match_entities(items, prefix))
        return matched, errors

    async def _collect_entities_by_prefix(
        client: Any,
        config: Any,
        *,
        resolved_ws: str,
        entity_type: str,
        prefix: str,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        if entity_type == "crm_deals":
            return await _collect_crm_deals_by_prefix(
                client,
                config,
                resolved_ws=resolved_ws,
                prefix=prefix,
            )

        method, endpoint_template, data_key, list_keys, json_body = _LIST_SPECS[entity_type]
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        extract_items = extract_project_items if entity_type == "projects" else None

        data, error = await paginate_all(
            _do_request,
            client,
            config,
            method,
            endpoint,
            json_body=json_body,
            data_key=data_key,
            list_keys=list_keys,
            extract_items=extract_items,
            ws_slug=_extract_ws_slug_from_endpoint(endpoint),
        )
        if error is not None and entity_type == "storage":
            fallback_endpoint = f"/api/v1/ws/{resolved_ws}/storages"
            data, error = await paginate_all(
                _do_request,
                client,
                config,
                method,
                fallback_endpoint,
                data_key=data_key,
                list_keys=list_keys,
                ws_slug=_extract_ws_slug_from_endpoint(fallback_endpoint),
            )
        if error is not None:
            return [], [f"{entity_type}: {error.get('error', 'list failed')}"]

        items = _normalize_list_items(data, entity_type=entity_type, list_keys=list_keys)
        return _match_entities(items, prefix), []

    async def _delete_entity(
        client: Any,
        *,
        resolved_ws: str,
        entity_type: str,
        ref: str,
        entity_id: Any,
    ) -> str | None:
        try:
            if entity_type == "tasks":
                await client.request("DELETE", f"/api/v1/ws/{resolved_ws}/tasks/{ref}/destroy")
                return None
            if entity_type == "projects":
                await client.request("POST", f"/api/v1/ws/{resolved_ws}/projects/{ref}/destroy", json={})
                return None
            if entity_type == "payments":
                payment_id = entity_id if entity_id is not None else ref
                await client.request(
                    "DELETE",
                    f"/api/v1/ws/{resolved_ws}/payments/destroy",
                    json={"lists": [payment_id]},
                )
                return None
            if entity_type == "articles":
                archive_endpoint = f"/api/v1/ws/{resolved_ws}/articles/{ref}/update"
                await client.request("POST", archive_endpoint, json={"is_archive": True})
                await client.request("DELETE", f"/api/v1/ws/{resolved_ws}/articles/{ref}")
                return None
            if entity_type == "storage":
                delete_id = entity_id if entity_id is not None else ref
                await client.request(
                    "DELETE",
                    f"/api/v1/ws/{resolved_ws}/storages/media/destroy",
                    json={"lists": [delete_id]},
                )
                return None
            if entity_type == "crm_companies":
                raw_id = entity_id if entity_id is not None else ref
                company_id = _coerce_numeric_id(raw_id)
                if company_id is None:
                    return f"invalid company id: {raw_id!r}"
                await client.request(
                    "DELETE",
                    f"/api/v1/ws/{resolved_ws}/crm/companies",
                    json={"lists": [company_id]},
                )
                still = await find_companies_still_present(client, resolved_ws, [company_id])
                if still:
                    return (
                        f"delete_not_verified: company id {company_id} still listed after API success "
                        "(known oTask bulk DELETE issue)"
                    )
                return None
            if entity_type == "crm_deals":
                deal_id = entity_id if entity_id is not None else ref
                await client.request("DELETE", f"/api/v1/ws/{resolved_ws}/crm/deals/{deal_id}")
                return None
        except OtaskAPIError as exc:
            return exc.message or f"HTTP {exc.status_code}"
        return f"Unsupported entity type '{entity_type}'"

    @mcp_server.tool(annotations=_ann(idi=True))
    async def otask_workspace_cleanup(
        ws_slug: str,
        prefix: str,
        entity_types: list[str] | None = None,
        confirm: bool = False,
    ) -> dict[str, Any]:
        """Delete workspace entities whose name contains ``prefix`` (case-insensitive).

        ``entity_types`` may include ``tasks``, ``projects``, ``payments``,
        ``articles``, ``storage``, ``crm_companies``, and ``crm_deals`` (all
        types when omitted). Set ``confirm=True`` to delete; otherwise returns a
        dry-run preview only.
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

        config = ctx.config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        if not resolved_ws:
            return _missing_ws_error(method="LOCAL", endpoint="otask_workspace_cleanup")

        client = ctx.get_client(config)
        found: dict[str, list[dict[str, Any]]] = {key: [] for key in normalized_types}
        errors: list[str] = []
        deleted: dict[str, int] = {key: 0 for key in normalized_types}

        for entity_type in normalized_types:
            matches, list_errors = await _collect_entities_by_prefix(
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
                    delete_error = await _delete_entity(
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
