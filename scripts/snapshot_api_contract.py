#!/usr/bin/env python3
"""Deterministic, versioned API contract catalog snapshot + offline check.

Derives solely from existing source artifacts — ``otask_endpoints.json``
and ``TOOL_ENDPOINT_MAP`` in ``otask_mcp.utils.endpoint_routes``.  No live
API calls, no timestamps inside the committed snapshot, no runtime source
mutation.

Modes
-----
generate (default)
    Write the snapshot to ``docs/contracts/api-catalog-v1.json`` (or an
    explicit ``--output`` path) and print a brief summary to stdout.

--check
    Regenerate the snapshot in memory and compare it byte-for-byte with the
    committed file.  Prints a readable diff on mismatch and exits with
    code 1.  Exits 0 when the snapshot is up to date.

Usage
-----
    python scripts/snapshot_api_contract.py                          # generate baseline
    python scripts/snapshot_api_contract.py --check                   # compare with baseline
    python scripts/snapshot_api_contract.py --output artifacts/api.json  # artifact
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from difflib import unified_diff
from pathlib import Path
from typing import Any

# ── Paths ──────────────────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

# Ensure src/ is on sys.path so the tool map import works
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

CATALOG_PATH = SRC / "otask_mcp" / "otask_endpoints.json"
SNAPSHOT_PATH = ROOT / "docs" / "contracts" / "api-catalog-v1.json"

SNAPSHOT_VERSION = "1"
SNAPSHOT_SCHEMA = "https://raw.githubusercontent.com/nousresearch/otask-mcp/main/docs/contracts/api-catalog-v1.schema.json"


# ── Helpers ────────────────────────────────────────────────────────────────────


def _normalise_path(path: str) -> str:
    """Replace ``{param}`` placeholders with a sentinel for matching.

    Both the catalog and tool-map use ``str.format``-style curly-brace
    placeholders (``{ws_slug}``, ``{project_slug}``, …).  This normaliser
    replaces them all with ``{?}`` so two paths with different parameter
    names but the same structure compare equal.
    """
    return re.sub(r"\{[^}]+\}", "{?}", path)


def _load_catalog() -> list[dict[str, Any]]:
    """Load endpoint catalog from JSON."""
    raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict)]


def _load_tool_map() -> dict[str, tuple[str, str]]:
    """Import TOOL_ENDPOINT_MAP from the runtime source."""
    from otask_mcp.utils.endpoint_routes import TOOL_ENDPOINT_MAP  # type: ignore[import-untyped]

    return dict(TOOL_ENDPOINT_MAP)


def _build_snapshot() -> dict[str, Any]:
    """Build the canonical snapshot dict (deterministic, no timestamps)."""
    catalog = _load_catalog()
    tool_map = _load_tool_map()

    # ── Sorted catalog entries ──────────────────────────────────────────
    catalog_endpoints: list[dict[str, str]] = []
    for entry in sorted(catalog, key=lambda e: (e.get("method", ""), e.get("path", ""))):
        catalog_endpoints.append(
            {
                "method": str(entry.get("method", "")),
                "path": str(entry.get("path", "")),
                "title": str(entry.get("title", "")),
                "section": str(entry.get("section", "")),
            }
        )

    # ── Sorted tool-map entries ─────────────────────────────────────────
    tool_map_entries: list[dict[str, str]] = []
    for tool_name in sorted(tool_map):
        method, path = tool_map[tool_name]
        tool_map_entries.append({"tool": tool_name, "method": method, "path": path})

    # ── Cross-reference: catalog → tools ────────────────────────────────
    # Build a lookup keyed by (method, normalised_path) → list of tool names
    tool_lookup: dict[tuple[str, str], list[str]] = {}
    for tool_name, (method, path) in tool_map.items():
        key = (method, _normalise_path(path))
        tool_lookup.setdefault(key, []).append(tool_name)

    cross_references: list[dict[str, Any]] = []
    for entry in catalog_endpoints:
        method = entry["method"]
        path = entry["path"]
        key = (method, _normalise_path(path))
        matched_tools = sorted(tool_lookup.get(key, []))
        cross_references.append(
            {
                "method": method,
                "path": path,
                "title": entry["title"],
                "section": entry["section"],
                "matched_tools": matched_tools,
            }
        )

    # ── Unmapped catalog endpoints (no tool) ────────────────────────────
    unmapped = [ref for ref in cross_references if not ref["matched_tools"]]

    # ── Tool-map entries without a catalog match ────────────────────────
    catalog_keys = {
        (e["method"], _normalise_path(e["path"])) for e in catalog_endpoints
    }
    unmapped_from_catalog: list[dict[str, str]] = []
    for entry in tool_map_entries:
        key = (entry["method"], _normalise_path(entry["path"]))
        if key not in catalog_keys:
            unmapped_from_catalog.append(entry)

    # ── Assemble snapshot ───────────────────────────────────────────────
    return {
        "version": SNAPSHOT_VERSION,
        "schema": SNAPSHOT_SCHEMA,
        "counts": {
            "catalog_endpoints": len(catalog_endpoints),
            "tool_map_entries": len(tool_map_entries),
            "catalog_with_tool_match": len(cross_references) - len(unmapped),
            "catalog_unmapped": len(unmapped),
            "tool_map_unmatched_in_catalog": len(unmapped_from_catalog),
        },
        "catalog_endpoints": catalog_endpoints,
        "tool_map_entries": tool_map_entries,
        "cross_references": cross_references,
        "unmapped_catalog_endpoints": unmapped,
        "unmatched_tool_map_entries": unmapped_from_catalog,
    }


# ── CLI ────────────────────────────────────────────────────────────────────────


def _generate(output_path: Path | None = None) -> int:
    """Generate a snapshot to the committed baseline or an explicit output path."""
    snapshot = _build_snapshot()
    target_path = output_path or SNAPSHOT_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(
        json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    c = snapshot["counts"]
    print(f"✅  API contract snapshot written → {target_path}")
    print(f"    Catalog endpoints: {c['catalog_endpoints']}")
    print(f"    Tool-map entries:  {c['tool_map_entries']}")
    print(f"    Cross-references:  {c['catalog_with_tool_match']} matched, "
          f"{c['catalog_unmapped']} unmapped, "
          f"{c['tool_map_unmatched_in_catalog']} tools unmatched in catalog")
    return 0


def _check() -> int:
    """Regenerate snapshot and compare with committed file."""
    if not SNAPSHOT_PATH.is_file():
        print(f"❌  No committed snapshot at {SNAPSHOT_PATH}", file=sys.stderr)
        print("    Run `python scripts/snapshot_api_contract.py` to generate it.",
              file=sys.stderr)
        return 1

    fresh = _build_snapshot()
    fresh_json = json.dumps(fresh, indent=2, ensure_ascii=False) + "\n"
    committed = SNAPSHOT_PATH.read_text(encoding="utf-8")

    if fresh_json == committed:
        c = fresh["counts"]
        print(f"✅  Snapshot is up to date ({SNAPSHOT_PATH})")
        print(f"    Catalog: {c['catalog_endpoints']}, "
              f"Tool-map: {c['tool_map_entries']}, "
              f"Matched: {c['catalog_with_tool_match']}")
        return 0

    # ── Diff ──────────────────────────────────────────────────────────
    fresh_lines = fresh_json.splitlines(keepends=True)
    committed_lines = committed.splitlines(keepends=True)

    print("❌  Snapshot drift detected!", file=sys.stderr)
    print("", file=sys.stderr)

    diff_lines = list(
        unified_diff(
            committed_lines,
            fresh_lines,
            fromfile=str(SNAPSHOT_PATH),
            tofile="<regenerated>",
            lineterm="",
        )
    )
    # Print up to 60 diff lines to avoid flooding
    max_diff = 60
    for i, line in enumerate(diff_lines):
        if i >= max_diff:
            print(f"    … ({len(diff_lines) - max_diff} more lines)", file=sys.stderr)
            break
        print(line, file=sys.stderr)

    # Also print a structured summary
    committed_data = json.loads(committed)
    cc = committed_data.get("counts", {})
    fc = fresh["counts"]
    changes: list[str] = []
    for key in sorted(set(cc.keys()) | set(fc.keys())):
        old = cc.get(key, "?")
        new = fc.get(key, "?")
        if old != new:
            changes.append(f"    {key}: {old} → {new}")
    if changes:
        print("", file=sys.stderr)
        print("  Count changes:", file=sys.stderr)
        for ch in changes:
            print(ch, file=sys.stderr)

    return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="API Contract Snapshot — generate or check",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Regenerate and compare with committed snapshot (exit 1 on drift)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Write a generated snapshot to this path instead of the committed baseline",
    )
    args = parser.parse_args()

    if args.check:
        if args.output is not None:
            parser.error("--check cannot be combined with --output")
        return _check()
    return _generate(args.output)


if __name__ == "__main__":
    sys.exit(main())
