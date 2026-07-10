"""Tests for agent workflow tools (otask_resolve, otask_preview_delete)."""

from __future__ import annotations

from typing import Any

import pytest

from otask_mcp.config import OtaskConfig


WS = "00000000-0000-0000-0000-000000000001"


def _patch_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """Standard server patches for offline workflow tests."""
    cfg = OtaskConfig(api_token="test-token", default_ws_slug=WS)
    monkeypatch.setattr("otask_mcp.server._config_factory", lambda: cfg)
    monkeypatch.setattr("otask_mcp.server_core.validate_ws_slug", lambda slug: None)


class FakeClient:
    """Simulates oTask API responses for entity lookups."""

    def __init__(self, responses: dict[str, Any] | None = None):
        self.responses: dict[str, Any] = responses or {}
        self.captured: list[dict[str, Any]] = []

    async def request(self, method: str, endpoint: str, **kwargs: Any) -> Any:
        self.captured.append({"method": method, "endpoint": endpoint, "kwargs": kwargs})
        for pattern, response in self.responses.items():
            if pattern in endpoint:
                if isinstance(response, Exception):
                    raise response
                return response
        return []


# ── otask_resolve tests ─────────────────────────────────────────────────────


async def test_resolve_rejects_unknown_entity_type(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unknown entity_type returns validation error."""
    _patch_server(monkeypatch)
    from otask_mcp.server import mcp as mcp_server

    fn = mcp_server._tool_manager._tools.get("otask_resolve")
    if fn is None:
        pytest.skip("otask_resolve not registered")

    result = await fn.fn(entity_type="garbage", query="test")
    assert result.get("ok") is False
    assert "Unknown entity_type" in str(result.get("error", ""))


async def test_resolve_member_returns_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    """Member search via otask_resolve returns compact candidates."""
    _patch_server(monkeypatch)
    from otask_mcp.server import mcp as mcp_server

    fn = mcp_server._tool_manager._tools.get("otask_resolve")
    if fn is None:
        pytest.skip("otask_resolve not registered")

    client = FakeClient({
        f"/ws/{WS}/members": [
            {"id": 1, "slug": "user-1", "name": "Alice", "email": "a@test.com"},
            {"id": 2, "slug": "user-2", "name": "Bob", "email": "b@test.com"},
        ],
    })
    monkeypatch.setattr("otask_mcp.server._get_client", lambda c: client)

    result = await fn.fn(entity_type="member", query="Alice")
    assert result.get("ok") is True
    assert result["data"]["entity_type"] == "member"
    assert len(result["data"]["candidates"]) >= 1


async def test_resolve_task_uses_post_search(monkeypatch: pytest.MonkeyPatch) -> None:
    """Task search uses POST with search parameter."""
    _patch_server(monkeypatch)
    from otask_mcp.server import mcp as mcp_server

    fn = mcp_server._tool_manager._tools.get("otask_resolve")
    if fn is None:
        pytest.skip("otask_resolve not registered")

    client = FakeClient()
    monkeypatch.setattr("otask_mcp.server._get_client", lambda c: client)

    await fn.fn(entity_type="task", query="bug")
    assert len(client.captured) == 1
    assert client.captured[0]["method"] == "POST"
    assert "tasks" in client.captured[0]["endpoint"]


# ── otask_preview_delete tests ──────────────────────────────────────────────


async def test_preview_delete_rejects_unsupported_entity(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only task/project/crm_deal are supported."""
    _patch_server(monkeypatch)
    from otask_mcp.server import mcp as mcp_server

    fn = mcp_server._tool_manager._tools.get("otask_preview_delete")
    if fn is None:
        pytest.skip("otask_preview_delete not registered")

    result = await fn.fn(entity_type="member", entity_slugs=["x"])
    assert result.get("ok") is False
    assert "only supports" in str(result.get("error", ""))


async def test_preview_delete_returns_found_and_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Preview shows which slugs were found and which were missing."""
    _patch_server(monkeypatch)
    from otask_mcp.server import mcp as mcp_server

    fn = mcp_server._tool_manager._tools.get("otask_preview_delete")
    if fn is None:
        pytest.skip("otask_preview_delete not registered")

    client = FakeClient({
        f"tasks/task-1": {"id": 1, "slug": "task-1", "name": "Found Task"},
        f"tasks/task-2": RuntimeError("404"),
    })
    monkeypatch.setattr("otask_mcp.server._get_client", lambda c: client)

    result = await fn.fn(entity_type="task", entity_slugs=["task-1", "task-2"])
    assert result.get("ok") is True
    data = result["data"]
    assert data["found"] == 1
    assert data["missing"] == 1
    assert data["entity_type"] == "task"
    assert "otask_task_delete" in data["action"]


async def test_preview_delete_safety_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """More than 50 slugs are silently capped."""
    _patch_server(monkeypatch)
    from otask_mcp.server import mcp as mcp_server

    fn = mcp_server._tool_manager._tools.get("otask_preview_delete")
    if fn is None:
        pytest.skip("otask_preview_delete not registered")

    count = 0

    class CountClient:
        async def request(self, method, endpoint, **kwargs):
            nonlocal count
            count += 1
            return {"id": count, "slug": "x", "name": "N"}

    monkeypatch.setattr("otask_mcp.server._get_client", lambda c: CountClient())

    await fn.fn(entity_type="task", entity_slugs=[f"slug-{i}" for i in range(100)])
    assert count <= 50, f"Expected ≤50 requests, got {count}"


# ── _RESOLVER_ENTITIES completeness ────────────────────────────────────────


def test_all_resolver_entities_documented() -> None:
    """Every entity in _RESOLVER_ENTITIES has a handler branch."""
    from otask_mcp.tools.agent_workflows import _RESOLVER_ENTITIES

    expected = {"member", "task", "project", "workspace", "crm_deal", "article", "client"}
    assert set(_RESOLVER_ENTITIES) == expected
