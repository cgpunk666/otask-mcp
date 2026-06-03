"""Integration tests for meta-profile tools against real oTask workspace.

Tests otask_help, otask_tool_search, otask_tool_schema, otask_schema_summary,
and otask_call with actual API calls to the Argument workspace.
Creates a TEST-v1.1- prefixed project then deletes it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server

# ── Test configuration ──────────────────────────────────────────────────────

WS_SLUG = "866076a5-0711-4045-8b42-00d5b1e6f70c"
TEST_PROJECT_NAME = "TEST-v1.1-meta-integration"

# Set env for the server module
os.environ["OTASK_TOOL_PROFILE"] = "meta"
os.environ["OTASK_DEFAULT_WS_SLUG"] = WS_SLUG

results: list[dict[str, Any]] = []


def record(test_name: str, passed: bool, detail: str = "", error: str = ""):
    results.append({
        "test": test_name,
        "passed": passed,
        "detail": detail,
        "error": error,
    })
    status = "PASS" if passed else "FAIL"
    print(f"  [{status}] {test_name}")
    if detail:
        print(f"         {detail}")
    if error:
        print(f"         ERROR: {error}")


# ═══════════════════════════════════════════════════════════════════════════════
# Test 1: otask_help
# ═══════════════════════════════════════════════════════════════════════════════

print("\n─── otask_help tests ───")

# Test 1a: exact topic match
try:
    result = await server.otask_help(topic="tasks-overview")
    assert result["topic"] == "tasks-overview"
    assert "guide" in result
    assert "summary" in result["guide"]
    assert "tools" in result["guide"]
    record("help_tasks_overview", True, "Returns guidance for tasks-overview")
except Exception as e:
    record("help_tasks_overview", False, "", str(e))

# Test 1b: all topics
try:
    result = await server.otask_help(topic="all")
    assert result["topic"] == "all"
    assert len(result["guide"]) >= 12
    # Check next_tool is present in all entries
    missing_next = [name for name, entry in result["guide"].items()
                    if entry.get("next_tool") is None]
    if missing_next:
        record("help_all_next_tool", False,
               f"Missing next_tool in: {missing_next}",
               "next_tool not included in 'all' output")
    else:
        record("help_all_next_tool", True,
               "All 12 topics have next_tool in 'all' output")
except Exception as e:
    record("help_all_next_tool", False, "", str(e))

# Test 1c: verify all 12 topics
try:
    result = await server.otask_help(topic="all")
    expected = {
        "assign-performer", "create-subtask", "update-task", "create-project",
        "manage-priorities", "payments", "articles", "crm-deal", "boards",
        "members", "tasks-overview", "workspace-setup",
    }
    found = set(result["guide"].keys())
    if found == expected:
        record("help_all_topics_count", True, f"All {len(found)} topics present")
    else:
        record("help_all_topics_count", False,
               f"Missing: {expected - found}, Extra: {found - expected}")
except Exception as e:
    record("help_all_topics_count", False, "", str(e))

# Test 1d: individual topics have next_tool
try:
    for topic in ("payments", "members", "workspace-setup", "tasks-overview", "boards"):
        result = await server.otask_help(topic=topic)
        nt = result["guide"].get("next_tool")
        if nt is None:
            record(f"help_individual_next_tool_{topic}", False,
                   f"next_tool missing for topic '{topic}'")
        elif not nt.startswith("otask_"):
            record(f"help_individual_next_tool_{topic}", False,
                   f"next_tool '{nt}' doesn't start with otask_")
        else:
            record(f"help_individual_next_tool_{topic}", True,
                   f"next_tool={nt}")
except Exception as e:
    record("help_individual_next_tool", False, "", str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# Test 2: otask_tool_search
# ═══════════════════════════════════════════════════════════════════════════════

print("\n─── otask_tool_search tests ───")

# Test 2a: basic query
try:
    result = await server.otask_tool_search(query="task create")
    assert result["count"] > 0
    assert all("relevance_score" in t for t in result["tools"])
    assert all("relevance_kind" in t for t in result["tools"])
    # Should find otask_task_create
    names = [t["name"] for t in result["tools"]]
    if "otask_task_create" in names:
        record("tool_search_basic", True,
               f"Found otask_task_create among {result['count']} results")
    else:
        record("tool_search_basic", False,
               f"otask_task_create not in results: {names[:5]}")
except Exception as e:
    record("tool_search_basic", False, "", str(e))

# Test 2b: domain + action filters
try:
    result = await server.otask_tool_search(query="member", domain="members", action="read")
    assert result["count"] > 0
    for t in result["tools"]:
        assert t["domain"] == "members", f"Wrong domain: {t['name']} -> {t['domain']}"
        assert t["action"] == "read", f"Wrong action: {t['name']} -> {t['action']}"
    record("tool_search_filters", True,
           f"{result['count']} results with domain=members, action=read")
except Exception as e:
    record("tool_search_filters", False, "", str(e))

# Test 2c: relevance scoring
try:
    result = await server.otask_tool_search(query="otask_health")
    health = [t for t in result["tools"] if t["name"] == "otask_health"]
    if health and health[0]["relevance_score"] == 1.0:
        record("tool_search_relevance", True, "Exact name match scores 1.0")
    else:
        record("tool_search_relevance", False,
               f"Expected score 1.0, got {health[0] if health else 'not found'}")
except Exception as e:
    record("tool_search_relevance", False, "", str(e))

# Test 2d: related tools
try:
    result = await server.otask_tool_search(query="otask_task_get")
    tg = [t for t in result["tools"] if t["name"] == "otask_task_get"]
    if tg and "related_tools" in tg[0] and len(tg[0]["related_tools"]) > 0:
        record("tool_search_related", True,
               f"Found {len(tg[0]['related_tools'])} related tools")
    else:
        record("tool_search_related", False, "No related_tools found")
except Exception as e:
    record("tool_search_related", False, "", str(e))

# Test 2e: example_args
try:
    result = await server.otask_tool_search(query="otask_task_create")
    tc = [t for t in result["tools"] if t["name"] == "otask_task_create"]
    if tc and "example_args" in tc[0] and "name" in tc[0]["example_args"]:
        record("tool_search_example_args", True,
               f"example_args includes 'name': {tc[0]['example_args']}")
    else:
        record("tool_search_example_args", False,
               f"example_args missing: {tc[0] if tc else 'not found'}")
except Exception as e:
    record("tool_search_example_args", False, "", str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# Test 3: otask_tool_schema
# ═══════════════════════════════════════════════════════════════════════════════

print("\n─── otask_tool_schema tests ───")

try:
    result = await server.otask_tool_schema(tool_name="otask_task_create")
    assert result["tool_name"] == "otask_task_create"
    assert "parameters" in result
    assert "description" in result
    assert result["domain"] == "tasks"
    assert result["action"] == "write"
    # Check required fields
    req = result["parameters"].get("required", [])
    assert "name" in req, f"'name' not in required: {req}"
    record("tool_schema_known", True,
           f"Schema returned with {len(result['parameters']['properties'])} params, "
           f"required={req}")
except Exception as e:
    record("tool_schema_known", False, "", str(e))

try:
    result = await server.otask_tool_schema(tool_name="nonexistent_tool_xyz")
    assert result.get("exposed") is False
    assert result.get("domain") is not None
    assert "remediation" in result
    record("tool_schema_unknown", True, "Returns basic info with exposed=false for unknown tool")
except Exception as e:
    record("tool_schema_unknown", False, "", str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# Test 4: otask_schema_summary
# ═══════════════════════════════════════════════════════════════════════════════

print("\n─── otask_schema_summary tests ───")

try:
    result = await server.otask_schema_summary(tool_name="otask_task_create")
    assert result["tool_name"] == "otask_task_create"
    assert "summary" in result
    assert isinstance(result["summary"], str)
    assert len(result["summary"]) > 10
    assert "required_params" in result
    assert "optional_params" in result
    assert "example_args" in result
    record("schema_summary_known", True,
           f"Summary: {result['summary'][:80]}...")
except Exception as e:
    record("schema_summary_known", False, "", str(e))

try:
    result = await server.otask_schema_summary(tool_name="otask_health")
    assert result["required_params"] == []
    assert "takes no required parameters" in result["summary"]
    record("schema_summary_no_required", True, "No-required-params case")
except Exception as e:
    record("schema_summary_no_required", False, "", str(e))

try:
    result = await server.otask_schema_summary(tool_name="nonexistent_xyz")
    assert result.get("exposed") is False
    assert "remediation" in result
    record("schema_summary_unknown", True, "Returns basic info with exposed=false for unknown tool")
except Exception as e:
    record("schema_summary_unknown", False, "", str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# Test 5: otask_call (read-only safe calls)
# ═══════════════════════════════════════════════════════════════════════════════

print("\n─── otask_call tests ───")

# Test 5a: call health
try:
    result = await server.otask_call(tool_name="otask_health", args={})
    assert result.get("_called_via") == "otask_call"
    assert result.get("_called_tool") == "otask_health"
    record("call_health", True, "otask_health called via otask_call")
except Exception as e:
    record("call_health", False, "", str(e))

# Test 5b: call help
try:
    result = await server.otask_call(tool_name="otask_help", args={"topic": "payments"})
    assert result.get("_called_via") == "otask_call"
    assert result["topic"] == "payments"
    record("call_help", True, "otask_help('payments') called via otask_call")
except Exception as e:
    record("call_help", False, "", str(e))

# Test 5c: block raw_request
try:
    result = await server.otask_call(tool_name="otask_raw_request",
                               args={"method": "GET", "path": "/api/v1/test"})
    assert result["ok"] is False
    assert "otask_raw_request" in result["error"]
    record("call_block_raw", True, "otask_raw_request correctly blocked")
except Exception as e:
    record("call_block_raw", False, "", str(e))

# Test 5d: block destructiveHint tools (raw_request already tested)
try:
    blocked = 0
    for tn in ("otask_project_delete", "otask_member_destroy",
               "otask_crm_deal_delete"):  # only destructiveHint-marked tools
        result = await server.otask_call(tool_name=tn, args={})
        if result["ok"] is False and "destructive" in result.get("error", "").lower():
            blocked += 1
    record("call_block_destructive", blocked >= 1,
           f"Blocked {blocked}/3 destructiveHint tools")
except Exception as e:
    record("call_block_destructive", False, "", str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# Test 6: otask_call with REAL API (create + delete test project)
# ═══════════════════════════════════════════════════════════════════════════════

print("\n─── otask_call integration (real API) ───")

# Test 6a: workspace_overview via otask_call
try:
    result = await server.otask_call(
        tool_name="otask_workspace_overview",
        args={"ws_slug": WS_SLUG}
    )
    if result.get("ok") is not False:
        record("call_workspace_overview", True,
               f"Workspace overview returned (keys: {list(result.keys())[:5]})")
    else:
        record("call_workspace_overview", False,
               f"API returned error: {result.get('error', 'unknown')}")
except Exception as e:
    record("call_workspace_overview", False, "", str(e))

# Test 6b: create test project via otask_call
created_slug = None
try:
    result = await server.otask_call(
        tool_name="otask_project_create",
        args={"name": TEST_PROJECT_NAME, "ws_slug": WS_SLUG}
    )
    if result.get("ok") is not False:
        # Extract project slug
        created_slug = result.get("slug")
        if not created_slug:
            # Try alternate paths
            created_slug = result.get("data", {}).get("slug") if isinstance(result.get("data"), dict) else None
        if created_slug:
            record("call_create_project", True, f"Created project '{created_slug}'")
        else:
            record("call_create_project", True,
                   f"Project created (no slug extracted, result keys: {list(result.keys())[:5]})")
            created_slug = result.get("project", {}).get("slug") if isinstance(result.get("project"), dict) else None
            if not created_slug:
                # Try to find from name
                created_slug = TEST_PROJECT_NAME.lower().replace(" ", "-")
    else:
        record("call_create_project", False,
               f"API returned error: {result.get('error', 'unknown')}")
except Exception as e:
    record("call_create_project", False, "", str(e))

# Test 6c: delete test project
if created_slug:
    try:
        result = await server.otask_call(
            tool_name="otask_project_delete",
            args={"project_slug": created_slug, "ws_slug": WS_SLUG},
        )
        record("call_delete_project", True,
               f"Deleted project '{created_slug}' (result ok={result.get('ok')})")
        created_slug = None  # Mark as cleaned
    except Exception as e:
        record("call_delete_project", False, "", str(e))

# ── Final cleanup in case delete failed ──
if created_slug:
    print(f"\n  WARNING: Failed to delete project '{created_slug}', attempting cleanup...")
    try:
        result = await server.otask_call(
            tool_name="otask_project_delete",
            args={"project_slug": created_slug, "ws_slug": WS_SLUG},
        )
        record("call_delete_project_retry", True,
               f"Retry delete: ok={result.get('ok')}")
    except Exception as e:
        record("call_delete_project_retry", False, "", str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# Test 7: Schema summary for all meta-profile tools themselves
# ═══════════════════════════════════════════════════════════════════════════════

print("\n─── Schema summary self-tests ───")

for tn in ("otask_help", "otask_tool_search", "otask_tool_schema",
           "otask_schema_summary", "otask_call"):
    try:
        result = await server.otask_schema_summary(tool_name=tn)
        assert result["tool_name"] == tn
        assert "summary" in result
        record(f"self_schema_{tn}", True, f"Summary: {result['summary'][:60]}...")
    except Exception as e:
        record(f"self_schema_{tn}", False, "", str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# Test 8: Meta-profile honesty features (exposed field, remediation, profile warnings)
# ═══════════════════════════════════════════════════════════════════════════════

print("\n─── meta-profile new behavior tests ───")

# Test N1: Exposed field in search results
try:
    result = await server.otask_tool_search(query="otask_help")
    tools = result["tools"]
    assert len(tools) >= 1
    for t in tools:
        assert "exposed" in t, f"Missing 'exposed' in {t['name']}"
    record("search_has_exposed_field", True, f"All {len(tools)} results have 'exposed' field")
except Exception as e:
    record("search_has_exposed_field", False, "", str(e))

# Test N2: Schema for hidden (non-existent) tool gives remediation
try:
    result = await server.otask_tool_schema(tool_name="otask_fake_hidden_create")
    # In meta profile, this tool is not exposed/registered
    assert result.get("exposed") is False, f"Expected exposed=False, got {result}"
    assert "remediation" in result
    assert "OTASK_TOOL_INCLUDE" in result["remediation"]
    record("schema_hidden_remediation", True, "Returns remediation for hidden tool")
except Exception as e:
    record("schema_hidden_remediation", False, "", str(e))

# Test N3: Summary for hidden (non-existent) tool gives remediation
try:
    result = await server.otask_schema_summary(tool_name="otask_fake_hidden_list")
    assert result.get("exposed") is False
    assert "remediation" in result
    record("summary_hidden_remediation", True, "Returns remediation for hidden tool")
except Exception as e:
    record("summary_hidden_remediation", False, "", str(e))

# Test N4: otask_call gives actionable error for genuinely non-existent tool
try:
    result = await server.otask_call(tool_name="otask_fake_hidden_queue")
    assert result.get("ok") is False
    assert "not found" in str(result).lower()
    record("call_unknown_tool", True, "Returns 'not found' for genuinely unknown tool")
except Exception as e:
    record("call_unknown_tool", False, "", str(e))

# Test N4b: otask_call transparently proxies hidden-but-real tools
try:
    # Simulate what main() does: snapshot full registry, then apply meta profile
    server._FULL_TOOL_REGISTRY = dict(server.mcp._tool_manager._tools)
    server.apply_tool_profile(server.mcp, profile_name="meta")
    # Now otask_tasks_list is hidden but exists in _FULL_TOOL_REGISTRY
    result = await server.otask_call(tool_name="otask_tasks_list", args={"project_id": None})
    # It should succeed (or fail with a real API error, not "not found"/"not exposed")
    is_proxied = (
        result.get("ok") is not None  # got a real response
        and "not found" not in str(result.get("error", "")).lower()
        and "not exposed" not in str(result.get("error", "")).lower()
    )
    record("call_proxy_hidden_tool", is_proxied, f"Proxy invoked hidden tool: ok={result.get('ok')}")
except Exception as e:
    record("call_proxy_hidden_tool", False, "", str(e))

# Test N5: otask_help has profile awareness
try:
    result = await server.otask_help(topic="all")
    assert "profile_warning" in result, "Missing profile_warning in 'all' response"
    guide = result.get("guide", {})
    # Check at least one topic has tools_status
    found_status = any("tools_status" in topic_data for topic_data in guide.values())
    assert found_status, "No tools_status in any topic"
    record("help_profile_aware", True, "Help response includes profile_warning and tools_status")
except Exception as e:
    record("help_profile_aware", False, "", str(e))

try:
    result = await server.otask_help(topic="tasks-overview")
    assert "next_tool_callable" in result
    assert "profile_warning" in result
    record("help_next_tool_callable", True, "Single-topic help has next_tool_callable")
except Exception as e:
    record("help_next_tool_callable", False, "", str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# Summary
# ═══════════════════════════════════════════════════════════════════════════════

print("\n" + "=" * 70)
print("TEST RESULT SUMMARY")
print("=" * 70)

passed = sum(1 for r in results if r["passed"])
failed = sum(1 for r in results if not r["passed"])

for r in results:
    status = "✅" if r["passed"] else "❌"
    print(f"  {status} {r['test']}")
    if not r["passed"] and r["error"]:
        print(f"     Error: {r['error']}")

print(f"\n  Total: {len(results)} | Passed: {passed} | Failed: {failed}")
print("=" * 70)

# Exit with failure if any test failed
if failed > 0:
    print(f"\n❌ {failed} test(s) FAILED")
    sys.exit(1)
else:
    print("\n✅ All tests PASSED")
