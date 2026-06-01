"""One-off WP2 migration: helpers=globals() -> ToolContext + server_core imports."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "src" / "otask_mcp" / "tools"

SPECIAL_IMPORTS: dict[str, str] = {
    "OtaskAPIError": "from ..client import OtaskAPIError",
    "_paginate_all": "from ._pagination import paginate_all as _paginate_all",
    "_apply_compact_output": "from .compact_output import apply_compact_output as _apply_compact_output",
    "_post_json": "from ..server_core import _post_json",
}

RUNTIME_HELPERS = frozenset({"_config_factory", "_get_client"})


def collect_helpers(text: str) -> set[str]:
    keys = set(re.findall(r'helpers\["([^"]+)"\]', text))
    keys.update(re.findall(r"helpers\['([^']+)'\]", text))
    return keys


def find_register_body_span(body: str, register_name: str) -> tuple[int, int, int]:
    """Return (body_start, middle_start, tools_start) indices inside register_*."""
    marker = f"def {register_name}("
    start = body.find(marker)
    if start < 0:
        raise ValueError(f"No {register_name} in file")
    colon = body.find(":", start)
    if colon < 0:
        raise ValueError(f"No colon after {register_name}")
    # Skip optional docstring immediately after signature colon.
    pos = colon + 1
    while pos < len(body) and body[pos] in "\r\n":
        pos += 1
    if body.startswith('"""', pos) or body.startswith("'''", pos):
        quote = body[pos : pos + 3]
        end_q = body.find(quote, pos + 3)
        if end_q < 0:
            raise ValueError(f"Unclosed docstring in {register_name}")
        pos = end_q + 3
        while pos < len(body) and body[pos] in "\r\n":
            pos += 1
    tools = body.find("\n    @mcp_server.tool", pos)
    if tools < 0:
        raise ValueError(f"Could not locate @mcp_server.tool in {register_name}")
    return start, pos, tools


def _is_helpers_wrapper_def(line: str) -> bool:
    return bool(re.match(r"def _\w+\(\*args: Any, \*\*kwargs: Any\) -> Any:", line.strip()))


def strip_wrapper_block(body: str, register_name: str) -> str:
    """Remove helpers wrappers inside register_*; keep _ann() and local helpers."""
    _, middle_start, tools_start = find_register_body_span(body, register_name)
    middle = body[middle_start:tools_start]
    lines = middle.splitlines(keepends=True)
    kept: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("def _ann("):
            kept.append(line)
            i += 1
            while i < len(lines) and (lines[i].startswith("        ") or lines[i].strip() == ""):
                kept.append(lines[i])
                i += 1
            continue
        if stripped == 'OtaskAPIError = helpers["OtaskAPIError"]':
            i += 1
            continue
        if re.match(r'_\w+: Any = helpers\["_\w+"\]', stripped):
            i += 1
            continue
        if _is_helpers_wrapper_def(line):
            i += 2
            while i < len(lines) and lines[i].strip() == "":
                i += 1
            continue
        if stripped.startswith("def "):
            kept.append(line)
            i += 1
            while i < len(lines):
                if lines[i].startswith("    ") and not lines[i].startswith("        "):
                    break
                kept.append(lines[i])
                i += 1
            continue
        if stripped == "" and (not kept or kept[-1].strip() == ""):
            i += 1
            continue
        if "helpers[" in stripped:
            raise ValueError(f"Unrecognized helpers usage: {stripped!r}")
        kept.append(line)
        i += 1

    return body[:middle_start] + "".join(kept) + body[tools_start:]


def build_import_block(helpers: set[str]) -> list[str]:
    imports: list[str] = ["from ..context import ToolContext"]
    server_core: list[str] = sorted(h for h in helpers if h not in SPECIAL_IMPORTS and h not in RUNTIME_HELPERS)
    if server_core:
        imports.append("from ..server_core import (")
        imports.extend(f"    {name}," for name in server_core)
        imports.append(")")
    for key in sorted(SPECIAL_IMPORTS):
        if key in helpers:
            imports.append(SPECIAL_IMPORTS[key])
    return imports


def migrate_file(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    if "helpers[" not in text and "helpers: dict" not in text:
        return False

    register_match = re.search(r"def (register_\w+)\(", text)
    if not register_match:
        raise ValueError(f"No register_* in {path}")
    register_name = register_match.group(1)

    helpers_used = collect_helpers(text)
    text = strip_wrapper_block(text, register_name)
    text = re.sub(
        r"(\*, )helpers: dict\[str, Any\]",
        r"\1ctx: ToolContext",
        text,
        count=1,
    )
    text = text.replace("_config_factory()", "ctx.config_factory()")
    text = text.replace("_get_client(", "ctx.get_client(")

    import_lines = build_import_block(helpers_used)
    lines = text.splitlines(keepends=True)
    insert_at = 0
    paren_depth = 0
    saw_import = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(("import ", "from ")) or paren_depth > 0:
            saw_import = True
            paren_depth += line.count("(") - line.count(")")
            insert_at = idx + 1
            continue
        if saw_import and stripped == "":
            insert_at = idx + 1
            continue
        if saw_import:
            break
    new_import_block = "\n".join(import_lines) + "\n\n"
    if "from ..context import ToolContext" not in text:
        lines.insert(insert_at, new_import_block)
        text = "".join(lines)

    if re.search(r'helpers\[|helpers: dict\[str, Any\]', text):
        raise ValueError(f"Migration incomplete for {path}")

    path.write_text(text, encoding="utf-8")
    return True


def migrate_server_registrations() -> None:
    server_path = ROOT / "src" / "otask_mcp" / "server.py"
    text = server_path.read_text(encoding="utf-8")
    text = re.sub(
        r"register_(\w+)\(mcp, helpers=globals\(\)\)",
        r"register_\1(mcp, ctx=_TOOL_CTX)",
        text,
    )
    server_path.write_text(text, encoding="utf-8")


def fix_server_core_docstring() -> None:
    path = ROOT / "src" / "otask_mcp" / "server_core.py"
    text = path.read_text(encoding="utf-8")
    text = text.replace(
        "using the helpers=globals() service-locator pattern.",
        "via explicit imports instead of a service-locator dict.",
    )
    path.write_text(text, encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: _wp2_migrate_module.py <file.py> ... | --server")
        return 1
    if argv[1] == "--server":
        migrate_server_registrations()
        fix_server_core_docstring()
        print("Updated server.py registrations and server_core docstring")
        return 0
    for name in argv[1:]:
        path = TOOLS / name if not name.startswith("src") else ROOT / name
        if migrate_file(path):
            print(f"Migrated {path.name}")
        else:
            print(f"Skipped {path.name} (already migrated?)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
