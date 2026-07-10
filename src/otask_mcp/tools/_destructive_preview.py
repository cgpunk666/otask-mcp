"""Destructive-operation preview and confirmation for ``otask_call``."""

from __future__ import annotations

import inspect
import re
from typing import Any

from ..server_core import _make_error

# ── Response envelope normalization ──────────────────────────────────

def _normalize_envelope(result: dict[str, Any]) -> dict[str, Any]:
    """Extract flat ``items`` and ``total`` from any nested tool response.

    Non-breaking: adds ``items`` and ``total`` WITHOUT removing existing keys.
    Agents can use ``r["items"]`` instead of multi-level unwrapping.
    """
    data_section: Any = result.get("data")

    # Never turn an explicit failed tool result into a successful-looking list.
    if result.get("ok") is False:
        return result

    # Path 0: {data: [...]} — flat list (check before dict guard so it's reachable)
    if isinstance(data_section, list):
        result["items"] = data_section
        result["total"] = len(data_section)
        return result

    if not isinstance(data_section, dict):
        return result

    # Path 1: {data: {data: {<plural>: {data: [...]}}}} — projects_list, tasks_list
    inner: Any = data_section.get("data")
    if isinstance(inner, dict):
        for plural_key in ("tasks", "projects", "members", "deals", "clients",
                           "payments", "articles", "contacts", "companies", "funnels"):
            container = inner.get(plural_key)
            if isinstance(container, dict):
                items = container.get("data")
                if isinstance(items, list):
                    result["items"] = items
                    result["total"] = len(items)
                    return result
            elif isinstance(container, list):
                result["items"] = container
                result["total"] = len(container)
                return result

    # Path 1b: {data: {data: [...]}} — inner is a flat list
    # Covers {data:{success:true, data:[...]}} (live otask_call variant).
    if isinstance(inner, list):
        result["items"] = inner
        result["total"] = len(inner)
        return result

    # Path 2a: {data: {items: [...], count: N}} — items at data_section with explicit count
    # Covers board fallback shape {ok, data:{count:N, items:[...]}}.
    items = data_section.get("items")
    if isinstance(items, list):
        result["items"] = items
        count = data_section.get("count")
        if isinstance(count, (int, float)):
            result["total"] = int(count)
        else:
            result["total"] = len(items)
        return result

    # Path 2: {data: {tasks: [...], stats: {tasks_created: N}}} — bootstrap
    for key in ("tasks",):
        items = data_section.get(key)
        if isinstance(items, list):
            result["items"] = items
            stats = data_section.get("stats", {})
            if isinstance(stats, dict):
                result["total"] = stats.get(f"{key}_created", len(items))
            else:
                result["total"] = len(items)
            return result

    # Path 3: {data: {candidates: [...]}} — resolve
    items = data_section.get("candidates")
    if isinstance(items, list):
        result["items"] = items
        result["total"] = len(items)
        return result

    return result


# Keep in sync with discovery destructive guards (suffix / action tokens).
_DANGEROUS_SUFFIXES: tuple[str, ...] = (
    "_delete",
    "_destroy",
    "_remove",
    "_archive",
)

_DESTRUCTIVE_ACTION_TOKENS: tuple[str, ...] = (
    "delete",
    "destroy",
    "remove",
    "archive",
)

_PREVIEW_TOOL_OVERRIDES: dict[str, str] = {
    "otask_payments_delete": "otask_payments_list",
    "otask_member_remove": "otask_member_get",
    "otask_member_destroy": "otask_member_get",
    "otask_task_tag_remove": "otask_task_get",
    "otask_task_remove_reminder": "otask_task_get",
    "otask_project_media_destroy": "otask_project_get",
    "otask_tag_delete": "otask_tags_list",
}

_CONSOLIDATED_PREVIEW_ACTION: dict[tuple[str, str], str] = {
    ("otask_article", "delete"): "get",
    ("otask_storage", "delete"): "browse",
    ("otask_payment", "delete"): "list",
    ("otask_tag", "delete"): "list",
    ("otask_crm_funnel", "delete"): "list",
    ("otask_crm_funnel", "status_delete"): "status_list",
}

_CONSOLIDATED_TAG_DELETE_PREVIEW_TOOL = "otask_tags_list"


def action_is_destructive(action: Any) -> bool:
    """Return True when a consolidated-tool action is destructive."""

    if not isinstance(action, str):
        return False
    normalized = action.strip().casefold()
    return any(token in normalized for token in _DESTRUCTIVE_ACTION_TOKENS)


def tool_name_is_destructive(tool_name: str) -> bool:
    """Return True when a tool name denotes a destructive operation."""

    lower = tool_name.casefold()
    return any(lower.endswith(suffix) for suffix in _DANGEROUS_SUFFIXES)


def tool_has_destructive_hint(tool_obj: Any | None) -> bool:
    """Return True when the tool annotation marks destructiveHint."""

    if tool_obj is None:
        return False
    annotations = getattr(tool_obj, "annotations", None)
    if annotations is None:
        return False
    return bool(getattr(annotations, "destructiveHint", False))


def classify_destructive_call(
    tool_name: str,
    kwargs: dict[str, Any],
    *,
    tool_obj: Any | None = None,
) -> bool:
    """Return True if ``otask_call`` would perform a destructive operation."""

    if tool_name == "otask_raw_request":
        return False
    if tool_name_is_destructive(tool_name):
        return True
    if action_is_destructive(kwargs.get("action")):
        return True
    return tool_has_destructive_hint(tool_obj)


def resolve_operation(tool_name: str, kwargs: dict[str, Any]) -> str:
    """Human-facing operation label for confirmation envelopes."""

    action = kwargs.get("action")
    if isinstance(action, str) and action.strip():
        normalized = action.strip().casefold()
        if "delete" in normalized or normalized in _DESTRUCTIVE_ACTION_TOKENS:
            return normalized
    for suffix in ("_delete", "_destroy", "_remove", "_archive"):
        if tool_name.casefold().endswith(suffix):
            return suffix.lstrip("_")
    return "delete"


def _infer_entity_type(tool_name: str) -> str:
    name = tool_name.removeprefix("otask_")
    for suffix in ("_delete", "_destroy", "_remove", "_archive"):
        if name.endswith(suffix):
            return name[: -len(suffix)].replace("_", " ")
    if name in ("article", "storage", "payment", "member", "tag", "crm_funnel"):
        return name.replace("_", " ")
    parts = name.split("_")
    return parts[0] if parts else "entity"


def _first_present(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return None


def _normalize_assignees(raw: Any) -> list[Any]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    return [raw]


def _entity_from_record(
    record: dict[str, Any],
    *,
    entity_type: str,
    fallback: dict[str, Any] | None = None,
) -> dict[str, Any]:
    entity: dict[str, Any] = {"type": entity_type}
    slug = _first_present(record, "slug", "task_slug", "article_slug", "project_slug")
    if slug is not None:
        entity["slug"] = slug
    entity_id = _first_present(
        record,
        "id",
        "task_id",
        "member_id",
        "payment_id",
        "tag_id",
        "company_id",
        "contact_id",
        "deal_id",
        "funnel",
        "status",
        "media_id",
    )
    if entity_id is not None:
        entity["id"] = entity_id
    title = _first_present(record, "name", "title", "subject")
    if title is not None:
        entity["title"] = title
    project = record.get("project")
    if isinstance(project, dict):
        entity["project"] = {
            k: project[k]
            for k in ("id", "slug", "name", "title")
            if k in project
        }
    elif project is not None:
        entity["project"] = project
    performers = _first_present(record, "performers", "assignees", "members")
    if performers:
        entity["assignees"] = _normalize_assignees(performers)
    if fallback:
        for key, value in fallback.items():
            if key not in entity and value is not None:
                entity[key] = value
    return entity


def _unwrap_record(data: dict[str, Any]) -> dict[str, Any]:
    """Unwrap nested API payloads (``{"data": {...}}``, ``{"deal": {...}}``)
    so identity fields (id/name/slug) are visible to entity extraction."""

    current = data
    for _ in range(3):
        if _first_present(current, "id", "deal_id", "payment_id", "task_id") is not None or _first_present(
            current, "name", "title", "subject"
        ) is not None:
            return current
        for key in ("data", "deal", "item", "record", "result"):
            nested = current.get(key)
            if isinstance(nested, dict):
                current = nested
                break
        else:
            return current
    return current


def _entities_from_preview_data(
    tool_name: str,
    call_kwargs: dict[str, Any],
    preview_result: dict[str, Any],
) -> list[dict[str, Any]]:
    entity_type = _infer_entity_type(tool_name)
    fallback = {
        k: v
        for k, v in call_kwargs.items()
        if k
        in (
            "task_slug",
            "article_slug",
            "project_slug",
            "member_id",
            "payment_ids",
            "ids",
            "tag_id",
            "company_slug",
            "company_id",
            "contact_slug",
            "deal_slug",
            "deal_id",
            "funnel",
            "status",
            "media_ids",
            "ws_slug",
        )
        and v is not None
    }

    if preview_result.get("ok") is not True:
        if fallback:
            return [_entity_from_record({}, entity_type=entity_type, fallback=fallback)]
        return []

    data = preview_result.get("data")
    entities: list[dict[str, Any]] = []

    payment_ids = call_kwargs.get("payment_ids") or call_kwargs.get("ids")
    if payment_ids and isinstance(data, (list, dict)):
        id_set = {str(x) for x in payment_ids}
        items: list[Any]
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = []
            for key in ("payments", "items", "data", "records"):
                nested = data.get(key)
                if isinstance(nested, list):
                    items = nested
                    break
        else:
            items = []
        for item in items:
            if not isinstance(item, dict):
                continue
            item_id = _first_present(item, "id", "payment_id")
            if item_id is not None and str(item_id) in id_set:
                entities.append(_entity_from_record(item, entity_type=entity_type))
        if entities:
            return entities

    if isinstance(data, dict):
        record = _unwrap_record(data)
        entities.append(_entity_from_record(record, entity_type=entity_type, fallback=fallback))
        return entities

    if isinstance(data, list):
        for item in data[:20]:
            if isinstance(item, dict):
                entities.append(_entity_from_record(item, entity_type=entity_type))
        if not entities and fallback:
            entities.append(_entity_from_record({}, entity_type=entity_type, fallback=fallback))
        return entities

    if fallback:
        return [_entity_from_record({}, entity_type=entity_type, fallback=fallback)]
    return []


def build_impact_warnings(tool_name: str, kwargs: dict[str, Any]) -> list[str]:
    """Return short impact lines for a pending destructive call."""

    warnings: list[str] = []
    operation = resolve_operation(tool_name, kwargs)

    if tool_name == "otask_workspace_cleanup":
        warnings.append("Matching entities will be permanently deleted when confirm=True.")
        warnings.append("Always review dry_run counts before confirming cleanup.")
    elif tool_name == "otask_payments_delete" or (
        tool_name == "otask_payment" and kwargs.get("action") == "delete"
    ):
        ids = kwargs.get("payment_ids") or kwargs.get("ids") or []
        count = len(ids) if isinstance(ids, list) else 1
        warnings.append(f"{count} payment(s) will be removed; this affects financial records.")
    elif tool_name.startswith("otask_member") or tool_name == "otask_member":
        warnings.append("Member will lose workspace access; invitations may be cancelled.")
    elif "crm" in tool_name and operation != "delete":
        warnings.append("CRM pipeline stage will be removed; deals may reference this stage.")
    elif tool_name.startswith("otask_task") or tool_name == "otask_article":
        warnings.append("Deletion is permanent after archive steps (where applicable).")
    elif tool_name.startswith("otask_project") or tool_name.startswith("otask_board"):
        warnings.append("Project/board structure may be removed for all workspace members.")
    elif tool_name == "otask_storage" or tool_name.startswith("otask_storage"):
        media_ids = kwargs.get("media_ids") or []
        count = len(media_ids) if isinstance(media_ids, list) else 0
        if count:
            warnings.append(f"{count} storage item(s) will be destroyed.")
        else:
            warnings.append("Storage media will be destroyed.")
    else:
        warnings.append("This operation cannot be undone.")

    warnings.append(
        "Re-run the same call with confirm_destructive=True only after explicit user approval."
    )
    return warnings


def resolve_preview_invocation(
    tool_name: str,
    kwargs: dict[str, Any],
) -> tuple[str, dict[str, Any]] | None:
    """Map a destructive call to a read-only preview tool invocation."""

    action = kwargs.get("action")
    if isinstance(action, str) and action_is_destructive(action):
        normalized = action.strip().casefold()
        if tool_name == "otask_tag" and normalized == "delete":
            preview_args = {k: v for k, v in kwargs.items() if k != "action"}
            return _CONSOLIDATED_TAG_DELETE_PREVIEW_TOOL, preview_args
        preview_action = _CONSOLIDATED_PREVIEW_ACTION.get((tool_name, normalized))
        if preview_action:
            preview_args = dict(kwargs)
            preview_args["action"] = preview_action
            return tool_name, preview_args
        return None

    override = _PREVIEW_TOOL_OVERRIDES.get(tool_name)
    if override:
        preview_args = dict(kwargs)
        if tool_name == "otask_payments_delete":
            preview_args = {k: v for k, v in kwargs.items() if k in ("ws_slug",)}
        return override, preview_args

    if tool_name == "otask_workspace_cleanup":
        preview_args = dict(kwargs)
        preview_args["confirm"] = False
        return tool_name, preview_args

    for suffix in _DANGEROUS_SUFFIXES:
        if tool_name.casefold().endswith(suffix):
            preview_name = tool_name[: -len(suffix)] + "_get"
            return preview_name, dict(kwargs)
    return None


async def invoke_registered_tool(tool_obj: Any, kwargs: dict[str, Any]) -> Any:
    """Invoke a tool function from the registry (async-native)."""

    fn = tool_obj.fn
    result = fn(**kwargs)
    if inspect.iscoroutine(result):
        return await result
    return result


def lookup_tool_object(
    mcp_server: Any,
    tool_name: str,
) -> tuple[Any | None, bool]:
    """Resolve tool from exposed manager or full registry."""

    exposed_tools = mcp_server._tool_manager._tools
    tool_obj = exposed_tools.get(tool_name)
    if tool_obj is not None:
        return tool_obj, True
    try:
        from ..server import _FULL_TOOL_REGISTRY as full_registry
    except ImportError:
        full_registry = {}
    tool_obj = full_registry.get(tool_name)
    if tool_obj is not None:
        return tool_obj, False
    return None, False


def build_confirmation_required(
    *,
    tool_name: str,
    args: dict[str, Any],
    compact: bool,
    entities: list[dict[str, Any]],
    impact: list[str],
    preview_error: str | None = None,
) -> dict[str, Any]:
    """Standard envelope when destructive ``otask_call`` lacks confirmation."""

    payload: dict[str, Any] = {
        "ok": False,
        "error": (
            "Destructive operation requires explicit confirmation. "
            "Review entities and impact, then retry with confirm_destructive=True."
        ),
        "error_code": "confirmation_required",
        "operation": resolve_operation(tool_name, args),
        "entities": entities,
        "impact": impact,
        "retry": {
            "tool_name": tool_name,
            "args": args,
            "confirm_destructive": True,
            "compact": compact,
        },
    }
    if preview_error:
        payload["preview_error"] = preview_error
    return payload


async def build_destructive_confirmation(
    mcp_server: Any,
    *,
    tool_name: str,
    args: dict[str, Any],
    compact: bool,
) -> dict[str, Any]:
    """Build confirmation_required response with read-only preview when possible."""

    kwargs = args if isinstance(args, dict) else {}
    impact = build_impact_warnings(tool_name, kwargs)
    preview = resolve_preview_invocation(tool_name, kwargs)
    entities: list[dict[str, Any]] = []
    preview_error: str | None = None

    if preview is not None:
        preview_tool, preview_kwargs = preview
        preview_obj, _exposed = lookup_tool_object(mcp_server, preview_tool)
        if preview_obj is None:
            preview_error = f"Preview tool '{preview_tool}' not found in registry."
        else:
            try:
                preview_result = await invoke_registered_tool(preview_obj, preview_kwargs)
                if isinstance(preview_result, dict):
                    entities = _entities_from_preview_data(
                        tool_name, kwargs, preview_result
                    )
                    if preview_result.get("ok") is not True:
                        preview_error = str(
                            preview_result.get("error") or "Preview read failed"
                        )
            except Exception as exc:
                preview_error = f"Preview invoke failed: {exc}"

    if not entities:
        entity_type = _infer_entity_type(tool_name)
        entities = [
            _entity_from_record(
                {},
                entity_type=entity_type,
                fallback={
                    k: v
                    for k, v in kwargs.items()
                    if v is not None
                    and re.match(
                        r".*(slug|_id|ids)$",
                        k,
                        flags=re.IGNORECASE,
                    )
                },
            )
        ]

    return build_confirmation_required(
        tool_name=tool_name,
        args=kwargs,
        compact=compact,
        entities=entities,
        impact=impact,
        preview_error=preview_error,
    )


async def execute_otask_call(
    mcp_server: Any,
    *,
    tool_name: str,
    args: dict[str, Any] | None,
    compact: bool,
    confirm_destructive: bool,
    compact_fn: Any,
) -> dict[str, Any]:
    """Core ``otask_call`` implementation shared with batch."""

    kwargs = args if isinstance(args, dict) else {}

    if tool_name == "otask_raw_request":
        from ..server_core import _validation_error

        return _validation_error(
            method="otask_call",
            endpoint="",
            error="otask_call cannot invoke otask_raw_request — it is permanently blocked.",
        )

    tool_obj, _exposed = lookup_tool_object(mcp_server, tool_name)

    if tool_obj is None:
        from ..server_core import _validation_error

        return _validation_error(
            method="otask_call",
            endpoint="",
            error=(
                f"Tool '{tool_name}' not found. "
                "Use otask_tool_search to discover available tools."
            ),
        )

    # Destructive confirmation gate — always active per ADR-004.
    # Accept confirm_destructive at gateway level OR inside domain tool args.
    effective_confirm = confirm_destructive or bool(kwargs.pop("confirm_destructive", False))

    if classify_destructive_call(tool_name, kwargs, tool_obj=tool_obj):
        if not effective_confirm:
            return await build_destructive_confirmation(
                mcp_server,
                tool_name=tool_name,
                args=kwargs,
                compact=compact,
            )

    try:
        result = await invoke_registered_tool(tool_obj, kwargs)
        if isinstance(result, dict):
            result["_called_via"] = "otask_call"
            result["_called_tool"] = tool_name
            # Normalize: ensure every successful otask_call result carries "ok": True
            # for consistent contract behavior.
            result.setdefault("ok", True)
            # Normalize: add flat items/total for agent DX
            _normalize_envelope(result)
            if compact:
                data = result.get("data")
                if data is not None:
                    result["data"] = compact_fn(data)
        return result
    except TypeError as exc:
        msg = str(exc)
        missing_fields: list[str] = []
        if "missing" in msg and "required" in msg:
            m = re.search(r"missing \d+ required positional arguments?: '(.+)'", msg)
            if m:
                missing_fields = [p.strip("'") for p in m.group(1).split("' and '")]
        return {
            "ok": False,
            "error": f"otask_call: missing required arguments for '{tool_name}' — {msg}",
            "tool_name": tool_name,
            "missing_args": missing_fields,
            "hint": (
                "The tool expects these as positional arguments. "
                "Pass them inside the 'args' dict, e.g. "
                f"otask_call(tool_name='{tool_name}', args={{..., {', '.join(f'{f}=...' for f in missing_fields) or 'param'}: ...}})."
            ),
            "_meta": {"ok": False, "error_type": "TypeError", "tool_name": tool_name},
        }
    except Exception as exc:
        return _make_error(
            f"otask_call failed for '{tool_name}': {exc}",
            detail={
                "tool_name": tool_name,
                "args": args,
                "error_type": type(exc).__name__,
            },
        )
