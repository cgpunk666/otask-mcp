#!/usr/bin/env python3
"""Extract finance (8) + storage (6) tools from server.py into modular files."""

import ast, json, textwrap
from pathlib import Path

SERVER = Path("src/otask_mcp/server.py")
SRC = SERVER.read_text()
LINES = SRC.splitlines()
TREE = ast.parse(SRC)


def func_blocks(tree, prefixes):
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any(node.name.startswith(p) for p in prefixes):
                dec_start = node.lineno
                i = node.lineno - 1
                while i > 0:
                    line = LINES[i - 1].strip()
                    if line.startswith("@"):
                        dec_start = i
                        i -= 1
                    elif line == "" or line.startswith("#"):
                        i -= 1
                    else:
                        break
                out.append((node.name, dec_start, node.end_lineno))
    out.sort(key=lambda x: x[1])
    return out


FINANCE = func_blocks(TREE, ["otask_payment"])
STORAGE = func_blocks(TREE, ["otask_storage_"])

print(f"Finance: {len(FINANCE)} functions")
for n, s, e in FINANCE:
    print(f"  {n}: L{s}-{e}")
print(f"Storage: {len(STORAGE)} functions")
for n, s, e in STORAGE:
    print(f"  {n}: L{s}-{e}")


def collect_deps(blocks):
    """Find all _-prefixed names + OtaskAPIError called within the function bodies."""
    helpers = set()
    for name, start, end in blocks:
        func_src = "\n".join(LINES[start - 1 : end])
        tree = ast.parse(func_src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id.startswith("_"):
                    helpers.add(node.func.id)
                elif isinstance(node.func, ast.Attribute) and node.func.attr.startswith("_"):
                    helpers.add(node.func.attr)
            elif isinstance(node, ast.Name) and node.id == "OtaskAPIError":
                helpers.add("OtaskAPIError")
    return sorted(helpers)


def build_module(blocks, domain_name):
    helper_names = collect_deps(blocks)
    print(f"  {domain_name} helpers: {helper_names}")

    # Build helper proxy functions
    helper_lines = []
    for h in helper_names:
        if h == "OtaskAPIError":
            helper_lines.append(f"    OtaskAPIError = helpers[\"OtaskAPIError\"]")
            helper_lines.append("")
        else:
            helper_lines.append(f"    def {h}(*args: Any, **kwargs: Any) -> Any:")
            helper_lines.append(f'        return helpers["{h}"](*args, **kwargs)')
            helper_lines.append("")

    func_parts = []
    func_names = []
    for name, start, end in blocks:
        block_lines = LINES[start - 1 : end]
        fixed = []
        for line in block_lines:
            if line.strip().startswith("@mcp.tool()"):
                line = line.replace("@mcp.tool()", "@mcp_server.tool()")
            fixed.append(line)
        dedented = textwrap.dedent("\n".join(fixed))
        func_parts.append(dedented)
        func_names.append(name)

    parts = [
        f'"""Autonomous extraction - {domain_name} domain tools."""',
        "",
        "from __future__ import annotations",
        "",
        "from typing import Any",
        "",
        "from mcp.server.fastmcp import FastMCP",
        "",
        "",
        f"def register_{domain_name}_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:",
        f'    """Register {domain_name} tools on the provided FastMCP instance."""',
        "",
    ]
    parts.extend(helper_lines)

    for func_src in func_parts:
        indented = textwrap.indent(func_src, "    ")
        parts.append(indented)
        parts.append("")

    exports_pairs = ", ".join(f'"{n}": {n}' for n in func_names)
    exports_dict = "{" + exports_pairs + "}"
    parts.append(f"    return {exports_dict}")

    return "\n".join(parts), func_names


finance_content, finance_names = build_module(FINANCE, "finance")
storage_content, storage_names = build_module(STORAGE, "storage")

Path("src/otask_mcp/tools/finance.py").write_text(finance_content)
Path("src/otask_mcp/tools/storage.py").write_text(storage_content)
print(f"\nWrote tools/finance.py: {len(finance_content)} bytes, {len(finance_names)} tools")
print(f"Wrote tools/storage.py: {len(storage_content)} bytes, {len(storage_names)} tools")

# Patch server.py
all_blocks = sorted(FINANCE + STORAGE, key=lambda x: x[1])
lines_to_remove = set()
for name, start, end in all_blocks:
    for i in range(start, end + 1):
        lines_to_remove.add(i)

new_lines = [line for i, line in enumerate(LINES, 1) if i not in lines_to_remove]
print(f"Removed {len(lines_to_remove)} lines ({len(LINES)} -> {len(new_lines)})")

src = "\n".join(new_lines)

# Add imports
import_marker = "from .tools.members import register_members_tools"
if import_marker in src:
    src = src.replace(
        import_marker,
        import_marker
        + "\nfrom .tools.finance import register_finance_tools"
        + "\nfrom .tools.storage import register_storage_tools",
    )
    print("Added imports")
else:
    print("WARNING: import marker not found")

# Add register calls
reg_marker = "_MEMBERS_TOOL_EXPORTS = register_members_tools(mcp, helpers=globals())\nglobals().update(_MEMBERS_TOOL_EXPORTS)"
if reg_marker in src:
    src = src.replace(
        reg_marker,
        reg_marker
        + "\n_FINANCE_TOOL_EXPORTS = register_finance_tools(mcp, helpers=globals())"
        + "\nglobals().update(_FINANCE_TOOL_EXPORTS)"
        + "\n_STORAGE_TOOL_EXPORTS = register_storage_tools(mcp, helpers=globals())"
        + "\nglobals().update(_STORAGE_TOOL_EXPORTS)",
    )
    print("Added register calls")
else:
    print("WARNING: register marker not found")

while "\n\n\n" in src:
    src = src.replace("\n\n\n", "\n\n")

SERVER.write_text(src)
print(f"Final server.py: {len(src.splitlines())} lines")
