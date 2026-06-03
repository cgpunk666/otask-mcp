"""Shared helpers for task-domain MCP tool modules."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from mcp.types import ToolAnnotations as _TA

from ..client import OtaskAPIError
from ..config import OtaskConfig
from ..context import ToolContext
from ..server_core import (
    _compact_task,
    _do_request,
    _extract_items,
    _extract_response_meta,
    _extract_task_items,
    _is_missing,
    _normalize_error,
    _normalize_success,
    _validation_error,
)
from ._envelopes import (
    build_task_tags_update_body,
    extract_boards_from_payload,
    extract_status_columns_from_calendar,
    extract_subtasks_from_task,
    extract_tag_ids_from_task,
    extract_tags_from_list_payload,
    looks_like_task_uuid,
    looks_like_uuid,
    lookup_project_id_by_slug,
    lookup_task_slug_by_id,
    post_filter_tasks,
    resolve_tag_ids_by_name,
    strip_task_search_params,
)

logger = logging.getLogger("otask_mcp")


@dataclass
class TaskToolsShared:
    """Mutable registration-time state shared across task tool submodules."""

    ctx: ToolContext
    board_column_cache: dict[tuple[str, str], int | str] = field(default_factory=dict)


def ann(*, ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
    return _TA(readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow)


def collect_task_tool_exports(local_scope: dict[str, Any]) -> dict[str, Any]:
    return {
        name: obj
        for name, obj in local_scope.items()
        if callable(obj)
        and (
            name.startswith("otask_task_")
            or name.startswith("otask_tasks_")
            or name.startswith("otask_kanban_")
            or name.startswith("otask_comment_")
            or name.startswith("otask_comments_")
            or name.startswith("otask_custom_field_")
            or name.startswith("otask_custom_fields_")
            or name.startswith("otask_tag_")
            or name.startswith("otask_tags_")
            or name.startswith("otask_task_column_")
            or name.startswith("otask_task_columns")
            or name.startswith("otask_workspace_")
        )
    }




def extract_task_object(payload: Any) -> dict[str, Any]:
    """Best-effort extraction of a task-like object from nested API payloads."""

    if not isinstance(payload, dict):
        return {}

    current: Any = payload
    for _ in range(4):
        if not isinstance(current, dict):
            break
        inner = current.get("data")
        if isinstance(inner, dict):
            current = inner
            continue
        break

    if isinstance(current, dict):
        nested_task = current.get("task")
        if isinstance(nested_task, dict):
            # Subtask GET responses nest the *parent* under ``task``; prefer the child row.
            current_id = current.get("id")
            nested_id = nested_task.get("id")
            if current_id is not None and nested_id is not None and current_id != nested_id:
                return current
            current_slug = current.get("slug")
            nested_slug = nested_task.get("slug")
            if current_slug and nested_slug and current_slug != nested_slug:
                return current
            return nested_task
        nested_item = current.get("item")
        if isinstance(nested_item, dict) and nested_item.get("id") is not None:
            return nested_item
        return current
    return {}

async def fetch_task_subtasks(
    client: Any,
    ws_slug: str,
    task_slug: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load subtasks from ``GET /tasks/{slug}`` instead of the broken list route."""

    get_endpoint = f"/api/v1/ws/{ws_slug}/tasks/{task_slug}"
    current_data = await client.request("GET", get_endpoint)
    task_obj = extract_task_object(current_data)
    parent_id = task_obj.get("id")
    subtasks = extract_subtasks_from_task(task_obj)
    if parent_id is not None:
        subtasks = [
            item
            for item in subtasks
            if item.get("parent_id") == parent_id or str(item.get("parent_id")) == str(parent_id)
        ]
    return subtasks, task_obj

_STATUS_COLUMN_PATTERNS: dict[str, tuple[str, ...]] = {
    "done": (
        "done",
        "complete",
        "completed",
        "closed",
        "finished",
        "resolved",
        "готово",
        "заверш",
        "закрыт",
        "выполн",
        "сделано",
    ),
    "in_progress": (
        "in progress",
        "in_progress",
        "inprogress",
        "progress",
        "doing",
        "work",
        "working",
        "active",
        "в работе",
        "в процессе",
        "работ",
        "исполн",
    ),
    "review": (
        "review",
        "code review",
        "ревью",
        "проверк",
        "на проверке",
        "reviewing",
    ),
    "todo": (
        "todo",
        "to do",
        "to-do",
        "backlog",
        "new",
        "open",
        "нов",
        "новые",
        "открыт",
        "ожид",
        "к выполнению",
        "заплан",
    ),
}

async def resolve_task_identifier(
    task_slug: str | int | None,
    task_id: int | str | None,
    *,
    method: str,
    endpoint: str,
    client: Any | None = None,
    ws_slug: str | None = None,
) -> tuple[str | None, dict[str, Any] | None]:
    """Accept ``task_slug`` or ``task_id`` and return a URL path segment."""

    if not _is_missing(task_slug):
        return str(task_slug), None
    if task_id is not None and not _is_missing(task_id):
        task_id_text = str(task_id)
        if looks_like_task_uuid(task_id_text):
            return task_id_text, None
        if client is not None and ws_slug:
            resolved_slug = await lookup_task_slug_by_id(
                client,
                ws_slug,
                task_id,
                extract_task_items=_extract_task_items,
                extract_response_meta=_extract_response_meta,
            )
            if resolved_slug:
                return resolved_slug, None
        return task_id_text, None
    return None, _validation_error(
        method=method,
        endpoint=endpoint,
        error="task_slug or task_id must be provided",
        field="task_slug",
    )

def replace_task_items_in_payload(payload: Any, tasks: list[dict[str, Any]]) -> Any:
    """Write filtered task rows back into the upstream list envelope."""

    if isinstance(payload, list):
        return tasks
    if isinstance(payload, dict):
        updated = dict(payload)
        for key in ("data", "tasks", "items", "results"):
            if isinstance(updated.get(key), list):
                updated[key] = tasks
                return updated
        updated["data"] = tasks
        return updated
    return tasks

async def list_tasks_with_search_fallback(
    client: Any,
    config: Any,
    *,
    method: str,
    endpoint: str,
    params: dict[str, Any],
    project: str | int | None,
    search: str | None,
    date_from: str | None,
    date_to: str | None,
    ws_slug: str | None,
) -> tuple[Any, dict[str, Any] | None, dict[str, Any]]:
    """Fetch tasks, applying client-side search when upstream filters fail."""

    meta: dict[str, Any] = {}
    data, err = await _do_request(
        client,
        config,
        method,
        endpoint,
        params=params,
        ws_slug=ws_slug,
    )
    if err is not None:
        return None, err, meta

    tasks = _extract_task_items(data)
    filtered_tasks, client_filtered = post_filter_tasks(
        tasks,
        project=project,
        search=search,
        date_from=date_from,
        date_to=date_to,
    )
    if search and not filtered_tasks:
        fallback_params = strip_task_search_params(params)
        fallback_data, fallback_err = await _do_request(
            client,
            config,
            method,
            endpoint,
            params=fallback_params,
            ws_slug=ws_slug,
        )
        if fallback_err is None:
            fallback_tasks = _extract_task_items(fallback_data)
            refiltered, client_filtered = post_filter_tasks(
                fallback_tasks,
                project=project,
                search=search,
                date_from=date_from,
                date_to=date_to,
            )
            if refiltered:
                data = replace_task_items_in_payload(fallback_data, refiltered)
                meta["search_refetched"] = True
                meta["filtered_client_side"] = True
                return data, None, meta

    if client_filtered:
        data = replace_task_items_in_payload(data, filtered_tasks)
        meta["filtered_client_side"] = True
    return data, None, meta

async def resolve_project_id(
    project_id: int | str | None,
    project_slug: str | None,
    *,
    client: Any,
    ws_slug: str,
    method: str,
    endpoint: str,
) -> tuple[int | None, dict[str, Any] | None]:
    """Accept integer id, numeric string, UUID slug, or ``project_slug`` alias."""

    ref = project_id if project_id is not None else project_slug
    if ref is None or _is_missing(ref):
        return None, None

    if isinstance(ref, int):
        return ref, None

    text = str(ref).strip()
    if text.isdigit():
        return int(text), None

    if looks_like_uuid(text) or project_slug is not None:
        resolved = await lookup_project_id_by_slug(client, ws_slug, text)
        if resolved is not None:
            return resolved, None
        return None, _validation_error(
            method=method,
            endpoint=endpoint,
            error=f"Project not found for slug: {text}",
            field="project_id" if project_id is not None else "project_slug",
        )

    resolved = await lookup_project_id_by_slug(client, ws_slug, text)
    if resolved is not None:
        return resolved, None
    return None, _validation_error(
        method=method,
        endpoint=endpoint,
        error=f"Project not found: {text}",
        field="project_id" if project_id is not None else "project_slug",
    )

def column_display_name(column: dict[str, Any]) -> str:
    return str(column.get("name") or column.get("title") or "").strip().casefold()

def column_identifier(column: dict[str, Any]) -> int | str | None:
    return column.get("id") or column.get("task_column_id")

def column_matches_patterns(column: dict[str, Any], patterns: tuple[str, ...]) -> bool:
    name = column_display_name(column)
    normalized_name = name.replace("_", " ").replace("-", " ")
    return any(
        pattern in name or pattern in normalized_name
        for pattern in patterns
    )

def column_type(column: dict[str, Any]) -> str:
    return str(column.get("type") or "").strip().casefold()

_STATUS_TO_COLUMN_TYPES: dict[str, tuple[str, ...]] = {
    "done": ("completed",),
    "complete": ("completed",),
    "completed": ("completed",),
    "finish": ("completed",),
    "finished": ("completed",),
    "closed": ("completed",),
    "завершено": ("completed",),
    "закрыто": ("completed",),
    "in_progress": ("in_progress",),
    "inprogress": ("in_progress",),
    "active": ("in_progress",),
    "в_работе": ("in_progress",),
    "todo": ("new",),
    "new": ("new",),
    "open": ("new",),
    "новые": ("new",),
    "review": ("review",),
}

def find_board_column_by_type(
    columns: list[dict[str, Any]],
    column_types: tuple[str, ...],
) -> int | str | None:
    normalized_types = {column_type.casefold() for column_type in column_types}
    for column in columns:
        if column_type(column) in normalized_types:
            col_id = column_identifier(column)
            if col_id is not None:
                return col_id
    return None

def find_final_board_column(columns: list[dict[str, Any]]) -> int | str | None:
    by_type = find_board_column_by_type(columns, ("completed",))
    if by_type is not None:
        return by_type
    for column in columns:
        if column.get("is_final") or column.get("final") or column.get("is_done"):
            col_id = column_identifier(column)
            if col_id is not None:
                return col_id
    for column in reversed(columns):
        if column_matches_patterns(column, _STATUS_COLUMN_PATTERNS["done"]):
            col_id = column_identifier(column)
            if col_id is not None:
                return col_id
    if columns:
        return column_identifier(columns[-1])
    return None

def find_board_column_for_status(
    columns: list[dict[str, Any]],
    status: str,
) -> int | str | None:
    normalized = status.strip().casefold().replace("-", "_").replace(" ", "_")
    column_types = _STATUS_TO_COLUMN_TYPES.get(normalized)
    if column_types is not None:
        by_type = find_board_column_by_type(columns, column_types)
        if by_type is not None:
            return by_type
    if normalized == "done":
        return find_final_board_column(columns)
    patterns = _STATUS_COLUMN_PATTERNS.get(
        normalized,
        (normalized.replace("_", " "),),
    )
    for column in columns:
        if column_matches_patterns(column, patterns):
            col_id = column_identifier(column)
            if col_id is not None:
                return col_id
    return None

def reminder_date_validation_error(exc):
    """Return True if exc is a 422 with 'date' validation failure."""
    if exc.status_code != 422:
        return False
    body = exc.body if isinstance(exc.body, dict) else {}
    errors = body.get("errors")
    if isinstance(errors, dict) and "date" in errors:
        return True
    message = str(body.get("message") or exc.message or "").casefold()
    return "date" in message or "дата" in message


def normalize_reminder_set_error(
    exc: Any,
    *,
    method: str,
    endpoint: str,
    remind_at: str,
    body_variants: dict[str, dict[str, str]],
    attempts: list[dict[str, Any]],
    normalize_error,
) -> dict[str, Any]:
    """Enrich reminder 422 errors with MCP mapping evidence for upstream triage."""

    err = normalize_error(exc, method=method, endpoint=endpoint)
    err["_meta"] = {
        "remind_at": remind_at,
        "mapped_bodies": body_variants,
        "attempts": attempts,
        "upstream_bug": True,
        "note": (
            "MCP mapped remind_at to API field date (and time when provided) and retried "
            "form-urlencoded and JSON with ISO and d.m.Y date formats. The oTask API still "
            "returns 422 «Дата обязательна» — the reminder route appears not to read POST bodies."
        ),
    }
    err["hint"] = (
        "Known upstream oTask API issue (POST /tasks/{slug}/reminder ignores request body). "
        "MCP-side remind_at→date mapping is correct; set reminders in the oTask UI until backend fix. "
        "Use otask_task_remove_reminder (DELETE) to clear an existing reminder."
    )
    err.pop("alternative_tool", None)
    return err

def extract_columns_from_boards(
    boards: list[dict[str, Any]],
    board_id: int | str | None,
) -> list[dict[str, Any]]:
    target_board_id = str(board_id) if board_id is not None else None
    for board in boards:
        if target_board_id is not None and str(board.get("id") or board.get("slug")) != target_board_id:
            continue
        columns = (
            board.get("columns")
            or board.get("statuses")
            or board.get("task_columns")
            or board.get("board_columns")
            or []
        )
        if isinstance(columns, dict):
            columns = list(columns.values())
        if isinstance(columns, list) and columns:
            return [column for column in columns if isinstance(column, dict)]
    return []

def columns_have_type(columns: list[dict[str, Any]]) -> bool:
    return any(column_type(column) for column in columns)

async def fetch_calendar_status_columns(
    client: Any,
    config: OtaskConfig,
    ws_slug: str,
) -> list[dict[str, Any]]:
    month = datetime.now(UTC).strftime("%Y-%m")
    calendar_endpoint = f"/api/v1/ws/{ws_slug}/tasks/month-calendar"
    calendar_data, calendar_err = await _do_request(
        client,
        config,
        "GET",
        calendar_endpoint,
        params={"month": month},
    )
    if calendar_err is None and calendar_data is not None:
        return extract_status_columns_from_calendar(calendar_data)
    return []

async def fetch_board_columns_for_task(
    client: Any,
    config: OtaskConfig,
    ws_slug: str,
    task_obj: dict[str, Any],
) -> list[dict[str, Any]]:
    board_id = task_obj.get("board_id")
    if board_id is None:
        board_obj = task_obj.get("board")
        if isinstance(board_obj, dict):
            board_id = board_obj.get("id")

    if board_id is not None:
        try:
            data = await client.request("GET", f"/api/v1/ws/{ws_slug}/boards")
            boards = _extract_items(
                data,
                candidate_keys=("boards", "items", "records", "data"),
            )
            columns = extract_columns_from_boards(boards, board_id)
        except OtaskAPIError:
            columns = []
        if columns:
            return columns

    project_ref = task_obj.get("project")
    project_slug: str | int | None = None
    if isinstance(project_ref, dict):
        project_slug = project_ref.get("slug") or project_ref.get("id")
    elif project_ref is not None:
        project_slug = project_ref

    synthesized_columns: list[dict[str, Any]] = []
    if project_slug is not None:
        boards_endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"
        boards_data, boards_err = await _do_request(client, config, "GET", boards_endpoint)
        primary_data = None if boards_err is not None else boards_data
        boards = extract_boards_from_payload(primary_data) if primary_data is not None else []
        if boards:
            endpoint_columns = extract_columns_from_boards(boards, board_id)
            if endpoint_columns:
                return endpoint_columns
        if not boards:
            summary_endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}/summary"
            summary_data, summary_err = await _do_request(client, config, "GET", summary_endpoint)
            if summary_err is None:
                boards = extract_boards_from_payload(summary_data)
        if not boards:
            tasks_endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}/tasks"
            tasks_data, tasks_err = await _do_request(client, config, "GET", tasks_endpoint)
            if tasks_err is None:
                boards = extract_boards_from_payload(tasks_data)
        if boards:
            synthesized_columns = extract_columns_from_boards(boards, board_id)

    calendar_columns = await fetch_calendar_status_columns(client, config, ws_slug)
    if calendar_columns and (
        not synthesized_columns or not columns_have_type(synthesized_columns)
    ):
        return calendar_columns
    return synthesized_columns

async def auto_discover_board_column_id(
    shared: TaskToolsShared,
    config: OtaskConfig,
    ws_slug: str,
    board_id: int | str,
) -> int | str | None:
    """Try to fetch the first board column from the project boards endpoint.

    Returns the column id (``id`` field) of the first column found, or ``None``
    if discovery fails (non-critical — the API may still accept the task).
    """
    import logging

    logger = logging.getLogger("otask_mcp")
    cache_key = (ws_slug, str(board_id))
    if cache_key in shared.board_column_cache:
        return shared.board_column_cache[cache_key]

    try:
        client = shared.ctx.get_client(config)
        # Fetch all boards for the workspace; find the one matching board_id
        data = await client.request("GET", f"/api/v1/ws/{ws_slug}/boards")
        boards = _extract_items(data, candidate_keys=("boards", "items", "records", "data"))
        for board in boards:
            board_id_val = board.get("id") or board.get("slug")
            if str(board_id_val) == str(board_id):
                columns = board.get("columns") or board.get("statuses") or []
                if columns and isinstance(columns, list):
                    first_col = columns[0]
                    col_id = first_col.get("id")
                    if col_id is not None:
                        shared.board_column_cache[cache_key] = col_id
                        logger.debug("Auto-discovered board_column_id=%s for board_id=%s", col_id, board_id)
                        return col_id
                break
    except Exception:
        logger.debug("Could not auto-discover board_column_id for board_id=%s", board_id, exc_info=True)
    return None

def task_done_flag(task: dict[str, Any]) -> bool:
    """Best-effort done/completed detector across common oTask payload shapes."""

    for key in ("is_done", "done", "completed", "is_completed", "closed"):
        value = task.get(key)
        if isinstance(value, bool):
            return value

    status_value = (
        task.get("status")
        or task.get("task_status")
        or task.get("board_status")
        or task.get("stage")
        or task.get("state")
    )
    if isinstance(status_value, dict):
        status_text = str(
            status_value.get("name")
            or status_value.get("title")
            or status_value.get("slug")
            or ""
        ).strip().casefold()
        if status_text:
            done_tokens = (
                "done",
                "completed",
                "complete",
                "closed",
                "finish",
                "finished",
                "готово",
                "заверш",
                "закры",
                "сделано",
                "выполн",
            )
            return any(token in status_text for token in done_tokens)
    return False

def compact_tree_node(task: dict[str, Any], *, include_raw: bool) -> dict[str, Any]:
    """Build deterministic tree-node payload for task hierarchy scenarios."""

    compact_task = _compact_task(task)
    node: dict[str, Any] = {
        "id": compact_task.get("id"),
        "slug": compact_task.get("slug"),
        "title": compact_task.get("title"),
        "status_name": compact_task.get("status_name"),
        "column_name": compact_task.get("column_name"),
        "done": task_done_flag(task),
        "children": [],
    }
    if include_raw:
        node["task"] = task
    return node

def summarize_tree_counts(node: dict[str, Any]) -> dict[str, int]:
    """Return total/open/done counters for the already-built tree."""

    total = 1
    done = 1 if bool(node.get("done")) else 0
    children = node.get("children")
    if isinstance(children, list):
        for child in children:
            if not isinstance(child, dict):
                continue
            child_counts = summarize_tree_counts(child)
            total += child_counts["total"]
            done += child_counts["done"]
    return {"total": total, "done": done, "open": max(total - done, 0)}

def sort_compact_tasks(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        items,
        key=lambda item: (
            str(item.get("end_at") or ""),
            str(item.get("status_name") or ""),
            str(item.get("column_name") or ""),
            str(item.get("title") or ""),
            str(item.get("slug") or ""),
            str(item.get("id") or ""),
        ),
    )

def parse_dt(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)

def task_has_performer(task: dict[str, Any]) -> bool:
    compact = _compact_task(task)
    performers = compact.get("performers")
    return isinstance(performers, list) and len(performers) > 0

def task_in_review(task: dict[str, Any]) -> bool:
    compact = _compact_task(task)
    haystack = f"{compact.get('status_name') or ''} {compact.get('column_name') or ''}".casefold()
    return any(token in haystack for token in ("review", "qa", "verify", "verification", "провер", "ревью", "тест"))

def task_is_stale(task: dict[str, Any], *, now_utc: datetime) -> bool:
    stale_before = now_utc - timedelta(days=14)
    for key in ("updated_at", "localtz_updated_at", "created_at", "localtz_created_at"):
        dt = parse_dt(task.get(key))
        if dt is not None:
            return dt <= stale_before
    return False

def build_digest_section(tasks: list[dict[str, Any]], *, limit: int, include_raw: bool) -> dict[str, Any]:
    compact_items = sort_compact_tasks([_compact_task(task) for task in tasks])
    limited = compact_items[:limit]
    section: dict[str, Any] = {"count": len(compact_items), "items": limited, "truncated": len(compact_items) > limit}
    if include_raw:
        section["raw"] = tasks[:limit]
    return section

async def load_workspace_tags(client: Any, ws_slug: str) -> list[dict[str, Any]]:
    endpoint = f"/api/v1/ws/{ws_slug}/kanbans/tags"
    data = await client.request("GET", endpoint)
    return extract_tags_from_list_payload(data)

async def load_task_for_tags(
    client: Any,
    ws_slug: str,
    task_slug: str,
) -> tuple[dict[str, Any], str, dict[str, Any] | None]:
    get_endpoint = f"/api/v1/ws/{ws_slug}/tasks/{task_slug}"
    try:
        current_data = await client.request("GET", get_endpoint)
    except OtaskAPIError as exc:
        return {}, get_endpoint, _normalize_error(exc, method="GET", endpoint=get_endpoint)
    task_obj = extract_task_object(current_data)
    if not task_obj:
        return {}, get_endpoint, _validation_error(
            method="GET",
            endpoint=get_endpoint,
            error="Task payload did not contain a task object",
        )
    return task_obj, get_endpoint, None

def normalize_tag_id_list(tag_ids: list[int] | list[str] | None) -> list[int]:
    if not tag_ids:
        return []
    normalized: list[int] = []
    for raw in tag_ids:
        if raw is None:
            continue
        try:
            normalized.append(int(raw))
        except (TypeError, ValueError):
            continue
    return normalized

async def resolve_requested_tag_ids(
    client: Any,
    ws_slug: str,
    *,
    tag_ids: list[int] | list[str] | None = None,
    tag_names: list[str] | None = None,
    method: str,
    endpoint: str,
) -> tuple[list[int], dict[str, Any] | None]:
    resolved_ids = normalize_tag_id_list(tag_ids)
    if tag_names:
        available_tags = await load_workspace_tags(client, ws_slug)
        matched_ids, missing_names = resolve_tag_ids_by_name(available_tags, tag_names)
        if missing_names:
            return [], _validation_error(
                method=method,
                endpoint=endpoint,
                error=f"Unknown tag name(s): {', '.join(missing_names)}",
                missing_fields=["tag_names"],
                data={"unknown_tag_names": missing_names},
            )
        for tag_id in matched_ids:
            if tag_id not in resolved_ids:
                resolved_ids.append(tag_id)
    if not resolved_ids:
        return [], _validation_error(
            method=method,
            endpoint=endpoint,
            error="Provide at least one tag via tag_ids and/or tag_names",
            missing_fields=["tag_ids", "tag_names"],
        )
    return resolved_ids, None

async def update_task_tags(
    ctx: ToolContext,
    client: Any,
    ws_slug: str,
    task_slug: str,
    tag_ids: list[int],
) -> dict[str, Any]:
    method = "POST"
    update_endpoint = f"/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
    task_obj, get_endpoint, task_err = await load_task_for_tags(client, ws_slug, task_slug)
    if task_err is not None:
        return task_err

    body = build_task_tags_update_body(task_obj, tag_ids)
    try:
        data = await client.request(method, update_endpoint, json=body)
    except OtaskAPIError as exc:
        return _normalize_error(exc, method=method, endpoint=update_endpoint)

    result = _normalize_success(method=method, endpoint=update_endpoint, data=data)
    updated_task = extract_task_object(data)
    if updated_task:
        result["tags"] = updated_task.get("tags", [])
        result["tag_ids"] = extract_tag_ids_from_task(updated_task)
    result["_meta"] = {
        "operation": "replace_tags",
        "requested_tag_ids": tag_ids,
        "source_get_endpoint": get_endpoint,
    }
    return result
