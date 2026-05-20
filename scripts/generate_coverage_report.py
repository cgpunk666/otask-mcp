#!/usr/bin/env python3
"""Generate oTask MCP coverage audit report.

Compares catalog endpoints from ``otask_endpoints.json`` with typed MCP tools
implemented in ``server.py`` and writes:
- docs/coverage-report.json (machine-readable)
- docs/coverage-report.md (human-readable summary)
"""

from __future__ import annotations

import ast
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = ROOT / "src" / "otask_mcp" / "server.py"
CATALOG_PATH = ROOT / "src" / "otask_mcp" / "otask_endpoints.json"
REPORT_JSON_PATH = ROOT / "docs" / "coverage-report.json"
REPORT_MD_PATH = ROOT / "docs" / "coverage-report.md"

RAW_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


@dataclass
class ToolInfo:
    name: str
    method: str | None
    endpoint_template: str | None


@dataclass(frozen=True)
class EndpointKey:
    method: str
    path: str


def _normalize_path(path: str) -> str:
    """Normalize templated URL segments for matching.

    /api/v1/ws/{ws_slug}/projects/{project_slug} -> /api/v1/ws/{}/projects/{}
    """

    normalized = re.sub(r"\{[^}]+\}", "{}", path)
    normalized = re.sub(r"/+", "/", normalized)
    return normalized.rstrip("/") or "/"


def _const_str(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                parts.append("{}")
            else:
                return None
        return "".join(parts)
    return None


def _is_tool_function(node: ast.FunctionDef) -> bool:
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
            if dec.func.attr == "tool":
                return True
    return False


def extract_tools(server_source: str) -> list[ToolInfo]:
    tree = ast.parse(server_source)
    tools: list[ToolInfo] = []

    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not _is_tool_function(node):
            continue

        method: str | None = None
        endpoint_template: str | None = None

        for stmt in node.body:
            if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
                continue
            target = stmt.targets[0]
            if not isinstance(target, ast.Name):
                continue
            var = target.id
            value = _const_str(stmt.value)

            if value is None:
                continue

            if var in {"method", "METHOD"} and method is None:
                method = value.upper()
            if var in {"endpoint_template", "ENDPOINT", "endpoint"} and endpoint_template is None:
                endpoint_template = value

        tools.append(ToolInfo(name=node.name, method=method, endpoint_template=endpoint_template))

    return tools


def load_catalog(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Endpoint catalog must be a JSON list")
    return data


def build_report() -> dict[str, Any]:
    server_source = SERVER_PATH.read_text(encoding="utf-8")
    tools = extract_tools(server_source)
    catalog = load_catalog(CATALOG_PATH)

    catalog_rows: list[dict[str, Any]] = []
    for item in catalog:
        method = str(item.get("method", "")).upper()
        path = str(item.get("path", ""))
        catalog_rows.append(
            {
                "section": item.get("section"),
                "title": item.get("title"),
                "method": method,
                "path": path,
                "path_normalized": _normalize_path(path),
            }
        )

    mapped_tools: list[ToolInfo] = [
        t
        for t in tools
        if t.method and t.endpoint_template and t.endpoint_template.startswith("/api/v1/")
    ]

    typed_endpoint_to_tools: dict[EndpointKey, list[str]] = defaultdict(list)
    for tool in mapped_tools:
        key = EndpointKey(tool.method or "", _normalize_path(tool.endpoint_template or ""))
        typed_endpoint_to_tools[key].append(tool.name)

    typed_keys = set(typed_endpoint_to_tools.keys())

    covered_typed: list[dict[str, Any]] = []
    covered_raw_only: list[dict[str, Any]] = []
    uncovered: list[dict[str, Any]] = []

    for row in catalog_rows:
        key = EndpointKey(row["method"], row["path_normalized"])
        if key in typed_keys:
            covered_typed.append(
                {
                    **row,
                    "tools": sorted(typed_endpoint_to_tools[key]),
                    "coverage": "covered_typed",
                }
            )
            continue

        raw_reachable = row["method"] in RAW_ALLOWED_METHODS and str(row["path"]).startswith("/api/v1/")
        if raw_reachable:
            covered_raw_only.append({**row, "tools": ["otask_raw_request"], "coverage": "covered_raw_only"})
        else:
            uncovered.append({**row, "tools": [], "coverage": "uncovered"})

    typed_not_in_catalog: list[dict[str, Any]] = []
    catalog_keys = {EndpointKey(r["method"], r["path_normalized"]) for r in catalog_rows}
    for key in sorted(typed_keys - catalog_keys, key=lambda k: (k.method, k.path)):
        typed_not_in_catalog.append(
            {
                "method": key.method,
                "path_normalized": key.path,
                "tools": sorted(typed_endpoint_to_tools[key]),
            }
        )

    report = {
        "meta": {
            "catalog_path": str(CATALOG_PATH.relative_to(ROOT)),
            "server_path": str(SERVER_PATH.relative_to(ROOT)),
            "normalization": "replace {var} with {} and trim trailing slash",
            "heuristics": [
                "tool is counted if decorated with @mcp.tool()",
                "typed endpoint mapping uses first string assignment to method/METHOD and endpoint_template/endpoint/ENDPOINT",
                "covered_raw_only requires catalog endpoint path to start with /api/v1/ and method in GET,POST,PUT,PATCH,DELETE",
            ],
        },
        "totals": {
            "total_catalog_endpoints": len(catalog_rows),
            "total_tools": len(tools),
            "tools_with_typed_endpoint_mapping": len(mapped_tools),
            "unique_typed_method_path_pairs": len(typed_keys),
            "covered_typed": len(covered_typed),
            "covered_raw_only": len(covered_raw_only),
            "uncovered": len(uncovered),
            "typed_not_in_catalog": len(typed_not_in_catalog),
        },
        "tools": [
            {
                "name": t.name,
                "method": t.method,
                "endpoint_template": t.endpoint_template,
                "mapped": bool(t.method and t.endpoint_template),
            }
            for t in tools
        ],
        "coverage": {
            "covered_typed": covered_typed,
            "covered_raw_only": covered_raw_only,
            "uncovered": uncovered,
            "typed_not_in_catalog": typed_not_in_catalog,
        },
    }
    return report


def _render_markdown(report: dict[str, Any]) -> str:
    totals = report["totals"]
    lines: list[str] = []
    lines.append("# oTask MCP Coverage Report")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Total catalog endpoints: {totals['total_catalog_endpoints']}")
    lines.append(f"- Total MCP tools (@mcp.tool): {totals['total_tools']}")
    lines.append(f"- Tools with typed endpoint mapping: {totals['tools_with_typed_endpoint_mapping']}")
    lines.append(f"- Unique typed method+path pairs: {totals['unique_typed_method_path_pairs']}")
    lines.append(f"- Covered (typed): {totals['covered_typed']}")
    lines.append(f"- Covered (raw only): {totals['covered_raw_only']}")
    lines.append(f"- Uncovered: {totals['uncovered']}")
    lines.append(f"- Typed endpoints not present in catalog: {totals['typed_not_in_catalog']}")
    lines.append("")

    lines.append("## Heuristic mapping rules")
    lines.append("")
    for item in report["meta"]["heuristics"]:
        lines.append(f"- {item}")
    lines.append("")

    lines.append("## Coverage buckets")
    lines.append("")
    lines.append("### covered_typed")
    lines.append(f"Count: {totals['covered_typed']}")
    for item in report["coverage"]["covered_typed"][:25]:
        lines.append(f"- `{item['method']} {item['path']}` -> {', '.join(item['tools'])}")
    if totals["covered_typed"] > 25:
        lines.append(f"- ... and {totals['covered_typed'] - 25} more (see coverage-report.json)")
    lines.append("")

    lines.append("### covered_raw_only")
    lines.append(f"Count: {totals['covered_raw_only']}")
    for item in report["coverage"]["covered_raw_only"][:25]:
        lines.append(f"- `{item['method']} {item['path']}`")
    if totals["covered_raw_only"] > 25:
        lines.append(f"- ... and {totals['covered_raw_only'] - 25} more (see coverage-report.json)")
    lines.append("")

    lines.append("### uncovered")
    lines.append(f"Count: {totals['uncovered']}")
    for item in report["coverage"]["uncovered"][:25]:
        lines.append(f"- `{item['method']} {item['path']}`")
    if totals["uncovered"] > 25:
        lines.append(f"- ... and {totals['uncovered'] - 25} more (see coverage-report.json)")
    lines.append("")

    lines.append("## Typed endpoints not in catalog")
    lines.append("")
    lines.append(f"Count: {totals['typed_not_in_catalog']}")
    for item in report["coverage"]["typed_not_in_catalog"]:
        lines.append(f"- `{item['method']} {item['path_normalized']}` -> {', '.join(item['tools'])}")
    lines.append("")

    lines.append("## Repro")
    lines.append("")
    lines.append("- `python scripts/generate_coverage_report.py`")

    return "\n".join(lines)


def main() -> None:
    report = build_report()
    REPORT_JSON_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT_MD_PATH.write_text(_render_markdown(report) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_JSON_PATH.relative_to(ROOT)}")
    print(f"Wrote {REPORT_MD_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
