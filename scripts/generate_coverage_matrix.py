#!/usr/bin/env python3
"""Generate docs/coverage-matrix.md from otask_endpoints.json and tool source scans."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TOOLS_DIR = SRC / "otask_mcp" / "tools"
CATALOG_PATH = SRC / "otask_mcp" / "otask_endpoints.json"
OUTPUT_PATH = ROOT / "docs" / "coverage-matrix.md"

# Intentionally unmapped (auth / account / onboarding — not agent-facing MCP tools)
INTENTIONALLY_UNMAPPED: dict[tuple[str, str], str] = {
    ("POST", "/api/v1/auth/login"): "auth bootstrap — handled by OtaskClient.login(), not a tool",
    ("POST", "/api/v1/auth/logout"): "session teardown — no MCP use case",
    ("POST", "/api/v1/auth/register"): "account signup — out of MCP scope",
    ("POST", "/api/v1/auth/reset"): "password reset — out of MCP scope",
    ("POST", "/api/v1/auth/forgot-password"): "password reset — out of MCP scope",
    ("POST", "/api/v1/auth/reset-password"): "password reset — out of MCP scope",
    ("GET", "/api/v1/me"): "user profile — covered by otask_user_get → GET /api/v1/users",
    ("GET", "/api/v1/user"): "user profile — covered by otask_user_get → GET /api/v1/users",
    ("PATCH", "/api/v1/user"): "profile update — otask_user_update covers partial fields",
    ("POST", "/api/v1/user/avatar"): "avatar upload — out of MCP scope",
    ("DELETE", "/api/v1/user/avatar"): "avatar delete — out of MCP scope",
    ("DELETE", "/api/v1/remove-account"): "account deletion — intentionally blocked",
    ("DELETE", "/api/v1/user"): "account deletion — intentionally blocked",
    ("POST", "/api/v1/analytics/1"): "onboarding analytics — not agent-facing",
    ("POST", "/api/v1/analytics/2"): "onboarding analytics — not agent-facing",
    ("GET", "/api/v1/onboarding"): "onboarding analytics — not agent-facing",
    ("POST", "/api/v1/onboarding"): "onboarding analytics — not agent-facing",
    ("POST", "/api/v1/users/updatePassword"): "password change — out of MCP scope",
    ("POST", "/api/v1/users/pictureUpdate"): "avatar upload — out of MCP scope",
    ("POST", "/api/v1/users/start-partner"): "partner program — out of MCP scope",
    ("POST", "/api/v1/users/subscribes/update"): "notification prefs — use otask_user_update_settings",
}

# Catalog endpoint → MCP tool(s) when AST scan misses aliases (UI route dupes, method drift)
MANUAL_MAPPINGS: dict[tuple[str, str], list[str]] = {
    ("GET", "/api/v1/ws/{ws_slug}/projects/all"): ["otask_projects_list"],
    ("GET", "/api/v1/ws/{ws_slug}/projects/list"): ["otask_projects_list"],
    (
        "POST",
        "/api/v1/ws/{ws_slug}/projects/{project_slug}/applications/{application_slug}/update-pinned",
    ): ["otask_project_application_update_pinned"],
    (
        "PATCH",
        "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/update",
    ): ["otask_task_comment_update"],
    ("PUT", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/get"): ["otask_task_files_list"],
    ("PUT", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload"): ["otask_task_file_upload"],
    (
        "PATCH",
        "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals/{intervalId}/update-comment",
    ): ["otask_task_interval_update_comment"],
    ("GET", "/api/v1/ws/{ws_slug}/clients/all"): ["otask_clients_list"],
    ("GET", "/api/v1/ws/{ws_slug}/members/list"): ["otask_members_list"],
    ("DELETE", "/api/v1/ws/{ws_slug}/members/{id}/invite"): ["otask_member_cancel_invite"],
    ("PUT", "/api/v1/ws/{ws_slug}/roles/{roleSlug}/update"): ["otask_role_update"],
    ("GET", "/api/v1/ws/{ws_slug}/crm/contacts/all"): ["otask_crm_contacts_list"],
    ("GET", "/api/v1/ws/{ws_slug}/crm/companies/all"): ["otask_crm_companies_list"],
    ("DELETE", "/api/v1/ws/{ws_slug}/articles/{article_slug}/delete"): ["otask_article_delete"],
    ("PATCH", "/api/v1/ws/{ws_slug}/projects/{project_slug}"): [
        "otask_project_update",
        "otask_board_update",
    ],
    ("POST", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move"): ["otask_task_move"],
    (
        "POST",
        "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals",
    ): ["otask_crm_deal", "otask_crm_deals_list", "otask_crm_deals_compact_list"],
    ("DELETE", "/api/v1/ws/{ws_slug}/crm/tasks"): ["otask_crm_tasks_bulk_delete"],
    (
        "POST",
        "/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/upload",
    ): ["otask_project_media_upload"],
    ("GET", "/api/v1/teams"): ["otask_teams_list"],
    ("GET", "/api/v1/teams/requests"): ["otask_team_requests_list"],
    ("POST", "/api/v1/ws/create"): ["otask_workspace_create"],
    ("POST", "/api/v1/ws/change-position"): ["otask_workspaces_change_position"],
    ("POST", "/api/v1/ws/{ws_slug}"): ["otask_workspace_overview"],
    ("GET", "/api/v1/users"): ["otask_user_get"],
    ("POST", "/api/v1/users/update-settings"): ["otask_user_update_settings"],
    ("POST", "/api/v1/users/update"): ["otask_user_update"],
}

# Catalog path segment aliases → single canonical name per group
_PATH_PARAM_CANONICAL: dict[str, str] = {
    "roleSlug": "role_slug",
    "role_slug": "role_slug",
    "intervalId": "interval_id",
    "interval_id": "interval_id",
    "comment_slug": "comment_slug",
    "comment": "comment_slug",
    "mediaSlug": "media_slug",
    "media_slug": "media_slug",
    "application_slug": "application_slug",
    "application": "application_slug",
    "media": "media_slug",
    "media_slug": "media_slug",
    "tasksCustomField_id": "field_id",
    "field_id": "field_id",
    "customFieldId": "custom_field_id",
    "taskColumn_id": "task_column_id",
    "id": "id",
    "member_id": "id",
}

# Alternate HTTP methods used by MCP vs OpenAPI catalog
_METHOD_ALIASES: dict[tuple[str, str], list[str]] = {
    ("PUT", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/get"): ["POST"],
    ("PUT", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload"): ["POST"],
    ("PATCH", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/{comment_slug}/update"): ["POST"],
}

# Catalog path → equivalent implementation path(s) in tool code
_ENDPOINT_ALIASES: dict[str, list[str]] = {
    "/api/v1/ws/{ws_slug}/projects/all": [
        "/api/v1/ws/{ws_slug}/panel/projects",
        "/api/v1/ws/{ws_slug}/projects/list",
    ],
    "/api/v1/ws/{ws_slug}/projects/list": ["/api/v1/ws/{ws_slug}/panel/projects"],
    "/api/v1/ws/{ws_slug}/clients/all": ["/api/v1/ws/{ws_slug}/clients"],
    "/api/v1/ws/{ws_slug}/members/list": ["/api/v1/ws/{ws_slug}/members"],
    "/api/v1/ws/{ws_slug}/members/{id}/invite": [
        "/api/v1/ws/{ws_slug}/members/{id}/cancel",
    ],
    "/api/v1/ws/{ws_slug}/roles/{roleSlug}/update": [
        "/api/v1/ws/{ws_slug}/roles/{role_slug}/update",
    ],
    "/api/v1/ws/{ws_slug}/crm/contacts/all": ["/api/v1/ws/{ws_slug}/crm/contacts"],
    "/api/v1/ws/{ws_slug}/crm/companies/all": ["/api/v1/ws/{ws_slug}/crm/companies"],
    "/api/v1/ws/{ws_slug}/articles/{article_slug}/delete": [
        "/api/v1/ws/{ws_slug}/articles/{article_slug}",
    ],
    "/api/v1/me": ["/api/v1/users"],
    "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals": [
        "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list",
    ],
    "/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media}/upload": [
        "/api/v1/ws/{ws_slug}/projects/{project_slug}/media/{media_slug}/upload",
    ],
}


def _canonicalize_path(path: str) -> str:
    """Normalize path param names for comparison."""

    def _repl(match: re.Match[str]) -> str:
        name = match.group(1)
        return "{" + _PATH_PARAM_CANONICAL.get(name, name) + "}"

    text = path.strip()
    if not text.startswith("/"):
        text = "/" + text
    return re.sub(r"\{([^}]+)\}", _repl, text)


def _normalize_path(path: str) -> str:
    text = _canonicalize_path(path)
    text = re.sub(r"/api/v1/ws/[^/\"']+/tasks", "/api/v1/ws/{ws_slug}/tasks", text)
    text = re.sub(r"/api/v1/ws/[^/\"']+", "/api/v1/ws/{ws_slug}", text)
    return text


def _path_to_pattern(path: str) -> re.Pattern[str]:
    canonical = _canonicalize_path(path)
    escaped = re.escape(canonical)
    escaped = re.sub(r"\\{[^}]+\\}", r"[^/]+", escaped)
    return re.compile("^" + escaped + "$")


def _extract_string(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            else:
                parts.append("{param}")
        return "".join(parts)
    if isinstance(node, ast.Tuple):
        joined = "".join(part for part in (_extract_string(elt) or "") for elt in node.elts)
        return joined or None
    return None


def _extract_endpoint_template_from_call(call: ast.Call) -> str | None:
    for keyword in call.keywords:
        if keyword.arg in ("endpoint_template", "endpoint") and keyword.value is not None:
            return _extract_string(keyword.value)
    return None


def _extract_method_from_call(call: ast.Call) -> str | None:
    for keyword in call.keywords:
        if keyword.arg == "method" and keyword.value is not None:
            return _extract_string(keyword.value)
    return None


def _scan_simple_calls(source: str) -> list[tuple[str, str, str]]:
    """Pick up await _simple(..., method=..., endpoint_template=...) in post160_gaps etc."""

    results: list[tuple[str, str, str]] = []
    fn_blocks = list(re.finditer(r"(?:async )?def (otask_\w+)\([^)]*\)[^:]*:", source))
    for i, fn_match in enumerate(fn_blocks):
        fn_name = fn_match.group(1)
        start = fn_match.end()
        end = fn_blocks[i + 1].start() if i + 1 < len(fn_blocks) else len(source)
        block = source[start:end]
        for call_match in re.finditer(r"await _simple\s*\(", block):
            call_start = call_match.end()
            depth = 1
            pos = call_start
            while pos < len(block) and depth:
                ch = block[pos]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                pos += 1
            call_text = block[call_start : pos - 1]
            method_m = re.search(r'method\s*=\s*["\'](\w+)["\']', call_text)
            if not method_m:
                continue
            method = method_m.group(1).upper()
            path_parts = re.findall(r'["\'](/api/v1/[^"\']+)["\']', call_text)
            if not path_parts:
                tmpl_m = re.search(
                    r"endpoint_template\s*=\s*[\"'](/api/v1/[^\"']+)[\"']",
                    call_text,
                )
                if tmpl_m:
                    path_parts = [tmpl_m.group(1)]
            if path_parts:
                endpoint = "".join(path_parts)
                results.append((method, endpoint, fn_name))
    return results


def _scan_file_for_requests(path: Path) -> list[tuple[str, str, str]]:
    """Return list of (method, path_template, tool_hint) from a tool module."""

    source = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source)
    except SyntaxError:
        tree = None

    current_tool = path.stem
    results: list[tuple[str, str, str]] = []

    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
                "otask_"
            ):
                current_tool = node.name

            if not isinstance(node, ast.Call):
                continue

            call_node = node
            if isinstance(node, ast.Await) and isinstance(node.value, ast.Call):
                call_node = node.value

            func = call_node.func
            name = ""
            if isinstance(func, ast.Attribute):
                name = func.attr
            elif isinstance(func, ast.Name):
                name = func.id

            if name not in ("request", "_do_request"):
                continue

            args = call_node.args
            method: str | None = None
            endpoint: str | None = None

            if name == "request" and len(args) >= 2:
                method = _extract_string(args[0])
                endpoint = _extract_string(args[1])
            elif name == "_do_request" and len(args) >= 4:
                method = _extract_string(args[2])
                endpoint = _extract_string(args[3])

            if method and endpoint:
                results.append((method.upper(), endpoint, current_tool))

    for match in re.finditer(
        r'(?:await )?client\.request\(\s*["\'](\w+)["\']\s*,\s*(f?["\'])(.+?)\2',
        source,
        re.DOTALL,
    ):
        method = match.group(1).upper()
        raw_path = match.group(3)
        pos = match.start()
        tool_hint = path.stem
        for fn_match in re.finditer(r"(?:async )?def (otask_\w+)", source[:pos]):
            tool_hint = fn_match.group(1)
        endpoint = raw_path if raw_path.startswith("/") else f"/{raw_path}"
        if "{" in endpoint or "/api/" in endpoint:
            results.append((method, endpoint, tool_hint))

    fn_blocks = list(re.finditer(r"(?:async )?def (otask_\w+)\([^)]*\)[^:]*:", source))
    for i, fn_match in enumerate(fn_blocks):
        fn_name = fn_match.group(1)
        start = fn_match.end()
        end = fn_blocks[i + 1].start() if i + 1 < len(fn_blocks) else len(source)
        block = source[start:end]
        method_m = re.search(r'method\s*=\s*["\'](\w+)["\']', block)
        if not method_m:
            continue
        method = method_m.group(1).upper()
        for tmpl in re.finditer(r'\w+_template\s*=\s*["\'](/api/v1/[^"\']+)["\']', block):
            results.append((method, tmpl.group(1), fn_name))
        paren_m = re.search(
            r"endpoint_template\s*=\s*\(\s*((?:\s*\"(/api/v1/[^\"]+)\"\s*)+)\)",
            block,
        )
        if paren_m:
            strings = re.findall(r'"(/api/v1/[^"]+)"', paren_m.group(1))
            if strings:
                results.append((method, "".join(strings), fn_name))
        for tmpl in re.finditer(
            r'endpoint(?:_template)?\s*=\s*f["\'](/api/v1/[^"\']*\{ws_slug\}[^"\']*)["\']',
            block,
        ):
            path = re.sub(r"\{[^}]+\}", "{param}", tmpl.group(1))
            results.append((method, path, fn_name))

    results.extend(_scan_simple_calls(source))
    return results


def _load_catalog() -> list[dict]:
    data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return [item for item in data if isinstance(item, dict)]


def _methods_for_catalog(catalog_method: str, catalog_path: str) -> set[str]:
    methods = {catalog_method.upper()}
    for alt in _METHOD_ALIASES.get((catalog_method.upper(), catalog_path), []):
        methods.add(alt.upper())
    return methods


def _paths_for_catalog(catalog_path: str) -> list[str]:
    paths = [catalog_path]
    paths.extend(_ENDPOINT_ALIASES.get(catalog_path, []))
    return paths


def _match_endpoint(
    catalog_path: str,
    catalog_method: str,
    scanned: list[tuple[str, str, str]],
) -> list[str]:
    tools: set[str] = set()
    catalog_methods = _methods_for_catalog(catalog_method, catalog_path)

    for compare_path in _paths_for_catalog(catalog_path):
        pattern = _path_to_pattern(compare_path)
        for method, path, tool in scanned:
            if method not in catalog_methods:
                continue
            norm = _canonicalize_path(path)
            norm = re.sub(r"\{param\}", "{ws_slug}", norm)
            if pattern.match(norm) or pattern.match(_normalize_path(norm)):
                tools.add(tool)

    return sorted(tools)


def main() -> int:
    catalog = _load_catalog()
    scanned: list[tuple[str, str, str]] = []
    for py_file in sorted(TOOLS_DIR.rglob("*.py")):
        scanned.extend(_scan_file_for_requests(py_file))
    for extra in (SRC / "otask_mcp" / "server_core.py", SRC / "otask_mcp" / "server.py"):
        if extra.is_file():
            scanned.extend(_scan_file_for_requests(extra))

    rows: list[tuple[str, str, str, str, str]] = []
    unmapped_phase2: list[tuple[str, str, str]] = []
    intentional: list[tuple[str, str, str]] = []
    mapped_count = 0

    for item in catalog:
        method = str(item.get("method", "GET")).upper()
        path = str(item.get("path", ""))
        section = str(item.get("section", ""))
        title = str(item.get("title", ""))
        key = (method, path)

        if key in INTENTIONALLY_UNMAPPED:
            intentional.append((method, path, INTENTIONALLY_UNMAPPED[key]))
            rows.append(
                (
                    method,
                    path,
                    section,
                    title,
                    f"intentionally unmapped ({INTENTIONALLY_UNMAPPED[key]})",
                )
            )
            continue

        tools: list[str] = []
        if key in MANUAL_MAPPINGS:
            tools = sorted(set(MANUAL_MAPPINGS[key]))
        else:
            tools = _match_endpoint(path, method, scanned)

        if tools:
            mapped_count += 1
            rows.append((method, path, section, title, ", ".join(tools)))
        else:
            unmapped_phase2.append((method, path, title))
            rows.append((method, path, section, title, "UNMAPPED (Phase 2)"))

    pct = 100 * mapped_count / len(catalog) if catalog else 0.0
    lines = [
        "# oTask API Coverage Matrix",
        "",
        "> Post-1.6.0 gap closure. Run `python scripts/generate_coverage_matrix.py` to refresh.",
        "",
        "## Summary",
        "",
        f"- Catalog endpoints: **{len(catalog)}**",
        f"- Mapped to MCP tools (heuristic + aliases): **{mapped_count}** (**{pct:.1f}%**)",
        f"- UNMAPPED (Phase 2): **{len(unmapped_phase2)}**",
        f"- Intentionally unmapped: **{len(intentional)}**",
        "",
        "## Phase 2 gap list (UNMAPPED)",
        "",
    ]
    if unmapped_phase2:
        for method, path, title in unmapped_phase2:
            lines.append(f"- `{method} {path}` — {title}")
    else:
        lines.append("- _(none — all catalog endpoints mapped or intentionally deferred)_")
    lines.extend(["", "## Intentionally unmapped", ""])
    for method, path, reason in intentional:
        lines.append(f"- `{method} {path}` — {reason}")
    lines.extend(
        [
            "",
            "## Scanner notes",
            "",
            "- UI duplicate list routes (`projects/all`, `projects/list`) map to `otask_projects_list` → `panel/projects`.",
            "- Catalog `PUT` on task files may be implemented as `POST` in tools (`otask_task_files_list`, `otask_task_file_upload`).",
            "- Path param aliases: `roleSlug`↔`role_slug`, `intervalId`↔`interval_id`, `members/{id}/invite`↔`cancel`.",
            "",
            "## Full matrix",
            "",
            "| Method | Path | Section | Title | MCP tool(s) |",
            "|---|---|---|---|---|",
        ]
    )
    for method, path, section, title, tools in rows:
        esc = title.replace("|", "\\|")
        lines.append(f"| {method} | `{path}` | {section} | {esc} | {tools} |")

    OUTPUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        f"Wrote {OUTPUT_PATH} ({len(catalog)} endpoints, "
        f"{mapped_count} mapped, {len(unmapped_phase2)} Phase 2 gaps, "
        f"{len(intentional)} intentional)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
