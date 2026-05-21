#!/usr/bin/env python3
"""Extract clients (4) + members (11) tools from server.py into modular files.
Uses the register_*_tools(mcp_server, helpers=globals()) pattern like crm/tasks/projects."""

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


CLIENTS = func_blocks(TREE, ["otask_client"])
MEMBERS = func_blocks(TREE, ["otask_member", "otask_members_"])

print(f"Clients: {len(CLIENTS)} functions")
for n, s, e in CLIENTS:
    print(f"  {n}: L{s}-{e}")
print(f"Members: {len(MEMBERS)} functions")
for n, s, e in MEMBERS:
    print(f"  {n}: L{s}-{e}")


def collect_helper_names(blocks):
    """Find all _-prefixed names called within the function bodies."""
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
    return sorted(helpers)


def build_module(blocks, domain_name):
    helper_names = collect_helper_names(blocks)
    print(f"  {domain_name} helpers needed: {helper_names}")

    # Build helper proxy lines (wrapper functions for monkeypatch compatibility)
    helper_lines = []
    for h in helper_names:
        helper_lines.append(f"    def {h}(*args: Any, **kwargs: Any) -> Any:")
        helper_lines.append(f'        return helpers["{h}"](*args, **kwargs)')
        helper_lines.append("")

    # Build function source blocks (dedented, with @mcp_server.tool())
    func_parts = []
    func_names = []
    for name, start, end in blocks:
        block_lines = LINES[start - 1 : end]
        # Replace @mcp.tool() with @mcp_server.tool()
        fixed = []
        for line in block_lines:
            if line.strip().startswith("@mcp.tool()"):
                line = line.replace("@mcp.tool()", "@mcp_server.tool()")
            fixed.append(line)
        # Dedent 4 spaces (they were nested in server.py)
        dedented = textwrap.dedent("\n".join(fixed))
        func_parts.append(dedented)
        func_names.append(name)

    # Assemble module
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
    parts.append("")

    for func_src in func_parts:
        # Re-indent function body inside register function
        indented = textwrap.indent(func_src, "    ")
        parts.append(indented)
        parts.append("")

    # Return dict
    exports_pairs = ", ".join(f'"{n}": {n}' for n in func_names)
    exports_dict = "{" + exports_pairs + "}"
    parts.extend([
        f"    return {exports_dict}",
    ])

    return "\n".join(parts), func_names


clients_content, clients_names = build_module(CLIENTS, "clients")
members_content, members_names = build_module(MEMBERS, "members")

Path("src/otask_mcp/tools/clients.py").write_text(clients_content)
Path("src/otask_mcp/tools/members.py").write_text(members_content)
print(f"\nWrote tools/clients.py: {len(clients_content)} bytes, {len(clients_names)} tools")
print(f"Wrote tools/members.py: {len(members_content)} bytes, {len(members_names)} tools")

# Patch server.py
all_blocks = sorted(CLIENTS + MEMBERS, key=lambda x: x[1])
lines_to_remove = set()
for name, start, end in all_blocks:
    for i in range(start, end + 1):
        lines_to_remove.add(i)

new_lines = [line for i, line in enumerate(LINES, 1) if i not in lines_to_remove]
print(f"Removed {len(lines_to_remove)} lines ({len(LINES)} -> {len(new_lines)})")

src = "\n".join(new_lines)

# Fix imports - replace old _register imports with register_*_tools
src = src.replace(
    "from .tools.clients import _register as _register_clients",
    "from .tools.clients import register_clients_tools",
)
src = src.replace(
    "from .tools.members import _register as _register_members",
    "from .tools.members import register_members_tools",
)

# Fix register calls
src = src.replace(
    "_CLIENTS_TOOL_EXPORTS = _register_clients(mcp, helpers=globals())\nglobals().update(_CLIENTS_TOOL_EXPORTS)",
    "_CLIENTS_TOOL_EXPORTS = register_clients_tools(mcp, helpers=globals())\nglobals().update(_CLIENTS_TOOL_EXPORTS)",
)
src = src.replace(
    "_MEMBERS_TOOL_EXPORTS = _register_members(mcp, helpers=globals())\nglobals().update(_MEMBERS_TOOL_EXPORTS)",
    "_MEMBERS_TOOL_EXPORTS = register_members_tools(mcp, helpers=globals())\nglobals().update(_MEMBERS_TOOL_EXPORTS)",
)

while "\n\n\n" in src:
    src = src.replace("\n\n\n", "\n\n")

SERVER.write_text(src)
final_lines = src.splitlines()
print(f"\nFinal server.py: {len(final_lines)} lines")

Path("/tmp/_split4_names.json").write_text(json.dumps({
    "clients": clients_names,
    "members": members_names,
}))
print("Saved tool names to /tmp/_split4_names.json")
