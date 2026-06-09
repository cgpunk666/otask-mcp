"""Schema discovery for tools hidden by the meta profile."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server


@pytest.fixture()
def meta_profile_view(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Expose only meta-profile tools while keeping the full registry snapshot."""

    full_tools = dict(server.mcp._tool_manager._tools)
    monkeypatch.setattr(server, "_FULL_TOOL_REGISTRY", full_tools, raising=False)

    meta_names = server._resolve_tool_profile_selection(
        available_tool_names=set(full_tools),
        profile_name="meta",
    )
    exposed_tools = {name: full_tools[name] for name in meta_names}
    monkeypatch.setattr(server.mcp._tool_manager, "_tools", exposed_tools)

    return {"full_tools": full_tools, "exposed_tools": exposed_tools}


async def test_tool_schema_returns_hidden_tool_from_full_registry(meta_profile_view: dict[str, Any]) -> None:
    hidden_tool = "otask_tasks_list"
    assert hidden_tool not in meta_profile_view["exposed_tools"]
    assert hidden_tool in meta_profile_view["full_tools"]

    result = await server.otask_tool_schema(tool_name=hidden_tool)

    assert result.get("ok", True) is not False
    assert result["tool_name"] == hidden_tool
    assert result["exposed"] is False
    assert isinstance(result.get("parameters"), dict)
    assert result.get("invoke_via") == "otask_call"
    assert "schema_hint" in result


async def test_schema_summary_returns_hidden_tool_from_full_registry(meta_profile_view: dict[str, Any]) -> None:
    hidden_tool = "otask_payment_create"
    assert hidden_tool not in meta_profile_view["exposed_tools"]
    assert hidden_tool in meta_profile_view["full_tools"]

    result = await server.otask_schema_summary(tool_name=hidden_tool)

    assert result.get("ok", True) is not False
    assert result["tool_name"] == hidden_tool
    assert result["exposed"] is False
    assert result["invoke_via"] == "otask_call"
    assert "summary" in result
    assert isinstance(result.get("required_params"), list)


async def test_tool_search_hidden_tool_includes_schema_path(meta_profile_view: dict[str, Any]) -> None:
    del meta_profile_view

    result = await server.otask_tool_search(query="otask_tasks_list")

    hidden = [row for row in result["tools"] if row["name"] == "otask_tasks_list"]
    assert hidden
    assert hidden[0]["exposed"] is False
    assert hidden[0]["schema_via"] == "otask_tool_schema"
    assert "otask_call" in hidden[0]["hidden_hint"]


async def test_schema_discovery_unknown_tool_still_errors(meta_profile_view: dict[str, Any]) -> None:
    del meta_profile_view  # fixture ensures meta view is active

    result = await server.otask_tool_schema(tool_name="otask_totally_unknown_xyz")

    assert result["ok"] is False
    assert "not found" in result["error"].lower()
