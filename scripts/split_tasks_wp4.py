"""One-shot mechanical split of tools/tasks.py for WP4 (run once, then delete)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "src" / "otask_mcp" / "tools" / "tasks.py"
OUT = ROOT / "src" / "otask_mcp" / "tools"

HEADER_IMPORTS = '''"""{doc}"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA

from ..client import OtaskAPIError
from ..config import OtaskConfig
from ..context import ToolContext
from ..server_core import (
    _compact_params,
    _compact_task,
    _do_request,
    _extract_compact_pagination,
    _extract_items,
    _extract_response_meta,
    _extract_task_items,
    _extract_ws_slug_from_endpoint,
    _is_missing,
    _missing_ws_error,
    _normalize_error,
    _normalize_success,
    _resolve_ws_slug,
    _validation_error,
)
from ._envelopes import (
    DEFAULT_TAG_COLOR,
    build_interval_add_body,
    build_task_reminder_body,
    build_task_tags_update_body,
    build_tasks_list_params,
    clamp_tasks_list_payload,
    extract_boards_from_payload,
    extract_created_task_identity,
    extract_status_columns_from_calendar,
    extract_subtasks_from_task,
    extract_tag_ids_from_task,
    extract_tags_from_list_payload,
    looks_like_task_uuid,
    looks_like_uuid,
    lookup_project_id_by_slug,
    lookup_task_slug_by_id,
    merge_task_patch_body,
    merge_task_update_body,
    post_filter_tasks,
    resolve_priority_id,
    resolve_tag_ids_by_name,
    strip_task_search_params,
)
from ._pagination import LIST_PAGINATION_DOC, resolve_page_and_limit
from ._pagination import paginate_all as _paginate_all
from ._tasks_helpers import (
    TaskToolsShared,
    ann as _ann,
    auto_discover_board_column_id,
    build_digest_section,
    collect_task_tool_exports,
    extract_task_object,
    fetch_board_columns_for_task,
    fetch_task_subtasks,
    find_board_column_for_status,
    list_tasks_with_search_fallback,
    load_task_for_tags,
    load_workspace_tags,
    normalize_tag_id_list,
    parse_dt,
    reminder_date_validation_error,
    resolve_project_id,
    resolve_requested_tag_ids,
    resolve_task_identifier,
    sort_compact_tasks,
    summarize_tree_counts,
    task_done_flag,
    task_has_performer,
    task_in_review,
    task_is_stale,
    update_task_tags,
)
from .compact_output import apply_compact_output as _apply_compact_output
'''

HELPERS_HEADER = '''"""Shared helpers for task-domain MCP tool modules."""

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
    extract_created_task_identity,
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


'''

ORCHESTRATOR = '''"""Task-domain MCP tools registration for oTask."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from ..context import ToolContext
from ._tasks_helpers import TaskToolsShared
from .tasks_columns import register_tasks_columns_tools
from .tasks_kanban import register_tasks_kanban_tools
from .tasks_list import register_tasks_list_tools
from .tasks_mutations import register_tasks_mutations_tools
from .tasks_workspace import register_tasks_workspace_tools
from .tasks_timers_files import register_tasks_timers_files_tools


def register_task_tools(mcp_server: FastMCP, *, ctx: ToolContext) -> dict[str, Any]:
    """Register task-domain tools on the provided FastMCP instance."""

    shared = TaskToolsShared(ctx=ctx)
    exported: dict[str, Any] = {}
    for register in (
        register_tasks_list_tools,
        register_tasks_workspace_tools,
        register_tasks_mutations_tools,
        register_tasks_timers_files_tools,
        register_tasks_columns_tools,
        register_tasks_kanban_tools,
    ):
        exported.update(register(mcp_server, shared=shared))
    return exported
'''

MODULE_FOOTER = '''
    return collect_task_tool_exports(locals())
'''

# Tool names grouped by target module (order preserved within module)
LIST_TOOLS = [
    "otask_tasks_list",
    "otask_tasks_compact_list",
    "otask_tasks_for_member",
    "otask_task_get",
    "otask_tasks_digest",
    "otask_task_tree",
]

WORKSPACE_TOOLS = [
    "otask_workspace_overview",
]

MUTATION_TOOLS = [
    "otask_task_create",
    "otask_task_create_subtask",
    "otask_task_patch",
    "otask_task_update",
    "otask_comments_list",
    "otask_comment_add",
    "otask_task_delete",
    "otask_task_duplicate",
    "otask_task_move",
    "otask_task_archive",
    "otask_task_set_parent",
    "otask_task_list_get",
    "otask_task_list_get_more",
    "otask_task_list_get_children",
]

TIMERS_FILES_TOOLS = [
    "otask_task_timer_start",
    "otask_task_timer_stop",
    "otask_task_intervals",
    "otask_task_interval_add",
    "otask_task_files_list",
    "otask_task_file_upload",
    "otask_task_calendar",
    "otask_task_set_reminder",
    "otask_task_remove_reminder",
    "otask_task_month_calendar",
    "otask_task_search_within",
    "otask_task_media_download",
    "otask_task_update_picture",
    "otask_task_move_calendar",
]

COLUMNS_TOOLS = [
    "otask_custom_fields_create",
    "otask_custom_field_update",
    "otask_custom_field_delete",
    "otask_custom_field_option_create",
    "otask_custom_field_option_delete",
    "otask_task_columns",
    "otask_task_column_create",
    "otask_task_column_update",
    "otask_task_column_delete",
    "otask_task_checklist_change_status",
    "otask_task_update_recurring",
    "otask_task_disable_recurring",
]

KANBAN_TOOLS = [
    "otask_tags_list",
    "otask_task_tags_list",
    "otask_task_tag_add",
    "otask_task_tag_remove",
    "otask_tag_create",
    "otask_tag_update",
    "otask_tag_delete",
    "otask_task_duplicate",  # placeholder removed below
    "otask_kanban_list",
    "otask_kanban_tags",
    "otask_kanban_tasks",
    "otask_tag_change_position",
    "otask_tasks_export",
    "otask_tasks_import_example",
]

# fix duplicate entry
KANBAN_TOOLS = [t for t in KANBAN_TOOLS if t != "otask_task_duplicate"]

HELPER_NAMES = {
    "_extract_task_object": "extract_task_object",
    "_fetch_task_subtasks": "fetch_task_subtasks",
    "_resolve_task_identifier": "resolve_task_identifier",
    "_replace_task_items_in_payload": "replace_task_items_in_payload",
    "_list_tasks_with_search_fallback": "list_tasks_with_search_fallback",
    "_resolve_project_id": "resolve_project_id",
    "_column_display_name": "column_display_name",
    "_column_identifier": "column_identifier",
    "_column_matches_patterns": "column_matches_patterns",
    "_column_type": "column_type",
    "_find_board_column_by_type": "find_board_column_by_type",
    "_find_final_board_column": "find_final_board_column",
    "_find_board_column_for_status": "find_board_column_for_status",
    "_reminder_date_validation_error": "reminder_date_validation_error",
    "_extract_columns_from_boards": "extract_columns_from_boards",
    "_columns_have_type": "columns_have_type",
    "_fetch_calendar_status_columns": "fetch_calendar_status_columns",
    "_fetch_board_columns_for_task": "fetch_board_columns_for_task",
    "_auto_discover_board_column_id": "auto_discover_board_column_id",
    "_task_done_flag": "task_done_flag",
    "_compact_tree_node": "compact_tree_node",
    "_summarize_tree_counts": "summarize_tree_counts",
    "_sort_compact_tasks": "sort_compact_tasks",
    "_parse_dt": "parse_dt",
    "_task_has_performer": "task_has_performer",
    "_task_in_review": "task_in_review",
    "_task_is_stale": "task_is_stale",
    "_build_digest_section": "build_digest_section",
    "_load_workspace_tags": "load_workspace_tags",
    "_load_task_for_tags": "load_task_for_tags",
    "_normalize_tag_id_list": "normalize_tag_id_list",
    "_resolve_requested_tag_ids": "resolve_requested_tag_ids",
    "_update_task_tags": "update_task_tags",
}

CALL_REPLACEMENTS = {
    "_ann(": "_ann(",
    "ctx.": "shared.ctx.",
    "board_column_cache": "shared.board_column_cache",
    "_extract_task_object": "extract_task_object",
    "_fetch_task_subtasks": "fetch_task_subtasks",
    "_resolve_task_identifier": "resolve_task_identifier",
    "_list_tasks_with_search_fallback": "list_tasks_with_search_fallback",
    "_resolve_project_id": "resolve_project_id",
    "_fetch_board_columns_for_task": "fetch_board_columns_for_task",
    "_find_board_column_for_status": "find_board_column_for_status",
    "_auto_discover_board_column_id": "auto_discover_board_column_id",
    "_task_done_flag": "task_done_flag",
    "_summarize_tree_counts": "summarize_tree_counts",
    "_sort_compact_tasks": "sort_compact_tasks",
    "_parse_dt": "parse_dt",
    "_task_has_performer": "task_has_performer",
    "_task_in_review": "task_in_review",
    "_task_is_stale": "task_is_stale",
    "_build_digest_section": "build_digest_section",
    "_load_task_for_tags": "load_task_for_tags",
    "_resolve_requested_tag_ids": "resolve_requested_tag_ids",
    "_update_task_tags": "update_task_tags",
    "_reminder_date_validation_error": "reminder_date_validation_error",
    "_extract_created_task_identity": "extract_created_task_identity",
    "_compact_tree_node": "compact_tree_node",
}


def _dedent_block(lines: list[str]) -> str:
    return "\n".join(line[4:] if line.startswith("    ") else line for line in lines).rstrip() + "\n"


def _extract_register_body(text: str) -> str:
    match = re.search(
        r"def register_task_tools\(.*?\) -> dict\[str, Any\]:\n.*?\"\"\".*?\"\"\"\n\n(.*)\n    exported = \{",
        text,
        re.DOTALL,
    )
    if not match:
        raise RuntimeError("Could not locate register_task_tools body")
    return match.group(1)


def _split_blocks(body: str) -> dict[str, str]:
    """Split inner register body into named blocks (tools + helpers)."""

    lines = body.splitlines()
    blocks: dict[str, list[str]] = {}
    current_name = "_preamble"
    current: list[str] = []
    pending_decorator: str | None = None

    tool_re = re.compile(r"^\s{4}def (otask_\w+|_\w+)")
    section_re = re.compile(r"^\s{4}#\s*-")

    for line in lines:
        if line.strip().startswith("@mcp_server.tool"):
            pending_decorator = line[4:] if line.startswith("    ") else line
            continue
        m = tool_re.match(line)
        if m:
            if current:
                blocks[current_name] = current
            current_name = m.group(1)
            current = []
            if pending_decorator and m.group(1).startswith("otask_"):
                current.append(pending_decorator)
                pending_decorator = None
            current.append(line[4:] if line.startswith("    ") else line)
            continue
        if section_re.match(line):
            if current:
                blocks[current_name] = current
            current_name = f"_section_before_{len(blocks)}"
            current = [line[4:] if line.startswith("    ") else line]
            continue
        stripped = line[4:] if line.startswith("    ") else line
        current.append(stripped)

    if current:
        blocks[current_name] = current

    return {k: "\n".join(v).rstrip() + "\n" for k, v in blocks.items()}


def _transform_tool_block(code: str) -> str:
    for old, new in CALL_REPLACEMENTS.items():
        code = code.replace(old, new)
    # auto_discover needs shared.ctx
    code = code.replace(
        "def auto_discover_board_column_id(\n    config: OtaskConfig, ws_slug: str, board_id: int | str\n) -> int | str | None:",
        "def auto_discover_board_column_id(\n    shared: TaskToolsShared,\n    config: OtaskConfig,\n    ws_slug: str,\n    board_id: int | str,\n) -> int | str | None:",
    )
    code = re.sub(
        r"auto_discover_board_column_id\(\s*\n\s*config, resolved_ws, board_id\s*\n\s*\)",
        "auto_discover_board_column_id(shared, config, resolved_ws, board_id)",
        code,
    )
    code = re.sub(
        r"auto_discover_board_column_id\(config, resolved_ws, board_id\)",
        "auto_discover_board_column_id(shared, config, resolved_ws, board_id)",
        code,
    )
    code = re.sub(
        r"update_task_tags\(client, resolved_ws, task_slug,",
        "update_task_tags(shared.ctx, client, resolved_ws, task_slug,",
        code,
    )
    return code


def _build_helpers(blocks: dict[str, str]) -> str:
    helper_keys = [k for k in HELPER_NAMES if k in blocks]
    preamble = blocks.get("_preamble", "")
    preamble_lines = [
        line
        for line in preamble.splitlines()
        if "board_column_cache" not in line and not line.strip().startswith("def _ann")
    ]

    parts = [HELPERS_HEADER, "\n".join(preamble_lines)]
    for key in helper_keys:
        code = blocks[key]
        code = re.sub(r"^\s*@mcp_server\.tool.*\n", "", code, flags=re.MULTILINE)
        for old, new in HELPER_NAMES.items():
            code = code.replace(f"def {old}", f"def {new}")
        for old, new in HELPER_NAMES.items():
            if old != new:
                code = code.replace(old, new)
        # board column cache + ctx in auto_discover
        code = code.replace(
            "client = ctx.get_client(config)",
            "client = shared.ctx.get_client(config)",
        )
        code = code.replace(
            "def auto_discover_board_column_id(\n    config: OtaskConfig, ws_slug: str, board_id: int | str\n)",
            "def auto_discover_board_column_id(\n    shared: TaskToolsShared,\n    config: OtaskConfig,\n    ws_slug: str,\n    board_id: int | str,\n)",
        )
        code = code.replace("board_column_cache", "shared.board_column_cache")
        code = code.replace("shared.shared.board_column_cache", "shared.board_column_cache")
        code = code.replace(
            "def update_task_tags(\n    client: Any,",
            "def update_task_tags(\n    ctx: ToolContext,\n    client: Any,",
        )
        parts.append(code)

    # module-level constants from preamble already included
    return "\n".join(parts)


def _indent_block(code: str, spaces: int = 4) -> str:
    prefix = " " * spaces
    lines = []
    for line in code.splitlines():
        lines.append(f"{prefix}{line}" if line.strip() else line)
    return "\n".join(lines).rstrip() + "\n"


def _build_module(name: str, doc: str, fn_name: str, tool_names: list[str], blocks: dict[str, str]) -> str:
    chunks = [
        HEADER_IMPORTS.format(doc=doc),
        f"\n\ndef {fn_name}(mcp_server: FastMCP, *, shared: TaskToolsShared) -> dict[str, Any]:\n",
        '    """Register tools; ``shared`` holds ctx and registration-time caches."""\n\n',
    ]
    for tool in tool_names:
        block = blocks.get(tool)
        if not block:
            raise KeyError(f"Missing tool block: {tool}")
        chunks.append(_indent_block(_transform_tool_block(block)))
        chunks.append("\n")
    chunks.append("    return collect_task_tool_exports(locals())\n")
    out_path = OUT / name
    out_path.write_text("".join(chunks), encoding="utf-8")
    return str(out_path)


def main() -> None:
    text = TASKS.read_text(encoding="utf-8")
    body = _extract_register_body(text)
    blocks = _split_blocks(body)

    helpers_path = OUT / "_tasks_helpers.py"
    helpers_path.write_text(_build_helpers(blocks), encoding="utf-8")

    modules = [
        ("tasks_list.py", "Task list/read MCP tools.", "register_tasks_list_tools", LIST_TOOLS),
        ("tasks_workspace.py", "Workspace overview MCP tools.", "register_tasks_workspace_tools", WORKSPACE_TOOLS),
        ("tasks_mutations.py", "Task create/update/delete MCP tools.", "register_tasks_mutations_tools", MUTATION_TOOLS),
        ("tasks_timers_files.py", "Task timers, files, calendar MCP tools.", "register_tasks_timers_files_tools", TIMERS_FILES_TOOLS),
        ("tasks_columns.py", "Task columns, checklist, custom fields MCP tools.", "register_tasks_columns_tools", COLUMNS_TOOLS),
        ("tasks_kanban.py", "Task kanban, tags, import/export MCP tools.", "register_tasks_kanban_tools", KANBAN_TOOLS),
    ]
    for name, doc, fn, tools in modules:
        _build_module(name, doc, fn, tools, blocks)

    TASKS.write_text(ORCHESTRATOR, encoding="utf-8")
    print("Split complete.")
    for p in [helpers_path, TASKS, *[OUT / m[0] for m in modules]]:
        lines = len(p.read_text(encoding="utf-8").splitlines())
        print(f"  {p.relative_to(ROOT)}: {lines} lines")


if __name__ == "__main__":
    main()
