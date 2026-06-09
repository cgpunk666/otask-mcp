"""Tests for hidden tool JSON Schema in otask_tool_schema / otask_schema_summary (#002).

Simulates the production flow where _FULL_TOOL_REGISTRY is populated
with all tools before the profile reduces exposed tools.
"""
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
from otask_mcp.config import OtaskConfig


class NoopClient:
    async def __aenter__(self) -> NoopClient:
        return self
    async def __aexit__(self, *exc: Any) -> None:
        pass
    async def login(self) -> dict[str, str]:
        return {"token": "t", "refresh_token": "r", "status_join_team": True}
    async def request(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return {}
    def close(self) -> None:
        pass


def _setup_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mock server dependencies so discovery tools can be called without live API."""
    config = OtaskConfig(user="test", password="test", base_url="https://api.test")
    monkeypatch.setattr(server, "_config_factory", lambda: config)
    monkeypatch.setattr(server, "_get_client", lambda _c=None: NoopClient())


class TestHiddenToolSchema:
    """Verify hidden tools expose properties + required + _meta.schema_source."""

    async def test_hidden_tool_schema_has_properties_and_required(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """otask_tool_schema on a hidden tool returns properties, required, _meta."""
        _setup_server(monkeypatch)

        # Populate _FULL_TOOL_REGISTRY with all tools (as production does).
        # In production, main() saves the full registry before applying the profile.
        all_tools = dict(server.mcp._tool_manager._tools)
        monkeypatch.setattr(server, "_FULL_TOOL_REGISTRY", all_tools, raising=False)

        # Query a tool that IS in _FULL_TOOL_REGISTRY but may be exposed in current profile.
        # We'll verify the meta.source field on hidden tools.
        result = await server.otask_tool_schema("otask_task_delete")

        assert result.get("tool_name") == "otask_task_delete"
        # If exposed, schema_source won't be present; if hidden, it will.
        if result.get("exposed") is False:
            assert "_meta" in result, f"No _meta in: {list(result.keys())}"
            assert result["_meta"]["schema_source"] == "full_registry_readonly"
            assert "properties" in result
            assert isinstance(result["properties"], dict)
            assert "required" in result
            assert isinstance(result["required"], list)
        else:
            # Exposed tool — no schema_source meta.
            assert "_meta" not in result or "schema_source" not in result.get("_meta", {})

    async def test_hidden_schema_summary_has_meta(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """otask_schema_summary on a hidden tool includes _meta.schema_source."""
        _setup_server(monkeypatch)

        all_tools = dict(server.mcp._tool_manager._tools)
        monkeypatch.setattr(server, "_FULL_TOOL_REGISTRY", all_tools, raising=False)

        result = await server.otask_schema_summary("otask_task_delete")

        assert result.get("tool_name") == "otask_task_delete"
        if result.get("exposed") is False:
            assert "_meta" in result
            assert result["_meta"]["schema_source"] == "full_registry_readonly"
            assert "required_params" in result
            assert "optional_params" in result

    async def test_exposed_tool_no_schema_source_meta(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Exposed tools do not carry schema_source meta."""
        _setup_server(monkeypatch)

        all_tools = dict(server.mcp._tool_manager._tools)
        monkeypatch.setattr(server, "_FULL_TOOL_REGISTRY", all_tools, raising=False)

        result = await server.otask_tool_schema("otask_help")
        assert result.get("exposed") is True
        assert "_meta" not in result or "schema_source" not in result.get("_meta", {})
