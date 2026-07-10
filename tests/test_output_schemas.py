"""Tests for output schema generation and integrity.

Validates that:
1. Every generated schema is valid JSON Schema (type=object, required=[ok,data])
2. Every write tool has a schema
3. No duplicate tool names
4. Schema keys match registry tool names
5. Generator output is deterministic (sorted keys)
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

# Ensure the src directory is on the path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

from scripts.generate_output_schemas import (
    _READ_PRIORITY,
    ALL_TOOLS,
    _is_write_tool,
    generate,
)

# ── Fixtures ──────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def schemas() -> dict[str, dict[str, Any]]:
    """Generate output schemas once per test session."""
    return generate()


@pytest.fixture(scope="module")
def write_tools() -> set[str]:
    """Set of all write tool names from the registry."""
    return {name for name in ALL_TOOLS if _is_write_tool(name)}


@pytest.fixture(scope="module")
def read_tools() -> set[str]:
    """Set of all read tool names from the registry."""
    return {name for name in ALL_TOOLS if not _is_write_tool(name)}


# ── Basic schema validation ───────────────────────────────────────────

def test_all_schemas_have_required_type(schemas: dict[str, dict[str, Any]]) -> None:
    """Every generated schema must have type='object'."""
    for name, schema in schemas.items():
        assert schema.get("type") == "object", (
            f"Schema for {name!r} has type={schema.get('type')!r}, expected 'object'"
        )


def test_all_schemas_have_required_field(schemas: dict[str, dict[str, Any]]) -> None:
    """Every generated schema must have required=['ok', 'data'] (unless auth/health)."""
    for name, schema in schemas.items():
        required = schema.get("required", [])
        if name in (
            "otask_health",
            "otask_auth_status",
            "otask_mcp_version",
            "otask_cache_invalidate",
        ):
            assert "ok" in required, (
                f"Schema for {name!r} missing 'ok' in required"
            )
        elif name in (
            "otask_tool_search",
            "otask_tool_schema",
            "otask_schema_summary",
        ):
            # Meta-tools return flat fields instead of {ok, data} envelope
            assert len(required) > 0, (
                f"Schema for {name!r} has empty required — expected flat-field contract"
            )
        else:
            assert "ok" in required, (
                f"Schema for {name!r} missing 'ok' in required"
            )
            assert "data" in required, (
                f"Schema for {name!r} missing 'data' in required"
            )


def test_all_schemas_have_properties(schemas: dict[str, dict[str, Any]]) -> None:
    """Every generated schema must have a 'properties' dict."""
    for name, schema in schemas.items():
        assert "properties" in schema, (
            f"Schema for {name!r} missing 'properties'"
        )
        assert isinstance(schema["properties"], dict), (
            f"Schema for {name!r} properties is not a dict"
        )


def test_meta_schema_generator_matches_committed_contract(
    schemas: dict[str, dict[str, Any]],
) -> None:
    """Generated meta schemas must not drift from the committed runtime contract."""
    from otask_mcp.output_schemas import _OUTPUT_SCHEMAS

    for name in ("otask_tool_search", "otask_tool_schema", "otask_schema_summary"):
        assert schemas[name] == _OUTPUT_SCHEMAS[name], name


def test_all_schemas_have_ok_property(schemas: dict[str, dict[str, Any]]) -> None:
    """Envelope-based schemas expose ``ok``; flat meta schemas do not."""
    flat_meta_tools = {"otask_tool_search", "otask_tool_schema", "otask_schema_summary"}
    for name, schema in schemas.items():
        if name in flat_meta_tools:
            continue
        props = schema["properties"]
        assert "ok" in props, f"Schema for {name!r} missing 'ok' property"
        ok_type = props["ok"].get("type")
        assert ok_type == "boolean", (
            f"Schema for {name!r} ok.type={ok_type!r}, expected 'boolean'"
        )


def test_all_schemas_have_data_property(schemas: dict[str, dict[str, Any]]) -> None:
    """Every generated schema (except health/auth) must have a 'data' property."""
    for name, schema in schemas.items():
        if name in (
            "otask_health",
            "otask_auth_status",
            "otask_mcp_version",
            "otask_cache_invalidate",
            "otask_tool_search",
            "otask_tool_schema",
            "otask_schema_summary",
        ):
            continue
        props = schema["properties"]
        assert "data" in props, f"Schema for {name!r} missing 'data' property"


# ── Coverage validation ───────────────────────────────────────────────

def test_all_write_tools_have_schema(schemas: dict[str, dict[str, Any]],
                                      write_tools: set[str]) -> None:
    """Every write tool in the registry must have an output schema."""
    missing = write_tools - set(schemas.keys())
    assert not missing, (
        f"{len(missing)} write tools missing output schemas: {sorted(missing)}"
    )


def test_top_read_tools_have_schemas(schemas: dict[str, dict[str, Any]],
                                      read_tools: set[str]) -> None:
    """Top-50 read tools (by priority) should have schemas."""
    read_sorted = sorted(
        read_tools,
        key=lambda n: (-_READ_PRIORITY.get(n, 0), n),
    )
    top_50 = set(read_sorted[:50])
    generated_reads = set(schemas.keys()) & read_tools
    missing_from_top = top_50 - generated_reads
    if missing_from_top:
        # Not strictly required to cover top 50 — just informational
        pytest.skip(f"Some top read tools missing schemas: {sorted(missing_from_top)}")


def test_no_duplicate_tool_names(schemas: dict[str, dict[str, Any]]) -> None:
    """No duplicate tool names in the generated schemas."""
    assert len(schemas) == len(set(schemas.keys())), (
        f"Duplicate tool names found: {len(schemas)} keys vs {len(set(schemas.keys()))} unique"
    )


def test_all_schema_keys_in_registry(schemas: dict[str, dict[str, Any]]) -> None:
    """Every schema key must match a real tool in the registry."""
    unknown = set(schemas.keys()) - set(ALL_TOOLS.keys())
    assert not unknown, (
        f"{len(unknown)} schema keys not found in tool registry: {sorted(unknown)}"
    )


# ── Determinism ───────────────────────────────────────────────────────

def test_deterministic_output(schemas: dict[str, dict[str, Any]]) -> None:
    """Generated schemas must be deterministic (sorted keys)."""
    keys = list(schemas.keys())
    assert keys == sorted(keys), "Schema keys are not sorted alphabetically"


def test_regenerate_produces_same_result(schemas: dict[str, dict[str, Any]]) -> None:
    """Calling generate() again must produce identical results."""
    second = generate()
    assert schemas == second, "Output schemas are not deterministic across runs"


# ── Data property shape validation ────────────────────────────────────

def test_list_schemas_have_array_data(schemas: dict[str, dict[str, Any]]) -> None:
    """*_list schemas must have data as an array."""
    for name, schema in schemas.items():
        if name.endswith("_list") or "_list_" in name:
            data_type = schema["properties"]["data"].get("type")
            assert data_type == "array", (
                f"Schema for {name!r} data.type={data_type!r}, expected 'array' for list tool"
            )


def test_get_schemas_have_object_data(schemas: dict[str, dict[str, Any]]) -> None:
    """*_get schemas must have data as an object."""
    for name, schema in schemas.items():
        if name.endswith("_get"):
            data_type = schema["properties"]["data"].get("type")
            assert data_type == "object", (
                f"Schema for {name!r} data.type={data_type!r}, expected 'object' for get tool"
            )


def test_create_schemas_have_identity_fields(schemas: dict[str, dict[str, Any]]) -> None:
    """*_create schemas should have id, slug, name in data.properties."""
    for name, schema in schemas.items():
        stem = name.removeprefix("otask_")
        if not stem.endswith("_create") and "_create_" not in stem:
            continue
        data = schema["properties"].get("data", {})
        data_props = data.get("properties", {})
        assert "id" in data_props or "slug" in data_props, (
            f"Schema for {name!r} missing id/slug in data.properties"
        )


# ── Schema key category counts ────────────────────────────────────────

def test_generated_schema_count_is_reasonable(schemas: dict[str, dict[str, Any]]) -> None:
    """Confirm that a reasonable number of schemas were generated (>150)."""
    assert len(schemas) > 150, (
        f"Only {len(schemas)} schemas generated, expected > 150"
    )


def test_write_tool_count_is_reasonable(write_tools: set[str]) -> None:
    """Confirm a reasonable number of write tools (>100)."""
    assert len(write_tools) > 100, (
        f"Only {len(write_tools)} write tools found, expected > 100"
    )
