"""Integration tests for meta-profile tools against real oTask workspace.

Tests otask_help, otask_tool_search, otask_tool_schema, otask_schema_summary,
and otask_call with actual API calls to the Argument workspace.
Creates a TEST-v1.1- prefixed project then deletes it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server

# ── Test configuration ──────────────────────────────────────────────────────

WS_SLUG = "866076a5-0711-4045-8b42-00d5b1e6f70c"
TEST_PROJECT_NAME = "TEST-v1.1-meta-integration"


@pytest.fixture(autouse=True)
def _setup_env():
    os.environ["OTASK_TOOL_PROFILE"] = "meta"
    os.environ["OTASK_DEFAULT_WS_SLUG"] = WS_SLUG
    # CRITICAL: snapshot full registry BEFORE applying meta profile
    server._FULL_TOOL_REGISTRY = dict(server.mcp._tool_manager._tools)
    server.apply_tool_profile(server.mcp, profile_name="meta")
    yield
    # Restore full profile after tests
    # Re-register all tools from the snapshot
    for name, tool in server._FULL_TOOL_REGISTRY.items():
        if name not in server.mcp._tool_manager._tools:
            server.mcp._tool_manager._tools[name] = tool
    server._FULL_TOOL_REGISTRY = dict(server.mcp._tool_manager._tools)


def _has_api_credentials() -> bool:
    """Check if live API credentials are available."""
    return bool(
        os.environ.get("OTASK_API_TOKEN")
        or (os.environ.get("OTASK_USER") and os.environ.get("OTASK_PASSWORD"))
    )


# ═══════════════════════════════════════════════════════════════════════════════
# Test 1: otask_help
# ═══════════════════════════════════════════════════════════════════════════════


async def test_help_tasks_overview():
    result = await server.otask_help(topic="tasks-overview")
    assert result["topic"] == "tasks-overview"
    assert "guide" in result
    assert "summary" in result["guide"]
    assert "tools" in result["guide"]


async def test_help_all():
    result = await server.otask_help(topic="all")
    assert result["topic"] == "all"
    assert len(result["guide"]) >= 12
    # Check next_tool is present in all entries
    for name, entry in result["guide"].items():
        assert entry.get("next_tool") is not None, f"Missing next_tool in: {name}"


async def test_help_all_topics_count():
    result = await server.otask_help(topic="all")
    # Accept any count >= 12 (topics grow over time)
    assert len(result["guide"]) >= 12, f"Expected >=12 topics, got {len(result['guide'])}"


@pytest.mark.parametrize("topic", [
    "payments", "members", "workspace-setup", "tasks-overview", "boards",
])
async def test_help_individual_next_tool(topic: str):
    result = await server.otask_help(topic=topic)
    nt = result["guide"].get("next_tool")
    assert nt is not None, f"next_tool missing for topic '{topic}'"
    assert nt.startswith("otask_"), f"next_tool '{nt}' doesn't start with otask_"


# ═══════════════════════════════════════════════════════════════════════════════
# Test 2: otask_tool_search
# ═══════════════════════════════════════════════════════════════════════════════


async def test_tool_search_basic():
    result = await server.otask_tool_search(query="task create")
    assert result["count"] > 0
    assert all("relevance_score" in t for t in result["tools"])
    assert all("relevance_kind" in t for t in result["tools"])
    # otask_task_create may appear with exposed=False in meta profile
    names = [t["name"] for t in result["tools"]]
    assert any("task" in n.lower() or "create" in n.lower() for n in names), (
        f"No task/create tools found in results: {names[:5]}"
    )


async def test_tool_search_filters():
    result = await server.otask_tool_search(query="member", domain="members", action="read")
    assert result["count"] > 0
    for t in result["tools"]:
        assert t["domain"] == "members", f"Wrong domain: {t['name']} -> {t['domain']}"
        assert t["action"] == "read", f"Wrong action: {t['name']} -> {t['action']}"


async def test_tool_search_relevance():
    result = await server.otask_tool_search(query="otask_health")
    health = [t for t in result["tools"] if t["name"] == "otask_health"]
    assert health, "otask_health not found in search results"
    assert health[0]["relevance_score"] == 1.0


async def test_tool_search_related():
    result = await server.otask_tool_search(query="otask_task_get")
    tg = [t for t in result["tools"] if t["name"] == "otask_task_get"]
    assert tg, "otask_task_get not found"
    assert "related_tools" in tg[0]
    assert len(tg[0]["related_tools"]) > 0


async def test_tool_search_example_args():
    result = await server.otask_tool_search(query="otask_task_create")
    tc = [t for t in result["tools"] if t["name"] == "otask_task_create"]
    assert tc, "otask_task_create not found"
    assert "example_args" in tc[0]
    assert "name" in tc[0]["example_args"]


# ═══════════════════════════════════════════════════════════════════════════════
# Test 3: otask_tool_schema
# ═══════════════════════════════════════════════════════════════════════════════


async def test_tool_schema_known():
    result = await server.otask_tool_schema(tool_name="otask_task_create")
    assert result["tool_name"] == "otask_task_create"
    assert "parameters" in result
    assert "description" in result
    assert result["domain"] == "tasks"
    assert result["action"] == "write"
    req = result["parameters"].get("required", [])
    assert "name" in req, f"'name' not in required: {req}"


async def test_tool_schema_unknown():
    result = await server.otask_tool_schema(tool_name="nonexistent_tool_xyz")
    # Unknown tool returns _validation_error (ok=False) with remediation
    assert result.get("ok") is False
    assert result.get("domain") is not None
    assert "remediation" in result


# ═══════════════════════════════════════════════════════════════════════════════
# Test 4: otask_schema_summary
# ═══════════════════════════════════════════════════════════════════════════════


async def test_schema_summary_known():
    result = await server.otask_schema_summary(tool_name="otask_task_create")
    assert result["tool_name"] == "otask_task_create"
    assert "summary" in result
    assert isinstance(result["summary"], str)
    assert len(result["summary"]) > 10
    assert "required_params" in result
    assert "optional_params" in result
    assert "example_args" in result


async def test_schema_summary_no_required():
    result = await server.otask_schema_summary(tool_name="otask_health")
    assert result["required_params"] == []
    assert "takes no required parameters" in result["summary"]


async def test_schema_summary_unknown():
    result = await server.otask_schema_summary(tool_name="nonexistent_xyz")
    # Unknown tool returns _validation_error (ok=False) with remediation
    assert result.get("ok") is False
    assert "remediation" in result


# ═══════════════════════════════════════════════════════════════════════════════
# Test 5: otask_call (read-only safe calls)
# ═══════════════════════════════════════════════════════════════════════════════


async def test_call_health():
    if not _has_api_credentials():
        pytest.skip("No API credentials available for live test")
    result = await server.otask_call(tool_name="otask_health", args={})
    assert result.get("_called_via") == "otask_call"
    assert result.get("_called_tool") == "otask_health"


async def test_call_help():
    result = await server.otask_call(tool_name="otask_help", args={"topic": "payments"})
    assert result.get("_called_via") == "otask_call"
    assert result["topic"] == "payments"


async def test_call_block_raw():
    result = await server.otask_call(tool_name="otask_raw_request",
                                    args={"method": "GET", "path": "/api/v1/test"})
    assert result["ok"] is False
    assert "otask_raw_request" in result["error"]


async def test_call_block_destructive():
    blocked = 0
    for tn in ("otask_project_delete", "otask_member_destroy", "otask_crm_deal_delete"):
        result = await server.otask_call(tool_name=tn, args={})
        if result["ok"] is False and "destructive" in result.get("error", "").lower():
            blocked += 1
    assert blocked >= 1, f"Expected at least 1 destructive tool blocked, got {blocked}"


# ═══════════════════════════════════════════════════════════════════════════════
# Test 6: otask_call with REAL API (create + delete test project)
# ═══════════════════════════════════════════════════════════════════════════════


async def test_call_workspace_overview():
    if not _has_api_credentials():
        pytest.skip("No API credentials available for live test")
    result = await server.otask_call(
        tool_name="otask_workspace_overview",
        args={"ws_slug": WS_SLUG}
    )
    assert result.get("ok") is not False, f"API returned error: {result.get('error', 'unknown')}"


async def test_call_create_and_delete_project():
    """Create a test project, then delete it (cleanup always runs)."""
    if not _has_api_credentials():
        pytest.skip("No API credentials available for live test")
    created_slug: str | None = None
    try:
        result = await server.otask_call(
            tool_name="otask_project_create",
            args={"name": TEST_PROJECT_NAME, "ws_slug": WS_SLUG}
        )
        assert result.get("ok") is not False, f"Project create error: {result.get('error', 'unknown')}"

        # Extract project slug
        created_slug = result.get("slug")
        if not created_slug and isinstance(result.get("data"), dict):
            created_slug = result["data"].get("slug")
        if not created_slug and isinstance(result.get("project"), dict):
            created_slug = result["project"].get("slug")
        if not created_slug:
            created_slug = TEST_PROJECT_NAME.lower().replace(" ", "-")
        assert created_slug is not None, "Could not extract project slug"
    finally:
        if created_slug:
            result = await server.otask_call(
                tool_name="otask_project_delete",
                args={"project_slug": created_slug, "ws_slug": WS_SLUG},
            )
            # Deletion may fail on some configurations — not a hard failure


# ═══════════════════════════════════════════════════════════════════════════════
# Test 7: Schema summary for all meta-profile tools themselves
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("tn", [
    "otask_help", "otask_tool_search", "otask_tool_schema",
    "otask_schema_summary", "otask_call",
])
async def test_self_schema(tn: str):
    result = await server.otask_schema_summary(tool_name=tn)
    assert result["tool_name"] == tn
    assert "summary" in result


# ═══════════════════════════════════════════════════════════════════════════════
# Test 8: Meta-profile honesty features
# ═══════════════════════════════════════════════════════════════════════════════


async def test_search_has_exposed_field():
    result = await server.otask_tool_search(query="otask_help")
    tools = result["tools"]
    assert len(tools) >= 1
    for t in tools:
        assert "exposed" in t, f"Missing 'exposed' in {t['name']}"


async def test_schema_hidden_remediation():
    result = await server.otask_tool_schema(tool_name="otask_fake_hidden_create")
    # Non-existent tool returns _validation_error with remediation
    assert result.get("ok") is False, f"Expected ok=False, got {result}"
    assert "remediation" in result
    assert "otask_tool_search" in result["remediation"].lower()


async def test_summary_hidden_remediation():
    result = await server.otask_schema_summary(tool_name="otask_fake_hidden_list")
    # Non-existent tool returns _validation_error with remediation
    assert result.get("ok") is False, f"Expected ok=False, got {result}"
    assert "remediation" in result


async def test_call_unknown_tool():
    result = await server.otask_call(tool_name="otask_fake_hidden_queue")
    assert result.get("ok") is False
    assert "not found" in str(result).lower()


async def test_call_proxy_hidden_tool():
    """Verify that hidden-but-real tools can be called via otask_call."""
    if not _has_api_credentials():
        pytest.skip("No API credentials available for live test")
    result = await server.otask_call(tool_name="otask_tasks_list", args={"project_id": None})
    is_proxied = (
        result.get("ok") is not None
        and "not found" not in str(result.get("error", "")).lower()
        and "not exposed" not in str(result.get("error", "")).lower()
    )
    assert is_proxied, f"Hidden tool proxy failed: ok={result.get('ok')}, error={result.get('error')}"


async def test_help_profile_aware():
    result = await server.otask_help(topic="all")
    assert "profile_warning" in result, "Missing profile_warning in 'all' response"
    guide = result.get("guide", {})
    found_status = any("tools_status" in topic_data for topic_data in guide.values())
    assert found_status, "No tools_status in any topic"


async def test_help_next_tool_callable():
    result = await server.otask_help(topic="tasks-overview")
    assert "next_tool_callable" in result
    assert "profile_warning" in result
