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
    current_description = (
        current.get("description") or current.get("name") or current.get("title")
    )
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
