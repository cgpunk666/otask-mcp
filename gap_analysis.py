#!/usr/bin/env python3
"""Cross-reference oTask API docs catalog against MCP tool implementations."""

import json
import re
import sys

# ── 1. Load the API docs catalog ──────────────────────────────────────────────
with open("/home/clawd/workspace/otask-mcp/src/otask_mcp/otask_endpoints.json") as f:
    catalog = json.load(f)

# ── 2. Load the MCP tool endpoint map ─────────────────────────────────────────
# Parse endpoint_routes.py to extract the TOOL_ENDPOINT_MAP
with open("/home/clawd/workspace/otask-mcp/src/otask_mcp/utils/endpoint_routes.py") as f:
    routes_py = f.read()

# Extract all tool entries using regex
tool_pattern = re.compile(
    r'"([^"]+)":\s*\(\s*"(GET|POST|PUT|PATCH|DELETE)"\s*,\s*"([^"]+)"\s*\)'
)
mcp_tools = {}
for m in tool_pattern.finditer(routes_py):
    tool_name = m.group(1)
    method = m.group(2)
    endpoint = m.group(3)
    mcp_tools[tool_name] = {"method": method, "endpoint": endpoint}

print(f"API catalog endpoints:  {len(catalog)}")
print(f"MCP tool mappings:      {len(mcp_tools)}")
print()

# ── 3. Build lookup keys for comparison ───────────────────────────────────────
# Normalize paths: strip /api/v1 prefix for comparison, replace {param} patterns
def normalize_path(path):
    """Normalize an API path for comparison."""
    # Strip /api/v1 prefix
    p = path
    if p.startswith("/api/v1"):
        p = p[7:]  # Keep leading /
    # Remove query params
    p = p.split("?")[0]
    return p

def path_key(path):
    """Create a comparison key: method + normalized path."""
    return normalize_path(path)

# Build lookup: (method, normalized_path) -> catalog entry
catalog_by_key = {}
for entry in catalog:
    method = entry["method"]
    path = normalize_path(entry["path"])
    catalog_by_key[(method, path)] = entry

# Build reverse: for MCP tools
mcp_by_endpoint = {}
for tool_name, info in mcp_tools.items():
    method = info["method"]
    path = normalize_path(info["endpoint"])
    mcp_by_endpoint[(method, path)] = tool_name

# ── 4. Analyze categories ─────────────────────────────────────────────────────
sections = {}
for entry in catalog:
    section = entry["section"]
    if section not in sections:
        sections[section] = []
    sections[section].append(entry)

print("=" * 80)
print("SECTION OVERVIEW")
print("=" * 80)
for section, entries in sorted(sections.items()):
    covered = 0
    for e in entries:
        k = (e["method"], normalize_path(e["path"]))
        if k in mcp_by_endpoint:
            covered += 1
    pct = covered / len(entries) * 100 if entries else 0
    print(f"  {section:20s}  {len(entries):3d} endpoints  {covered:3d} covered ({pct:4.0f}%)")

print()
print("=" * 80)
print("ENDPOINTS IN API DOCS BUT NOT IN MCP (by section)")
print("=" * 80)
print()

missing_total = 0
for section in sorted(sections.keys()):
    missing_in_section = []
    for entry in sections[section]:
        k = (entry["method"], normalize_path(entry["path"]))
        if k not in mcp_by_endpoint:
            # Also check if any MCP tool hits the same path with a different method
            same_path_different_method = [
                (m, t) for (m, t) in mcp_by_endpoint.items()
                if normalize_path(t[1] if isinstance(t, tuple) else "") == normalize_path(entry["path"])
            ] if False else []

            # Check if same path with different method exists
            alt_methods = {}
            for (m2, p2), tname in mcp_by_endpoint.items():
                if p2 == normalize_path(entry["path"]) and m2 != entry["method"]:
                    alt_methods[m2] = tname

            missing_in_section.append({
                "entry": entry,
                "alt_methods": alt_methods
            })

    if missing_in_section:
        missing_total += len(missing_in_section)
        print(f"\n── {section} ──")
        for m in missing_in_section:
            e = m["entry"]
            alt = m["alt_methods"]
            alt_info = ""
            if alt:
                alt_info = f"  [MCP uses: {', '.join(f'{m2}→{t}' for m2, t in alt.items())}]"
            print(f"  {e['method']:7s} {e['path']:65s}  {e['title']}{alt_info}")

print(f"\nTotal missing: {missing_total}")
print()

# ── 5. Check for method mismatches ────────────────────────────────────────────
print("=" * 80)
print("HTTP METHOD MISMATCHES (catalog says X, MCP uses Y on same path)")
print("=" * 80)
print()

mismatches = []
for entry in catalog:
    cat_method = entry["method"]
    cat_path = normalize_path(entry["path"])
    
    # Find MCP tools that hit the same path but with different method
    for (mcp_method, mcp_path), tool_name in mcp_by_endpoint.items():
        if mcp_path == cat_path and mcp_method != cat_method:
            mismatches.append({
                "path": entry["path"],
                "catalog_method": cat_method,
                "mcp_method": mcp_method,
                "mcp_tool": tool_name,
                "title": entry["title"]
            })

for m in mismatches:
    print(f"  PATH: {m['path']}")
    print(f"    Catalog: {m['catalog_method']}  |  MCP ({m['mcp_tool']}): {m['mcp_method']}")
    print(f"    Title: {m['title']}")
    print()

if not mismatches:
    print("  (None found via exact path matching)")
print()

# ── 6. MCP tools with wrong endpoint paths ────────────────────────────────────
print("=" * 80)
print("MCP TOOLS REFERENCING NON-STANDARD/INCORRECT PATHS")
print("=" * 80)
print()

# Check each MCP endpoint against what the catalog expects
standard_endpoints = set()
for entry in catalog:
    standard_endpoints.add((entry["method"], normalize_path(entry["path"])))

for tool_name, info in sorted(mcp_tools.items()):
    mcp_key = (info["method"], normalize_path(info["endpoint"]))
    if mcp_key not in standard_endpoints:
        # Check if similar path exists
        path = normalize_path(info["endpoint"])
        matching_paths = [
            (m, p) for (m, p) in standard_endpoints 
            if p == path
        ]
        if matching_paths:
            print(f"  {tool_name:45s} {info['method']:7s} {info['endpoint']}")
            for m, p in matching_paths:
                print(f"    Standard method: {m}")
        else:
            print(f"  {tool_name:45s} {info['method']:7s} {info['endpoint']}  [NO MATCH IN CATALOG]")

print()

# ── 7. MCP-specific tools not in catalog ────────────────────────────────────
print("=" * 80)
print("MCP TOOLS WITH NO CORRESPONDING API DOC ENTRY")
print("=" * 80)
print()

for tool_name, info in sorted(mcp_tools.items()):
    # Check if this endpoint is in the catalog
    path = normalize_path(info["endpoint"])
    found = False
    for entry in catalog:
        if normalize_path(entry["path"]) == path:
            found = True
            break
    if not found:
        print(f"  {tool_name:45s} {info['method']:7s} {info['endpoint']}")

print()
print("=" * 80)
print("SUMMARY OF KEY GAPS BY API DOMAIN")
print("=" * 80)
print()

# Tasks section - detailed
for section in ["Задачи", "Проекты", "Финансы", "CRM", "Клиенты", "Хранилище", "Команда", "Пользователь", "База знаний", "Отчеты"]:
    if section in sections:
        covered = 0
        all_count = len(sections[section])
        missing_list = []
        for entry in sections[section]:
            k = (entry["method"], normalize_path(entry["path"]))
            if k in mcp_by_endpoint:
                covered += 1
            else:
                missing_list.append(f"    {entry['method']:7s} {entry['path']}  ({entry['title']})")
        
        pct = covered / all_count * 100
        print(f"\n{'='*60}")
        print(f"  {section} ({all_count} total, {covered} covered = {pct:.0f}%)")
        print(f"{'='*60}")
        if missing_list:
            print(f"  MISSING ({len(missing_list)}):")
            for item in missing_list:
                print(f"  {item}")
        else:
            print("  ✓ All endpoints covered")
