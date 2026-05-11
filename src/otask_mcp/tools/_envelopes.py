"""Shared helpers for oTask API response envelopes and merge bodies."""

from __future__ import annotations

from typing import Any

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
        nested = raw.get("id")
        if nested is not None:
            return payment_type_id(nested)
        nested = raw.get("type_id")
        if nested is not None:
            return payment_type_id(nested)
        return None

    if isinstance(raw, bool):
        return None

    if isinstance(raw, int):
        return raw if raw in (100, 200) else None

    if isinstance(raw, str):
        stripped = raw.strip().lower()
        if stripped.isdigit():
            value = int(stripped)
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

    return (
        task_obj.get("board_column_id")
        or task_obj.get("column_id")
        or task_obj.get("status_id")
    )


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
        "name": overrides.get("name", task_obj.get("name")),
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

    if task_obj.get("project_id") is not None:
        body["project_id"] = task_obj["project_id"]
    elif isinstance(task_obj.get("project"), dict) and task_obj["project"].get("id") is not None:
        body["project_id"] = task_obj["project"]["id"]

    if task_obj.get("board_id") is not None:
        body["board_id"] = task_obj["board_id"]

    return {key: value for key, value in body.items() if value is not None}
