"""Test that meta-tool runtime returns match declared output schemas.

Validates contract consistency: the actual dict returned by each
meta-tool function must satisfy its declared JSON Schema from
output_schemas.py. This is NOT a direct Python-shape check — it is a
proper schema validation using jsonschema, ensuring that the runtime's
returned mapping is contract-consistent with the tool's declared
outputSchema.

RED phase (current): schemas require {ok, data} but runtime returns flat
fields → validation fails.
GREEN phase (after fix): schemas declare the flat fields actually returned
→ validation passes.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp.output_schemas import _OUTPUT_SCHEMAS

# ── Tools under test ─────────────────────────────────────────────────────────

_META_TOOLS: list[dict[str, Any]] = [
    {
        "name": "otask_tool_search",
        "call_args": {"query": "task"},
        "description": "searches tool inventory",
    },
    {
        "name": "otask_tool_schema",
        "call_args": {"tool_name": "otask_task_create"},
        "description": "returns tool input schema",
    },
    {
        "name": "otask_schema_summary",
        "call_args": {"tool_name": "otask_task_create"},
        "description": "returns tool summary",
    },
]

# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def _server():
    """Import the server module once per module so tools are registered."""
    # Ensure meta profile is set so we can safely call meta-tools
    os.environ.setdefault("OTASK_TOOL_PROFILE", "meta")
    from otask_mcp import server

    # Snapshot full registry before any profile filtering
    server._FULL_TOOL_REGISTRY = dict(server.mcp._tool_manager._tools)
    return server


@pytest.fixture(autouse=True)
def _apply_profile(_server):
    """Apply meta profile before each test."""
    _server.apply_tool_profile(_server.mcp, profile_name="meta")
    yield
    # Restore full registry after test
    for name, tool in _server._FULL_TOOL_REGISTRY.items():
        if name not in _server.mcp._tool_manager._tools:
            _server.mcp._tool_manager._tools[name] = tool


# ═══════════════════════════════════════════════════════════════════════════════
# RED phase: validates that current schemas mismatch runtime returns
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.parametrize(
    "tool_info",
    _META_TOOLS,
    ids=[t["name"] for t in _META_TOOLS],
)
async def test_meta_tool_schema_contract(tool_info: dict[str, Any], _server) -> None:
    """Validate runtime return against declared output schema.

    Uses jsonschema.validate() — a proper schema validation, not just a
    Python-shape equality check. This validates the full contract: type
    constraints, required fields, nested structure, etc.
    """
    tool_name = tool_info["name"]
    call_args = tool_info["call_args"]

    # Get the declared schema
    schema = _OUTPUT_SCHEMAS.get(tool_name)
    assert schema is not None, f"No output schema declared for {tool_name}"

    # Call the runtime function
    func = getattr(_server, tool_name, None)
    assert func is not None, (
        f"Runtime function {tool_name} not found on server module"
    )

    result = await func(**call_args)

    # Validate against schema — this is the contract assertion
    try:
        jsonschema.validate(instance=result, schema=schema)
    except jsonschema.ValidationError as e:
        pytest.fail(
            f"Runtime return for {tool_name} does not satisfy declared schema.\n"
            f"  Schema required: {schema.get('required', [])}\n"
            f"  Runtime keys: {list(result.keys())}\n"
            f"  jsonschema error: {e.message}"
        )


@pytest.mark.parametrize("tool_name", ("otask_tool_schema", "otask_schema_summary"))
async def test_meta_tool_error_contract(tool_name: str, _server) -> None:
    """Unknown-tool error responses must validate against the declared schema too."""
    schema = _OUTPUT_SCHEMAS[tool_name]
    result = await getattr(_server, tool_name)(tool_name="otask_not_registered")
    assert result["ok"] is False
    jsonschema.validate(instance=result, schema=schema)
