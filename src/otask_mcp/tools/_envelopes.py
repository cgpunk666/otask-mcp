"""Shared helpers for oTask API response envelopes and merge bodies."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from ..client import OtaskAPIError
from ..server_core import _do_request, _validation_error

DEFAULT_LIST_KEYS: tuple[str, ...] = (
    "data",
    "payments",
    "tasks",
    "items",
    "records",
    "results",
    "rows",
)

_PAYMENT_TYPE_ALIASES: dict[str, int] = {
    "expense": 200,
    "income": 100,
}

DEFAULT_TAG_COLOR = "#338BFF"


def first_present(*values: Any) -> Any:
    """Return the first non-empty value (for param alias coalescing)."""

    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return None


def unwrap_list(
    payload: Any,
    *,
    keys: tuple[str, ...] = DEFAULT_LIST_KEYS,
) -> list[dict[str, Any]]:
    """Find a list of dict items in common oTask response envelopes."""

    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []

    for key in keys:
        value = payload.get(key)
        if isinstance(value, list):
            items = [item for item in value if isinstance(item, dict)]
            if items:
                return items
        if isinstance(value, dict):
            nested = unwrap_list(value, keys=keys)
            if nested:
                return nested
    return []


def payment_type_id(raw: Any) -> int | None:
    """Normalize payment type to numeric type_id (100=income, 200=expense)."""

    if raw is None:
        return None

    if isinstance(raw, dict):
        if raw.get("type_id") is not None:
            return payment_type_id(raw.get("type_id"))
        if raw.get("type") is not None:
            return payment_type_id(raw.get("type"))
        nested = raw.get("id")
        if nested is not None:
            return payment_type_id(nested)
        return None

    if isinstance(raw, bool):
        return None

    if isinstance(raw, int):
        return raw if raw in (100, 200) else None

    if isinstance(raw, str):
        stripped = raw.strip().lower()
        # Normalize Unicode (e.g. superscript digits '¹' → '1') before int conversion
        normalized = unicodedata.normalize("NFKC", stripped)
        if normalized.isdigit():
            value = int(normalized)
            return value if value in (100, 200) else None
        return _PAYMENT_TYPE_ALIASES.get(stripped)

    return None


def _task_priority_id(task_obj: dict[str, Any]) -> int | str | None:
    direct = task_obj.get("priority_id")
    if direct not in (None, 0, "0"):
        return direct

    priority_raw = task_obj.get("priority")
    if isinstance(priority_raw, dict):
        nested = priority_raw.get("id")
        if nested not in (None, 0, "0"):
            return nested
    elif priority_raw not in (None, 0, "0"):
        return priority_raw
    return None


def _task_board_column_id(task_obj: dict[str, Any]) -> int | str | None:
    for field in ("board_column", "column", "status", "statuses_options"):
        raw = task_obj.get(field)
        if isinstance(raw, dict) and raw.get("id") is not None:
            return raw["id"]
        if isinstance(raw, (int, str)) and raw is not None:
            return raw

    return task_obj.get("board_column_id") or task_obj.get("column_id") or task_obj.get("status_id")


def _normalize_performer_ids(raw: Any) -> list[int]:
    if not isinstance(raw, list):
        return []

    performer_ids: list[int] = []
    for performer in raw:
        if isinstance(performer, int):
            performer_ids.append(performer)
        elif isinstance(performer, dict) and performer.get("id") is not None:
            pid = performer["id"]
            if isinstance(pid, int):
                performer_ids.append(pid)
            elif isinstance(pid, str) and pid.isdigit():
                performer_ids.append(int(pid))
        elif isinstance(performer, str) and performer.isdigit():
            performer_ids.append(int(performer))
    return performer_ids


def merge_task_patch_body(task_obj: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Build a merged task PATCH body from current task state and caller overrides.

    Omits unset optional fields. Never includes ``priority_id=0`` unless the caller
    explicitly provided ``priority_id`` in overrides.
    """

    current_performers = _normalize_performer_ids(task_obj.get("performers"))
    merged_performers = (
        _normalize_performer_ids(overrides["performers"])
        if "performers" in overrides
        else current_performers
    )

    body: dict[str, Any] = {
        "name": overrides.get("name", task_obj.get("name") or task_obj.get("title")),
        "description": overrides.get("description", task_obj.get("description")),
        "performers": merged_performers,
        "end_at": overrides.get("end_at", task_obj.get("end_at")),
        "board_column_id": overrides.get("board_column_id", _task_board_column_id(task_obj)),
    }

    if "priority_id" in overrides:
        body["priority_id"] = overrides["priority_id"]
    else:
        current_priority_id = _task_priority_id(task_obj)
        if current_priority_id is not None:
            body["priority_id"] = current_priority_id

    if "project_id" in overrides and overrides.get("project_id") is not None:
        body["project_id"] = overrides["project_id"]
    elif task_obj.get("project_id") is not None:
        body["project_id"] = task_obj["project_id"]
    elif isinstance(task_obj.get("project"), dict) and task_obj["project"].get("id") is not None:
        body["project_id"] = task_obj["project"]["id"]

    if task_obj.get("board_id") is not None:
        body["board_id"] = task_obj["board_id"]
    elif isinstance(task_obj.get("board"), dict) and task_obj["board"].get("id") is not None:
        body["board_id"] = task_obj["board"]["id"]

    if "tags" in overrides:
        body["tags"] = extract_tag_ids_from_tags_value(overrides["tags"])
    elif "tag_ids" in overrides:
        body["tags"] = extract_tag_ids_from_tags_value(overrides["tag_ids"])
    else:
        current_tag_ids = extract_tag_ids_from_task(task_obj)
        if current_tag_ids:
            body["tags"] = current_tag_ids

    cleaned = {key: value for key, value in body.items() if value is not None}
    if "tags" in overrides or "tag_ids" in overrides:
        cleaned["tags"] = extract_tag_ids_from_tags_value(
            overrides["tags"] if "tags" in overrides else overrides["tag_ids"]
        )
    return cleaned


def build_task_move_update_body(
    task_obj: dict[str, Any], board_column_id: int | str
) -> dict[str, Any]:
    """Minimal task update body for kanban move fallback.

    Sends move identifiers plus the task's own ``name`` (API requires it on update).
    Never copies nested parent ``task`` fields — caller must pass the child row from
    ``extract_task_object``.
    """

    body: dict[str, Any] = {"board_column_id": board_column_id}

    task_name = task_obj.get("name") or task_obj.get("title")
    if task_name is not None:
        body["name"] = task_name

    priority_id = task_obj.get("priority_id")
    if priority_id is None and isinstance(task_obj.get("priority"), dict):
        priority_id = task_obj["priority"].get("id")
    if priority_id is not None:
        body["priority_id"] = priority_id

    if task_obj.get("board_id") is not None:
        body["board_id"] = task_obj["board_id"]
    elif isinstance(task_obj.get("board"), dict) and task_obj["board"].get("id") is not None:
        body["board_id"] = task_obj["board"]["id"]

    if task_obj.get("project_id") is not None:
        body["project_id"] = task_obj["project_id"]
    elif isinstance(task_obj.get("project"), dict) and task_obj["project"].get("id") is not None:
        body["project_id"] = task_obj["project"]["id"]

    return {key: value for key, value in body.items() if value is not None}


def merge_task_update_body(task_obj: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Build a merged task update body for ``otask_task_update`` partial JSON bodies."""

    return merge_task_patch_body(task_obj, overrides)


def extract_tag_ids_from_tags_value(tags: Any) -> list[int]:
    """Normalize tag relation payloads to a list of integer tag ids."""

    if not isinstance(tags, list):
        return []

    ids: list[int] = []
    for item in tags:
        if isinstance(item, dict):
            raw_id = item.get("id")
        else:
            raw_id = item
        if raw_id is None:
            continue
        try:
            ids.append(int(raw_id))
        except (TypeError, ValueError):
            continue
    return ids


def extract_tag_ids_from_task(task_obj: dict[str, Any]) -> list[int]:
    """Return tag ids currently attached to a task object."""

    if not isinstance(task_obj, dict):
        return []
    return extract_tag_ids_from_tags_value(task_obj.get("tags"))


def extract_tags_from_list_payload(payload: Any) -> list[dict[str, Any]]:
    """Extract tag dicts from ``GET /kanbans/tags`` and similar envelopes."""

    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, dict) and isinstance(data.get("tags"), list):
            return [item for item in data["tags"] if isinstance(item, dict)]
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
    return unwrap_list(payload, keys=("tags", "data", "items"))


def build_task_tags_update_body(task_obj: dict[str, Any], tag_ids: list[int]) -> dict[str, Any]:
    """Build a merged task update body that replaces attached tags."""

    body = merge_task_update_body(task_obj, {})
    body["tags"] = tag_ids
    return body


def resolve_tag_ids_by_name(
    available_tags: list[dict[str, Any]],
    tag_names: list[str] | None,
) -> tuple[list[int], list[str]]:
    """Resolve tag names to ids using a workspace tag catalog."""

    if not tag_names:
        return [], []

    lookup: dict[str, int] = {}
    for tag in available_tags:
        if not isinstance(tag, dict):
            continue
        name = tag.get("name")
        tag_id = tag.get("id")
        if isinstance(name, str) and name.strip() and tag_id is not None:
            lookup[name.strip().casefold()] = int(tag_id)

    resolved: list[int] = []
    missing: list[str] = []
    for raw_name in tag_names:
        if not isinstance(raw_name, str) or not raw_name.strip():
            continue
        key = raw_name.strip().casefold()
        tag_id = lookup.get(key)
        if tag_id is None:
            missing.append(raw_name.strip())
        else:
            resolved.append(tag_id)
    return resolved, missing


def extract_created_task_identity(payload: Any) -> tuple[str | None, int | str | None]:
    """Extract created task slug/id from heterogeneous nested create responses."""

    if not isinstance(payload, dict):
        return (None, None)

    def _pick(dct: dict[str, Any]) -> tuple[str | None, int | str | None]:
        slug_raw = dct.get("slug")
        child_slug = (
            str(slug_raw).strip() if isinstance(slug_raw, str) and slug_raw.strip() else None
        )
        child_id = dct.get("id")
        return child_slug, child_id

    data_inner = payload.get("data")
    if isinstance(data_inner, dict):
        nested_task = data_inner.get("task")
        if isinstance(nested_task, dict):
            slug, child_id = _pick(nested_task)
            if slug:
                return slug, child_id

    for container in (
        payload,
        data_inner if isinstance(data_inner, dict) else None,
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


def extract_subtasks_from_task(task_obj: dict[str, Any]) -> list[dict[str, Any]]:
    """Return child tasks embedded on a task GET payload."""

    for key in ("subtasks", "children", "child_tasks", "sub_tasks"):
        value = task_obj.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            nested = unwrap_list(value, keys=("subtasks", "children", "items", "data", "tasks"))
            if nested:
                return nested
    return []


def build_tasks_list_params(
    *,
    compact_params,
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
) -> dict[str, Any]:
    """Map MCP task list filters to oTask ``/tasks`` query parameter names."""

    params = compact_params(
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
            "search": search,
            "query": search,
            "title": search,
            "name": search,
        }
    )

    if project is not None:
        project_text = str(project).strip()
        if project_text.isdigit():
            params["project_id"] = int(project_text)
            params["filter[project]"] = project_text
        else:
            params["filter[project]"] = project_text

    return params


def clamp_tasks_list_payload(
    payload: Any,
    *,
    page: int | None,
    per_page: int | None,
) -> Any:
    """Clamp task list payloads when upstream ignores ``per_page`` on ``GET /tasks``."""

    if not isinstance(per_page, int) or per_page <= 0 or not isinstance(payload, dict):
        return payload

    resolved_page = page if isinstance(page, int) and page > 0 else 1
    updated = dict(payload)

    def _apply(node: dict[str, Any]) -> bool:
        tasks = node.get("tasks")
        if not isinstance(tasks, list):
            return False

        original_count = len(tasks)
        if original_count <= per_page:
            clamped = tasks
        else:
            clamped = tasks[:per_page]
            node["tasks"] = clamped

        meta = node.get("meta")
        if not isinstance(meta, dict):
            meta = {}
            node["meta"] = meta

        total = meta.get("total", original_count)
        try:
            total_int = int(total)
        except (TypeError, ValueError):
            total_int = original_count

        meta["per_page"] = per_page
        meta["current_page"] = resolved_page
        if clamped:
            meta["from"] = (resolved_page - 1) * per_page + 1
            meta["to"] = min(resolved_page * per_page, total_int)
        if total_int > 0 and per_page > 0:
            meta["last_page"] = max(1, (total_int + per_page - 1) // per_page)

        return True

    if isinstance(updated.get("data"), dict) and _apply(updated["data"]):
        return updated

    if _apply(updated):
        return updated

    return payload


def _task_project_match(task: dict[str, Any], project: str | int) -> bool:
    target = str(project).strip()
    if not target:
        return True

    project_id = task.get("project_id")
    if project_id is not None and str(project_id) == target:
        return True

    project_obj = task.get("project")
    if isinstance(project_obj, dict):
        for field in ("id", "slug"):
            value = project_obj.get(field)
            if value is not None and str(value) == target:
                return True
    return False


def _parse_task_date(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _task_end_at_in_range(task: dict[str, Any], date_from: str | None, date_to: str | None) -> bool:
    end_at = task.get("end_at") or task.get("deadline") or task.get("localtz_end_at")
    parsed = _parse_task_date(end_at)
    if parsed is None:
        return False

    if date_from:
        start = _parse_task_date(f"{date_from}T00:00:00+00:00")
        if start is not None and parsed < start:
            return False
    if date_to:
        end = _parse_task_date(f"{date_to}T23:59:59+00:00")
        if end is not None and parsed > end:
            return False
    return True


def _task_text_field(task: dict[str, Any], key: str) -> str:
    """Return a normalized string from a task field, or empty string when unset."""

    value = task.get(key)
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _soft_text_contains(haystack: str, needle: str) -> bool:
    """Case-insensitive substring match with light stemming for inflected text."""

    if not haystack or not needle:
        return False
    folded_haystack = haystack.casefold()
    folded_needle = needle.casefold()
    if folded_needle in folded_haystack:
        return True

    for word in folded_haystack.split():
        if folded_needle in word or word in folded_needle:
            return True
        for trim in (1, 2):
            if len(folded_needle) > trim + 2 and folded_needle[:-trim] in word:
                return True
    return False


def _task_search_match(task: dict[str, Any], search: str) -> bool:
    needle = search.strip()
    if not needle:
        return True
    for key in ("name", "title", "description", "comment"):
        haystack = _task_text_field(task, key)
        if haystack and _soft_text_contains(haystack, needle):
            return True
    return False


def strip_task_search_params(params: dict[str, Any]) -> dict[str, Any]:
    """Remove server-side search keys so client-side filtering can scan all tasks."""

    cleaned = dict(params)
    for key in ("search", "query", "title", "name"):
        cleaned.pop(key, None)
    return cleaned


_PRIORITY_ALIASES: dict[str, int] = {
    "low": 1,
    "medium": 2,
    "normal": 2,
    "high": 3,
    "critical": 4,
    "urgent": 4,
    "низкий": 1,
    "средний": 2,
    "высокий": 3,
    "критический": 4,
}


def resolve_priority_id(
    *,
    priority: str | int | None = None,
    priority_id: int | str | None = None,
) -> tuple[int | str | None, dict[str, Any] | None]:
    """Resolve ``priority`` shorthand to ``priority_id`` when only a label was given."""

    if priority_id is not None:
        if isinstance(priority_id, str) and not priority_id.strip():
            priority_id = None
        else:
            return priority_id, None

    if priority is None:
        return None, None

    if isinstance(priority, int):
        return priority, None

    text = str(priority).strip()
    if not text:
        return None, None
    if text.isdigit():
        return int(text), None

    resolved = _PRIORITY_ALIASES.get(text.casefold())
    if resolved is not None:
        return resolved, None

    return None, {
        "method": "LOCAL",
        "endpoint": "resolve_priority_id",
        "error": f"Unknown priority shorthand '{priority}'",
        "field": "priority",
    }


def task_reference_keys(task: dict[str, Any]) -> list[str]:
    """Stable lookup keys for merging kanban placement onto list rows."""

    keys: list[str] = []
    for field in ("slug", "id"):
        value = task.get(field)
        if value is not None and str(value).strip():
            keys.append(f"{field}:{value}")
    return keys


def _board_payload_root(payload: Any) -> Any:
    if isinstance(payload, dict):
        nested = payload.get("data")
        if isinstance(nested, dict):
            return nested
        return payload
    return payload


def extract_kanban_placements_from_board_payload(
    payload: Any,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Build task→column placement index from a project board payload.

    The workspace ``GET /tasks`` list often returns a stale ``board_column_id``
    (typically the first column). Board payloads reflect the kanban columns
    agents see in the UI.
    """

    index: dict[str, dict[str, Any]] = {}
    columns_by_id: dict[str, dict[str, Any]] = {}
    root = _board_payload_root(payload)

    def _register_column(column: dict[str, Any]) -> dict[str, Any] | None:
        col_id = column.get("id") or column.get("task_column_id") or column.get("board_column_id")
        if col_id is None:
            return None
        normalized = {
            "id": col_id,
            "name": column.get("name") or column.get("title"),
            "type": column.get("type"),
            "slug": column.get("slug"),
        }
        columns_by_id[str(col_id)] = normalized
        return normalized

    def _register_task(task: dict[str, Any], column: dict[str, Any] | None, column_id: Any) -> None:
        col_id = column_id
        if col_id is None and column is not None:
            col_id = column.get("id")
        placement: dict[str, Any] = {}
        if col_id is not None:
            placement["board_column_id"] = col_id
        if column is not None:
            placement["board_column"] = column
            if column.get("name"):
                placement["column_name"] = column.get("name")
        if not placement:
            return
        for key in task_reference_keys(task):
            index[key] = placement

    column_groups: list[Any] = []
    if isinstance(root, dict):
        for key in ("columns", "statuses", "board_columns", "task_columns", "task_statuses"):
            value = root.get(key)
            if isinstance(value, list):
                column_groups.extend(value)
            elif isinstance(value, dict):
                column_groups.extend(item for item in value.values() if isinstance(item, dict))

    for group in column_groups:
        if not isinstance(group, dict):
            continue
        column = _register_column(group)
        nested_tasks = (
            group.get("tasks")
            or group.get("items")
            or group.get("records")
            or group.get("cards")
            or []
        )
        if isinstance(nested_tasks, dict):
            nested_tasks = list(nested_tasks.values())
        if not isinstance(nested_tasks, list):
            continue
        col_id = group.get("id") or group.get("task_column_id") or group.get("board_column_id")
        for task in nested_tasks:
            if isinstance(task, dict):
                _register_task(task, column, col_id)

    flat_tasks = unwrap_list(payload, keys=("tasks", "items", "records", "data"))
    for task in flat_tasks:
        if not isinstance(task, dict):
            continue
        keys = task_reference_keys(task)
        if any(key in index for key in keys):
            continue
        column = _column_from_task(task)
        if column is not None and column.get("id") is not None:
            normalized = {
                "id": column.get("id"),
                "name": column.get("name"),
                "type": None,
                "slug": column.get("slug"),
            }
            columns_by_id[str(column["id"])] = normalized
            _register_task(task, normalized, column.get("id"))

    columns = list(columns_by_id.values())
    columns.sort(
        key=lambda item: (
            str(item.get("position") or ""),
            str(item.get("name") or ""),
            str(item.get("id") or ""),
        )
    )
    return index, columns


def apply_kanban_placements(
    tasks: list[dict[str, Any]],
    placements: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Overlay board-derived kanban fields onto ``GET /tasks`` rows."""

    if not placements:
        return tasks, 0

    updated = 0
    enriched: list[dict[str, Any]] = []
    for task in tasks:
        if not isinstance(task, dict):
            enriched.append(task)
            continue
        merged = dict(task)
        placement: dict[str, Any] | None = None
        for key in task_reference_keys(merged):
            candidate = placements.get(key)
            if candidate is not None:
                placement = candidate
                break
        if placement is None:
            enriched.append(merged)
            continue

        changed = False
        new_col_id = placement.get("board_column_id")
        if new_col_id is not None and merged.get("board_column_id") != new_col_id:
            merged["board_column_id"] = new_col_id
            changed = True
        board_column = placement.get("board_column")
        if isinstance(board_column, dict):
            merged["board_column"] = board_column
            changed = True
        column_name = placement.get("column_name")
        if column_name and merged.get("column_name") != column_name:
            merged["column_name"] = column_name
            changed = True
        if changed:
            updated += 1
        enriched.append(merged)
    return enriched, updated


def post_filter_tasks(
    tasks: list[dict[str, Any]],
    *,
    project: str | int | None = None,
    search: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    column_ids: set[str] | None = None,
) -> tuple[list[dict[str, Any]], bool]:
    """Client-side task filtering when API query params are ignored."""

    if (
        not any(value not in (None, "") for value in (project, search, date_from, date_to))
        and not column_ids
    ):
        return tasks, False

    filtered: list[dict[str, Any]] = []
    for task in tasks:
        if not isinstance(task, dict):
            continue
        if project is not None and not _task_project_match(task, project):
            continue
        if search and not _task_search_match(task, search):
            continue
        if (date_from or date_to) and not _task_end_at_in_range(task, date_from, date_to):
            continue
        if column_ids is not None:
            col_id = task.get("board_column_id")
            if col_id is None or str(col_id) not in column_ids:
                continue
        filtered.append(task)
    return filtered, True


def _column_from_task(task: dict[str, Any]) -> dict[str, Any] | None:
    for field in ("board_column", "column", "status", "statuses_options"):
        raw = task.get(field)
        if isinstance(raw, dict) and raw.get("id") is not None:
            return {
                "id": raw.get("id") or raw.get("task_column_id") or raw.get("board_column_id"),
                "slug": raw.get("slug"),
                "name": raw.get("name") or raw.get("title"),
                "position": raw.get("position") or raw.get("sort") or raw.get("order"),
            }

    column_id = task.get("board_column_id") or task.get("column_id") or task.get("status_id")
    if column_id is None:
        return None
    return {
        "id": column_id,
        "slug": None,
        "name": task.get("column_name") or task.get("status_name"),
        "position": None,
    }


def synthesize_boards_from_tasks(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build board/column metadata from task rows when boards endpoint is empty."""

    boards: dict[str, dict[str, Any]] = {}
    for task in tasks:
        if not isinstance(task, dict):
            continue

        raw_board = task.get("board")
        board_obj: dict[str, Any] = raw_board if isinstance(raw_board, dict) else {}
        board_id = task.get("board_id") or board_obj.get("id")
        if board_id is None:
            continue

        board_key = str(board_id)
        if board_key not in boards:
            boards[board_key] = {
                "id": board_id,
                "slug": board_obj.get("slug"),
                "name": board_obj.get("name") or board_obj.get("title") or f"Board {board_id}",
                "position": board_obj.get("position")
                or board_obj.get("sort")
                or board_obj.get("order"),
                "columns": {},
            }

        column = _column_from_task(task)
        if column and column.get("id") is not None:
            boards[board_key]["columns"][str(column["id"])] = column

    result: list[dict[str, Any]] = []
    for board in boards.values():
        columns = board.pop("columns", {})
        board["columns"] = list(columns.values())
        result.append(board)
    return result


def extract_boards_from_payload(payload: Any) -> list[dict[str, Any]]:
    """Extract boards from boards/summary/tasks payloads."""

    direct = unwrap_list(payload, keys=("boards", "items", "records", "data"))
    board_like = [
        item
        for item in direct
        if isinstance(item, dict)
        and (
            item.get("columns")
            or item.get("task_columns")
            or item.get("board_columns")
            or item.get("statuses")
            or (item.get("id") is not None and item.get("name") and "board_column_id" not in item)
        )
    ]
    if board_like:
        return board_like

    tasks = unwrap_list(payload, keys=("tasks", "items", "records", "data"))
    if tasks:
        synthesized = synthesize_boards_from_tasks(tasks)
        if synthesized:
            return synthesized
    return []


def extract_board_identity_from_payload(payload: Any) -> dict[str, Any] | None:
    """Extract board_id/slug from heterogeneous create/get payloads."""

    boards = extract_boards_from_payload(payload)
    if boards:
        board = boards[0]
        board_id = board.get("id") or board.get("board_id")
        board_slug = board.get("slug")
        if board_id is not None or board_slug:
            return {
                "board_id": board_id,
                "board_slug": board_slug,
                "name": board.get("name") or board.get("title"),
            }

    if not isinstance(payload, dict):
        return None

    def _from_obj(obj: dict[str, Any]) -> dict[str, Any] | None:
        raw_board = obj.get("board")
        board_obj: dict[str, Any] = raw_board if isinstance(raw_board, dict) else {}
        board_id = obj.get("board_id") or board_obj.get("id")
        board_slug = obj.get("board_slug") or board_obj.get("slug")
        if board_id is None and board_slug is None:
            return None
        return {
            "board_id": board_id,
            "board_slug": board_slug,
            "name": board_obj.get("name") or board_obj.get("title"),
        }

    # Look deeper: task_create nests board at data.data.task.{board, board_id}
    data_inner = payload.get("data")
    data2_inner = data_inner.get("data") if isinstance(data_inner, dict) else None

    for node in (
        payload,
        data_inner,
        payload.get("project"),
        payload.get("task"),
        payload.get("item"),
        payload.get("result"),
        data2_inner.get("task") if isinstance(data2_inner, dict) else None,
        data_inner.get("task") if isinstance(data_inner, dict) else None,
    ):
        if isinstance(node, dict):
            found = _from_obj(node)
            if found is not None:
                return found
    return None


def attach_create_response_meta(
    result: dict[str, Any],
    payload: Any,
    *,
    project_identity: tuple[str | None, int | str | None] | None = None,
) -> None:
    """Attach _meta.board (and optional project identity) to create envelopes."""

    meta: dict[str, Any] = {}
    board = extract_board_identity_from_payload(payload)
    if board is not None:
        meta["board"] = board
    if project_identity is not None:
        project_slug, project_id = project_identity
        if project_slug:
            meta["project_slug"] = project_slug
        if project_id is not None:
            meta["project_id"] = project_id
    if meta:
        result.setdefault("_meta", {}).update(meta)


def extract_entity_slug(payload: Any) -> str | None:
    """Extract a slug from heterogeneous create-response envelopes (#017).

    Supports nested paths commonly seen in oTask API responses:
    ``data.slug``, ``data.data.row.slug``, ``data.data.slug``.
    """
    if not isinstance(payload, dict):
        return None

    def _try_get(dct: dict[str, Any], *keys: str) -> str | None:
        node: Any = dct
        for key in keys:
            if isinstance(node, dict):
                node = node.get(key)
            else:
                return None
        if isinstance(node, str) and node.strip():
            return node.strip()
        return None

    # Top-level slug.
    slug = _try_get(payload, "slug")
    if slug:
        return slug

    # data.slug
    slug = _try_get(payload, "data", "slug")
    if slug:
        return slug

    # data.data.row.slug (payment create responses).
    slug = _try_get(payload, "data", "data", "row", "slug")
    if slug:
        return slug

    # data.data.slug
    slug = _try_get(payload, "data", "data", "slug")
    if slug:
        return slug

    return None


def extract_status_columns_from_calendar(payload: Any) -> list[dict[str, Any]]:
    """Build board columns from month-calendar ``options.statuses`` groups."""

    if not isinstance(payload, dict):
        return []

    data = payload.get("data", payload)
    if isinstance(data, dict) and isinstance(data.get("data"), dict):
        data = data["data"]

    options = data.get("options") if isinstance(data, dict) else None
    if not isinstance(options, dict):
        return []

    statuses = options.get("statuses")
    if not isinstance(statuses, list):
        return []

    columns: list[dict[str, Any]] = []
    seen: set[str] = set()
    for status in statuses:
        if not isinstance(status, dict):
            continue

        name = status.get("name")
        col_type = status.get("type")
        ids = status.get("ids")
        if isinstance(ids, list) and ids:
            id_list = ids
        elif status.get("id") is not None:
            id_list = [status["id"]]
        else:
            continue

        for col_id in id_list:
            key = str(col_id)
            if key in seen:
                continue
            seen.add(key)
            column: dict[str, Any] = {"id": col_id, "name": name}
            if col_type is not None:
                column["type"] = col_type
            columns.append(column)
    return columns


def _normalize_reminder_time(time_part: str) -> str:
    """Normalize ISO time to ``HH:MM`` for the oTask reminder API."""

    cleaned = time_part.replace("Z", "").strip()
    if not cleaned:
        return ""

    for separator in ("+", "-"):
        offset_index = cleaned.find(separator, 1)
        if offset_index > 0:
            cleaned = cleaned[:offset_index]
            break

    segments = cleaned.split(":")
    if len(segments) >= 2:
        return f"{segments[0]}:{segments[1]}"
    return cleaned


def _iso_date_to_dmy(iso_date: str) -> str:
    """Convert ``YYYY-MM-DD`` (or ``DD.MM.YYYY`` passthrough) to oTask ``d.m.Y``."""

    text = iso_date.strip()
    if not text:
        return text
    if "." in text and len(text.split(".")) == 3:
        return text
    parts = text.split("-", 2)
    if len(parts) == 3 and all(part.isdigit() for part in parts):
        year, month, day = parts
        return f"{int(day):02d}.{int(month):02d}.{year}"
    return text


def build_task_reminder_body(remind_at: str, *, date_format: str = "iso") -> dict[str, str]:
    """Map MCP ``remind_at`` to oTask reminder fields (``date``, optional ``time``).

    ``date_format``:
    - ``iso`` — ``YYYY-MM-DD`` (legacy / JSON-friendly)
    - ``dmy`` — ``DD.MM.YYYY`` (oTask ``d.m.Y`` convention used by interval APIs)
    """

    text = remind_at.strip()
    if "T" in text:
        date_part, time_part = text.split("T", 1)
        api_date = _iso_date_to_dmy(date_part) if date_format == "dmy" else date_part
        body: dict[str, str] = {"date": api_date}
        normalized_time = _normalize_reminder_time(time_part)
        if normalized_time:
            body["time"] = normalized_time
        return body

    api_date = _iso_date_to_dmy(text) if date_format == "dmy" else text
    return {"date": api_date}


def build_task_reminder_body_variants(remind_at: str) -> dict[str, dict[str, str]]:
    """Return ISO and ``d.m.Y`` reminder payloads for upstream retry strategies."""

    return {
        "iso": build_task_reminder_body(remind_at, date_format="iso"),
        "dmy": build_task_reminder_body(remind_at, date_format="dmy"),
    }


def looks_like_uuid(value: str) -> bool:
    """Return True when ``value`` looks like a UUID slug (task/project/etc.)."""

    text = value.strip()
    if len(text) != 36:
        return False
    parts = text.split("-")
    return len(parts) == 5 and all(part.isalnum() for part in parts)


def looks_like_task_uuid(value: str) -> bool:
    """Return True when ``value`` looks like a task slug UUID."""

    return looks_like_uuid(value)


def extract_project_items(payload: Any) -> list[dict[str, Any]]:
    """Extract project dicts from panel/projects list payloads."""

    if isinstance(payload, dict):
        projects_wrapper = payload.get("projects")
        if isinstance(projects_wrapper, dict):
            nested = unwrap_list(projects_wrapper, keys=("data", "projects", "items", "results"))
            if nested:
                return nested
        inner = payload.get("data")
        if isinstance(inner, dict):
            nested = extract_project_items(inner)
            if nested:
                return nested

    return unwrap_list(payload, keys=("projects", "data", "items", "results", *DEFAULT_LIST_KEYS))


def _project_list_meta(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    for candidate in (payload, payload.get("data"), payload.get("meta")):
        if isinstance(candidate, dict) and isinstance(candidate.get("meta"), dict):
            return candidate["meta"]
        if isinstance(candidate, dict) and candidate.get("last_page") is not None:
            return candidate
    return {}


async def lookup_project_id_by_slug(
    client: Any,
    ws_slug: str,
    project_ref: str,
    *,
    extract_project_items_fn: Callable[[Any], list[dict[str, Any]]] | None = None,
) -> int | None:
    """Resolve a project UUID slug (or slug string) to integer ``project_id``."""

    extract = extract_project_items_fn or extract_project_items
    target = str(project_ref).strip()
    if not target:
        return None

    endpoint = f"/api/v1/ws/{ws_slug}/panel/projects"
    last_page = 1
    for page in range(1, 6):
        try:
            data = await client.request("GET", endpoint, params={"page": page, "per_page": 100})
        except OtaskAPIError:
            return None

        for project in extract(data):
            if not isinstance(project, dict):
                continue
            slug = project.get("slug")
            pid = project.get("id")
            if slug is not None and str(slug) == target:
                if pid is not None:
                    try:
                        return int(pid)
                    except (TypeError, ValueError):
                        return None
            if pid is not None and str(pid) == target:
                try:
                    return int(pid)
                except (TypeError, ValueError):
                    return None

        meta = _project_list_meta(data)
        last_page_raw = meta.get("last_page") or meta.get("pages")
        try:
            last_page = max(int(last_page_raw or 1), 1)
        except (TypeError, ValueError):
            last_page = 1
        if page >= last_page:
            break
    return None


async def lookup_task_slug_by_id(
    client: Any,
    ws_slug: str,
    task_id: int | str,
    *,
    extract_task_items: Callable[[Any], list[dict[str, Any]]],
    extract_response_meta: Callable[[Any], dict[str, Any]],
) -> str | None:
    """Resolve a numeric task id to its UUID slug via ``GET /tasks`` pagination."""

    target = str(task_id)
    endpoint = f"/api/v1/ws/{ws_slug}/tasks"
    last_page = 1
    for page in range(1, 6):
        try:
            data = await client.request("GET", endpoint, params={"page": page, "per_page": 100})
        except OtaskAPIError:
            return None

        for task in extract_task_items(data):
            if str(task.get("id")) != target:
                continue
            slug = task.get("slug")
            if slug:
                return str(slug)

        meta = extract_response_meta(data)
        last_page_raw = meta.get("last_page") or meta.get("pages")
        try:
            last_page = max(int(last_page_raw or 1), 1)
        except (TypeError, ValueError):
            last_page = 1
        if page >= last_page:
            break
    return None


async def lookup_payment_slug_by_id(
    client: Any,
    ws_slug: str,
    payment_id: int | str,
) -> str | None:
    """Resolve a numeric payment id to its UUID slug via ``GET /payments`` pagination."""

    target = str(payment_id)
    endpoint = f"/api/v1/ws/{ws_slug}/payments"
    last_page = 1
    for page in range(1, 6):
        try:
            data = await client.request("GET", endpoint, params={"page": page, "per_page": 100})
        except OtaskAPIError:
            return None

        for payment in extract_payment_items(data):
            if not isinstance(payment, dict):
                continue
            if str(payment.get("id")) != target:
                continue
            slug = payment.get("slug")
            if slug:
                return str(slug)

        meta = extract_response_meta(data)
        last_page_raw = meta.get("last_page") or meta.get("pages")
        try:
            last_page = max(int(last_page_raw or 1), 1)
        except (TypeError, ValueError):
            last_page = 1
        if page >= last_page:
            break
    return None


def build_interval_add_body(
    *,
    start_at: str | None,
    end_at: str | None,
    comment: str | None,
    user_id: int | str | None,
    date: str | None,
    seconds: int | str | None,
    compact_params,
) -> dict[str, Any]:
    """Map MCP interval fields to oTask API ``user_id`` / ``date`` / ``seconds``."""

    resolved_date = date
    if resolved_date is None and isinstance(start_at, str) and start_at.strip():
        resolved_date = start_at.strip()[:10]

    resolved_seconds = seconds
    if resolved_seconds is None and isinstance(start_at, str) and isinstance(end_at, str):
        start = _parse_task_date(start_at)
        end = _parse_task_date(end_at)
        if start is not None and end is not None:
            resolved_seconds = max(int((end - start).total_seconds()), 0)

    return compact_params(
        {
            "user_id": user_id,
            "date": resolved_date,
            "seconds": resolved_seconds,
            "comment": comment,
        }
    )


VALID_EXPORT_FORMATS: frozenset[str] = frozenset({"csv", "xlsx"})


def extract_payment_items(payload: Any) -> list[Any]:
    return unwrap_list(payload)


def extract_payment_object(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}

    for key in ("payment", "data", "item"):
        value = payload.get(key)
        if isinstance(value, dict):
            nested = extract_payment_object(value)
            if nested:
                return nested
            if value.get("id") is not None or value.get("slug"):
                return value

    if payload.get("id") is not None or payload.get("slug"):
        return payload
    return {}


def extract_response_meta(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}

    meta: dict[str, Any] = {}
    for key in ("meta", "links", "pagination"):
        if key in data:
            meta[key] = data[key]

    nested = data.get("data")
    if isinstance(nested, dict):
        for key in ("meta", "links", "pagination"):
            if key in nested and key not in meta:
                meta[key] = nested[key]
    return meta


def resolve_type_id(raw: str | int | None) -> int | str | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw

    text_value = str(raw).strip()
    if not text_value:
        return None

    alias = _PAYMENT_TYPE_ALIASES.get(text_value.lower())
    if alias is not None:
        return alias
    if text_value.isdigit():
        return int(text_value)
    return text_value


def flatten_category_tree(
    categories: list[Any],
    *,
    result: dict[Any, dict[str, Any]] | None = None,
) -> dict[Any, dict[str, Any]]:
    if result is None:
        result = {}

    for cat in categories:
        if not isinstance(cat, dict):
            continue
        cid = cat.get("id")
        if cid is not None:
            result[cid] = {
                "name": cat.get("name", ""),
                "type": cat.get("type"),
                "type_id": cat.get("type_id"),
            }

        for child_key in ("children", "child", "categories", "items"):
            children = cat.get(child_key)
            if isinstance(children, list):
                flatten_category_tree(children, result=result)

    return result


def extract_category_list(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("categories", "data", "items", "results"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    return []


def category_name_for_payment(
    payment: dict[str, Any],
    category_map: dict[Any, dict[str, Any]],
) -> str:
    embedded = payment.get("category")
    if isinstance(embedded, dict):
        name = embedded.get("name")
        if name:
            return str(name)

    cid = payment.get("category_id")
    if cid is not None:
        info = category_map.get(cid, {})
        name = info.get("name")
        if name:
            return str(name)
    return ""


def build_payment_create_body(
    *,
    name: str | None,
    amount: float | int | str | None,
    type: str | int | None,
    date: str | None,
    project_id: int | str | None,
    member_id: int | str | None,
    category_id: int | str | None,
    description: str | None,
    compact_params,
) -> dict[str, Any]:
    resolved_description = description if description not in (None, "") else name
    return compact_params(
        {
            "amount": amount,
            "type_id": resolve_type_id(type),
            "payment_date": date,
            "project_id": project_id,
            "member_id": member_id,
            "category_id": category_id,
            "description": resolved_description,
        }
    )


def build_category_create_body(
    *,
    name: str | None,
    type: str | int | None,
    compact_params,
) -> dict[str, Any]:
    return compact_params({"name": name, "type_id": resolve_type_id(type)})


def merge_payment_update_body(
    current: dict[str, Any],
    overrides: dict[str, Any],
) -> dict[str, Any]:
    current_date = current.get("payment_date") or current.get("date")
    current_amount = current.get("amount")
    current_description = current.get("description") or current.get("name") or current.get("title")
    current_type = payment_type_id(current)

    merged: dict[str, Any] = {
        "payment_date": overrides.get("payment_date", current_date),
        "type_id": overrides.get("type_id", current_type),
        "amount": overrides.get("amount", current_amount),
        "description": overrides.get("description", current_description),
    }

    if overrides.get("name") is not None:
        if overrides.get("description") is not None:
            merged["description"] = overrides["description"]
        else:
            merged["description"] = overrides["name"]

    return {key: value for key, value in merged.items() if value is not None}


def build_payments_query_params(
    *,
    project_id: int | str | None = None,
    member_id: int | str | None = None,
    category_id: int | str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    page: int | None = None,
    per_page: int | None = None,
    compact_params,
) -> dict[str, Any]:
    return compact_params(
        {
            "project_id": project_id,
            "user_id": member_id,
            "member_id": member_id,
            "category_id": category_id,
            "date_from": date_from,
            "date_to": date_to,
            "page": page,
            "per_page": per_page,
        }
    )


def filter_payments_by_member(
    payments: list[Any],
    member_id: int | str | None,
) -> list[Any]:
    if member_id is None:
        return payments

    target = str(member_id)
    filtered: list[Any] = []
    for payment in payments:
        if not isinstance(payment, dict):
            continue
        raw_member = payment.get("member_id")
        if raw_member is None:
            raw_member = payment.get("user_id")
        if raw_member is not None and str(raw_member) == target:
            filtered.append(payment)
    return filtered


def normalize_export_format(format: str | None) -> tuple[str | None, str | None]:
    if format is None:
        return None, None
    normalized = str(format).strip().lower()
    if normalized not in VALID_EXPORT_FORMATS:
        supported = ", ".join(sorted(VALID_EXPORT_FORMATS))
        return None, f"Invalid export format {format!r}; supported: {supported}"
    return normalized, None


async def _fetch_payment_object(
    client: Any,
    config: Any,
    *,
    resolved_ws: str,
    payment_slug: str,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Load current payment state for merge-before-update flows."""

    get_endpoint = f"/api/v1/ws/{resolved_ws}/payments/{payment_slug}"
    payment_obj: dict[str, Any] | None = None
    try:
        current_data = await client.request("GET", get_endpoint)
        payment_obj = extract_payment_object(current_data)
    except OtaskAPIError as exc:
        # Only fall through to list-scan for 404 (payment not found).
        # Propagate auth (401/403), server errors (5xx), and connection/timeout
        # errors (status_code=None) so they are surfaced immediately.
        if exc.status_code is not None and exc.status_code != 404:
            raise
        payment_obj = None
    if payment_obj:
        return payment_obj, None

    list_endpoint = f"/api/v1/ws/{resolved_ws}/payments"
    list_data, list_err = await _do_request(
        client,
        config,
        "GET",
        list_endpoint,
        params={"per_page": 100, "page": 1},
        ws_slug=resolved_ws,
    )
    if list_err is not None:
        return {}, list_err

    for payment in extract_payment_items(list_data):
        if not isinstance(payment, dict):
            continue
        if str(payment.get("slug")) == str(payment_slug):
            return payment, None
        if str(payment.get("id")) == str(payment_slug):
            return payment, None
    return {}, _validation_error(
        method="GET",
        endpoint=get_endpoint,
        error=f"Payment not found for slug: {payment_slug}",
    )
