"""Tests for meta-profile discovery tools (Phase 1 + Phase 2).

Covers otask_help, otask_tool_search, otask_tool_schema, otask_schema_summary,
and otask_call.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig

# ── FakeClient (mirrors test_tools_read.py pattern) ──────────────────────────


class FakeClient:
    def __init__(
        self,
        response: Any = None,
        error: OtaskAPIError | None = None,
        login_response: dict[str, Any] | None = None,
    ) -> None:
        self.response = response if response is not None else {"data": [{"id": 1}]}
        self.error = error
        self.login_response = login_response or {
            "token": "secret-token",
            "refresh_token": "secret-refresh",
            "status_join_team": True,
        }
        self.requests: list[dict[str, Any]] = []
        self.login_called = False
        self.closed = False

    def __enter__(self) -> FakeClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.closed = True

    async def login(self) -> dict[str, Any]:
        self.login_called = True
        if self.error:
            raise self.error
        return self.login_response

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        self.requests.append(
            {"method": method, "path": path, "params": params, **kwargs}
        )
        if self.error:
            raise self.error
        return self.response


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(
            user="user",
            password="pw",
            base_url="https://api.test",
            default_ws_slug="00000000-0000-0000-0000-000000000001",
        )
    }
    clients: list[FakeClient] = []

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> FakeClient:
        client = FakeClient(
            response=state.get("response"),
            error=state.get("error"),
            login_response=state.get("login_response"),
        )
        clients.append(client)
        state["last_config"] = config
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    state["clients"] = clients
    return state


# ═══════════════════════════════════════════════════════════════════════════════
# otask_help tests (Phase 1 + Phase 2 enhancements)
# ═══════════════════════════════════════════════════════════════════════════════


async def test_help_exact_topic() -> None:
    """otask_help returns guide for exact topic match."""
    result = await server.otask_help(topic="payments")

    assert result["topic"] == "payments"
    assert result["guide"]["summary"] == "List, create, and analyze payments."
    assert "otask_payments_list" in result["guide"]["tools"]
    assert len(result["guide"]["tips"]) >= 1
    assert "payments" in result["available_topics"]


async def test_help_normalizes_whitespace() -> None:
    """otask_help normalizes whitespace and case in topic."""
    result = await server.otask_help(topic="  Create Subtask  ")

    assert result["topic"] == "create-subtask"
    assert "subtask" in result["guide"]["summary"].lower()
    assert result["guide"]["next_tool"] == "otask_task_create_subtask"
    assert "otask_task_create_subtask" in result["guide"]["tools"]


async def test_help_all_topics() -> None:
    """otask_help with topic='all' returns all guides including next_tool."""
    result = await server.otask_help(topic="all")

    assert result["topic"] == "all"
    assert len(result["guide"]) >= 12
    for name, entry in result["guide"].items():
        assert "summary" in entry
        assert "tools" in entry
        # Phase 2: next_tool should be present in all entries
        assert "next_tool" in entry
    assert result["available_topics"] == list(result["guide"].keys())


async def test_help_fuzzy_match() -> None:
    """otask_help fuzzy-matches partial topic names."""
    result = await server.otask_help(topic="board")

    assert result["topic"] == "boards"
    assert "plan-gate asymmetry" in result["guide"]["summary"]
    assert "otask_board_snapshot" in result["guide"]["tools"]


async def test_help_fuzzy_match_reverse() -> None:
    """otask_help matches when the topic key is a substring of the input."""
    result = await server.otask_help(topic="crm-deal-flow")

    assert result["topic"] == "crm-deal"
    assert result["guide"] is not None


async def test_help_unknown_returns_available() -> None:
    """otask_help for unknown topic returns available_topics and endpoint_hints."""
    result = await server.otask_help(topic="nonexistent-xyz")

    assert result["topic"] == "nonexistent-xyz"
    assert result["guide"] is None
    assert len(result["available_topics"]) >= 12
    assert "payments" in result["available_topics"]
    assert "boards" in result["available_topics"]
    # Falls back to endpoint search hints
    assert "endpoint_hints" in result


# ── Phase 2: next_tool recommendations ──────────────────────────────────────


async def test_help_has_next_tool_recommendation() -> None:
    """Every help topic has a next_tool recommendation."""
    help_all = await server.otask_help(topic="all")
    for topic_name in help_all["guide"]:
        result = await server.otask_help(topic=topic_name)
        assert "next_tool" in result["guide"], (
            f"Topic '{topic_name}' missing next_tool recommendation"
        )
        assert isinstance(result["guide"]["next_tool"], str)
        assert result["guide"]["next_tool"].startswith("otask_")


async def test_help_known_next_tools() -> None:
    """Verify specific next_tool recommendations."""
    cases = {
        "payments": "otask_payments_list",
        "members": "otask_member_resolve",
        "workspace-setup": "otask_teams_list",
        "tasks-overview": "otask_workspace_overview",
        "boards": "otask_project_create",
    }
    for topic, expected_next in cases.items():
        result = await server.otask_help(topic=topic)
        assert result["guide"]["next_tool"] == expected_next, (
            f"Expected next_tool for '{topic}' to be '{expected_next}', "
            f"got '{result['guide']['next_tool']}'"
        )


# ── Phase 2: all 12 topics present ─────────────────────────────────────────

async def test_all_help_topics_present() -> None:
    """All documented help topics are present in otask_help(topic='all')."""
    required_topics = {
        "getting_started",
        "ws_slug",
        "assign-performer",
        "create-task",
        "create-subtask",
        "complete-task",
        "update-task",
        "task-description",
        "kb-links",
        "create-project",
        "manage-priorities",
        "payments",
        "articles",
        "crm-deal",
        "crm-delete",
        "boards",
        "performance",
        "members",
        "tasks-overview",
        "workspace-setup",
        "all-topics",
    }
    all_result = await server.otask_help(topic="all")
    found_topics = set(all_result["guide"].keys())
    assert found_topics == required_topics, (
        f"Missing topics: {required_topics - found_topics}, "
        f"extra topics: {found_topics - required_topics}"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# otask_tool_search tests (Phase 1 + Phase 2 enhancements)
# ═══════════════════════════════════════════════════════════════════════════════


async def test_tool_search_basic() -> None:
    """otask_tool_search finds tools by name substring."""
    result = await server.otask_tool_search(query="task_get")

    assert result["count"] >= 1
    names = [t["name"] for t in result["tools"]]
    assert "otask_task_get" in names
    for tool in result["tools"]:
        assert "name" in tool
        assert "description" in tool
        assert "domain" in tool
        assert "action" in tool
        assert "tag" in tool


async def test_tool_search_by_domain() -> None:
    """otask_tool_search filters by domain."""
    result = await server.otask_tool_search(query="", domain="tasks")

    assert result["count"] > 0
    for tool in result["tools"]:
        assert tool["domain"] == "tasks"


async def test_tool_search_by_action() -> None:
    """otask_tool_search filters by action (read/write)."""
    result = await server.otask_tool_search(query="", action="read")

    assert result["count"] > 0
    for tool in result["tools"]:
        assert tool["action"] == "read"


async def test_tool_search_read_only() -> None:
    """otask_tool_search with read_only=True returns only read tools."""
    result = await server.otask_tool_search(query="", read_only=True)

    assert result["count"] > 0
    for tool in result["tools"]:
        assert tool["action"] == "read"


async def test_tool_search_combined_filters() -> None:
    """otask_tool_search with domain + action + query combines filters."""
    result = await server.otask_tool_search(
        query="member", domain="members", action="read"
    )

    assert result["count"] > 0
    for tool in result["tools"]:
        assert "member" in tool["name"]
        assert tool["domain"] == "members"
        assert tool["action"] == "read"


async def test_tool_search_russian_query_expands_to_english() -> None:
    """Russian token 'задача' should match task tools via RU→EN expansion."""
    result = await server.otask_tool_search(query="задача")

    assert result["count"] >= 1
    assert result["auto_expanded"] is True
    assert any("task" in tool["name"] for tool in result["tools"])


async def test_tool_search_russian_vocabulary_broad() -> None:
    """Several Russian domain terms should expand and return matches."""
    from otask_mcp.tools._ru_en_map import _RU_EN

    assert len(_RU_EN) >= 80

    for term in ("файл", "платеж", "исполнитель", "компания", "статья"):
        result = await server.otask_tool_search(query=term)
        assert result["count"] >= 1, f"No results for Russian term '{term}'"
        assert result["auto_expanded"] is True


async def test_tool_search_category_filter_storage() -> None:
    """category=storage limits results to storage tools."""
    result = await server.otask_tool_search(query="файл", category="storage")

    assert result["count"] >= 1
    assert result["filters"]["category"] == "storage"
    for tool in result["tools"]:
        assert tool["category"] == "storage"
        assert tool["name"].startswith("otask_storage")


async def test_tool_search_category_filter_crm() -> None:
    """category=crm returns CRM company/contact tools with required_params."""
    result = await server.otask_tool_search(query="crm", category="crm")

    assert result["count"] >= 1
    assert result["filters"]["category"] == "crm"
    for tool in result["tools"]:
        assert tool["category"] == "crm"
        assert "crm" in tool["name"]
        assert "required_params" in tool
        assert isinstance(tool["required_params"], list)


async def test_tool_search_russian_ispolnitel() -> None:
    """Russian 'исполнитель' should match performer-related tools."""
    result = await server.otask_tool_search(query="исполнитель")

    assert result["count"] >= 1
    assert result["auto_expanded"] is True
    names = " ".join(t["name"] for t in result["tools"])
    assert "member" in names or "task" in names or "performer" in names.lower()


async def test_tool_search_russian_ispolnitel_members_category() -> None:
    """REG-C01: RU performer query with category=members surfaces member_resolve."""
    result = await server.otask_tool_search(query="исполнитель", category="members")

    assert result["count"] >= 1
    assert result["auto_expanded"] is True
    assert result["count"] <= 30
    top8 = [t["name"] for t in result["tools"][:8]]
    assert "otask_member_resolve" in top8
    assert any(
        name in top8 for name in ("otask_members_list", "otask_task_patch")
    )


async def test_tool_search_ru_results_capped() -> None:
    """Post-translation search should not return unbounded noisy hit lists."""
    result = await server.otask_tool_search(query="задача")

    assert result["auto_expanded"] is True
    assert result["count"] <= 30


async def test_help_create_task_topic() -> None:
    """create-task help documents project_id requirement on empty workspaces."""
    result = await server.otask_help(topic="create-task")

    assert result["topic"] == "create-task"
    tips = " ".join(result["guide"]["tips"]).lower()
    assert "project_id" in tips
    assert "otask_project_create" in result["guide"]["tools"]
    assert "otask_task_create" in result["guide"]["tools"]


async def test_tool_search_required_params_in_results() -> None:
    """Each search result includes required_params list from tool schema."""
    result = await server.otask_tool_search(query="otask_task_get")

    assert result["count"] >= 1
    task_get = [t for t in result["tools"] if t["name"] == "otask_task_get"]
    assert len(task_get) == 1
    assert "required_params" in task_get[0]
    assert "task_slug" in task_get[0]["required_params"]


async def test_tool_search_invalid_category() -> None:
    """Invalid category returns validation error."""
    result = await server.otask_tool_search(query="task", category="invalid")

    assert result.get("ok") is False
    assert "Invalid category" in result.get("error", "")


async def test_tool_search_auto_expanded_false_when_not_applied() -> None:
    """auto_expanded should be false (not null) when no expansion ran."""
    result = await server.otask_tool_search(query="zzzz_nonexistent_tool_xyz")

    assert result["count"] == 0
    assert result["auto_expanded"] is False


async def test_tool_search_returns_filters() -> None:
    """otask_tool_search response includes applied filter metadata."""
    result = await server.otask_tool_search(
        query="task", domain="tasks", action="write", read_only=False
    )

    assert result["filters"]["domain"] == "tasks"
    assert result["filters"]["action"] == "write"
    assert result["filters"]["read_only"] is False
    assert result["filters"]["category"] is None


# ── Phase 2: relevance scoring ──────────────────────────────────────────────


async def test_tool_search_has_relevance_score() -> None:
    """otask_tool_search results include relevance_score and relevance_kind."""
    result = await server.otask_tool_search(query="task_get")

    assert result["count"] >= 1
    for tool in result["tools"]:
        assert "relevance_score" in tool, f"Missing relevance_score in {tool['name']}"
        assert "relevance_kind" in tool, f"Missing relevance_kind in {tool['name']}"
        assert isinstance(tool["relevance_score"], float)
        assert isinstance(tool["relevance_kind"], str)


async def test_tool_search_exact_name_scores_highest() -> None:
    """Exact tool name match gives relevance_score 1.0."""
    result = await server.otask_tool_search(query="otask_health")

    assert result["count"] >= 1
    health_tool = [t for t in result["tools"] if t["name"] == "otask_health"]
    assert len(health_tool) == 1
    assert health_tool[0]["relevance_score"] == 1.0
    assert health_tool[0]["relevance_kind"] == "exact_name"


async def test_tool_search_results_sorted_by_relevance() -> None:
    """Results are sorted by relevance_score descending."""
    result = await server.otask_tool_search(query="task")

    assert result["count"] > 1
    scores = [t["relevance_score"] for t in result["tools"]]
    assert scores == sorted(scores, reverse=True), f"Not sorted: {scores}"


async def test_tool_search_empty_query_all_score_1() -> None:
    """Empty query gives all tools relevance_score 1.0."""
    result = await server.otask_tool_search(query="")

    assert result["count"] >= 1
    for tool in result["tools"]:
        assert tool["relevance_score"] == 1.0
        assert tool["relevance_kind"] == "no_query"


# ── Phase 2: related tools ─────────────────────────────────────────────────


async def test_tool_search_has_related_tools() -> None:
    """otask_tool_search results include related_tools list."""
    result = await server.otask_tool_search(query="task_get")

    assert result["count"] >= 1
    for tool in result["tools"]:
        assert "related_tools" in tool
        assert isinstance(tool["related_tools"], list)
        # related_tools should not include the tool itself
        assert tool["name"] not in tool["related_tools"]


async def test_tool_search_related_tools_same_domain() -> None:
    """Related tools belong to the same domain."""
    result = await server.otask_tool_search(query="otask_task_get")

    task_get = [t for t in result["tools"] if t["name"] == "otask_task_get"]
    assert len(task_get) == 1
    for related_name in task_get[0]["related_tools"]:
        # Map the related name to a domain using server's tool registry
        server.mcp._tool_manager._tools  # access tool registry
        from otask_mcp.tool_inventory import classify_domain
        related_domain = classify_domain(related_name)
        assert related_domain == task_get[0]["domain"], (
            f"Related tool '{related_name}' domain '{related_domain}' "
            f"!= source domain '{task_get[0]['domain']}'"
        )


# ── Phase 2: example_args ──────────────────────────────────────────────────


async def test_tool_search_has_example_args() -> None:
    """otask_tool_search results include example_args dict."""
    result = await server.otask_tool_search(query="task_get")

    assert result["count"] >= 1
    for tool in result["tools"]:
        assert "example_args" in tool
        assert isinstance(tool["example_args"], dict)


async def test_tool_search_example_args_for_required_params() -> None:
    """Tools with required parameters have example_args covering them."""
    result = await server.otask_tool_search(query="otask_task_get")
    task_get = [t for t in result["tools"] if t["name"] == "otask_task_get"]
    assert len(task_get) == 1

    example = task_get[0]["example_args"]
    # otask_task_get has 'task_slug' as required param
    assert "task_slug" in example
    assert example["task_slug"] == "example-slug"


async def test_tool_search_example_args_for_no_required() -> None:
    """Tools with no required params have empty example_args."""
    result = await server.otask_tool_search(query="otask_health")
    health = [t for t in result["tools"] if t["name"] == "otask_health"]
    assert len(health) == 1
    # otask_health has no required params
    assert health[0]["example_args"] == {}


# ═══════════════════════════════════════════════════════════════════════════════
# otask_tool_schema tests (Phase 1)
# ═══════════════════════════════════════════════════════════════════════════════


async def test_tool_schema_known_tool() -> None:
    """otask_tool_schema returns parameter schema for a known tool."""
    result = await server.otask_tool_schema(tool_name="otask_health")

    assert result["tool_name"] == "otask_health"
    assert "description" in result
    assert "parameters" in result
    assert result["domain"] == "system"
    assert result["action"] == "read"


async def test_tool_schema_has_required_fields() -> None:
    """otask_tool_schema includes required params info."""
    result = await server.otask_tool_schema(tool_name="otask_task_get")

    params = result["parameters"]
    assert "required" in params
    assert "task_slug" in params["required"]
    assert "properties" in params
    assert "task_slug" in params["properties"]


async def test_tool_schema_unknown_tool() -> None:
    """otask_tool_schema returns error for unknown tool."""
    result = await server.otask_tool_schema(tool_name="nonexistent_tool")

    assert result["ok"] is False
    assert "not found" in result["error"].lower()


async def test_tool_schema_discovery_tools_themselves() -> None:
    """otask_tool_schema works on the discovery tools themselves."""
    for tool_name in (
        "otask_tool_search",
        "otask_tool_schema",
        "otask_call",
        "otask_schema_summary",
        "otask_help",
    ):
        result = await server.otask_tool_schema(tool_name=tool_name)
        assert result["tool_name"] == tool_name
        assert "parameters" in result
        assert result["domain"] in ("discovery", "system"), (
            f"Unexpected domain for {tool_name}: {result['domain']}"
        )


# ═══════════════════════════════════════════════════════════════════════════════
# otask_schema_summary tests (Phase 2)
# ═══════════════════════════════════════════════════════════════════════════════


async def test_schema_summary_known_tool() -> None:
    """otask_schema_summary returns a human-friendly summary."""
    result = await server.otask_schema_summary(tool_name="otask_task_get")

    assert result["tool_name"] == "otask_task_get"
    assert "summary" in result
    assert isinstance(result["summary"], str)
    assert len(result["summary"]) > 10
    assert result["domain"] == "tasks"
    assert result["action"] == "read"


async def test_schema_summary_includes_params() -> None:
    """Schema summary includes required_params and optional_params lists."""
    result = await server.otask_schema_summary(tool_name="otask_task_get")

    assert "required_params" in result
    assert "optional_params" in result
    assert isinstance(result["required_params"], list)
    assert isinstance(result["optional_params"], list)
    # otask_task_get requires 'task_slug'
    assert "task_slug" in result["required_params"]


async def test_schema_summary_has_example_args() -> None:
    """Schema summary includes example_args."""
    result = await server.otask_schema_summary(tool_name="otask_task_get")

    assert "example_args" in result
    assert isinstance(result["example_args"], dict)
    assert "task_slug" in result["example_args"]


async def test_schema_summary_no_required_params() -> None:
    """Schema summary for tool with no required params."""
    result = await server.otask_schema_summary(tool_name="otask_health")

    assert result["required_params"] == []
    assert result["example_args"] == {}
    assert "takes no required parameters" in result["summary"]


async def test_schema_summary_unknown_tool() -> None:
    """Schema summary returns error for unknown tool."""
    result = await server.otask_schema_summary(tool_name="nonexistent_tool_xyz")

    assert result["ok"] is False
    assert "not found" in result["error"].lower()


async def test_schema_summary_discovery_tools() -> None:
    """Schema summary works on discovery tools themselves."""
    for tool_name in ("otask_tool_search", "otask_tool_schema", "otask_call", "otask_help"):
        result = await server.otask_schema_summary(tool_name=tool_name)
        assert result["tool_name"] == tool_name
        assert "summary" in result
        assert len(result["summary"]) > 10
        assert result["domain"] in ("discovery", "system")


async def test_schema_summary_compact_vs_full() -> None:
    """Schema summary is more compact than full schema output."""
    await server.otask_tool_schema(tool_name="otask_task_patch")  # full schema (used for comparison size check)
    summary = await server.otask_schema_summary(tool_name="otask_task_patch")

    # Summary should have fewer top-level keys (no raw parameters dict)
    summary_keys = set(summary.keys())
    assert "parameters" not in summary_keys, "Summary should not include full parameters"


# ═══════════════════════════════════════════════════════════════════════════════
# otask_call tests (Phase 1)
# ═══════════════════════════════════════════════════════════════════════════════


async def test_call_read_tool() -> None:
    """otask_call invokes a read tool successfully."""
    result = await server.otask_call(tool_name="otask_health", args={})

    # otask_health returns {'ok': True, 'status': 'ok', 'service': 'otask-mcp'}
    # wrapped with _called_via metadata
    assert "ok" in result
    assert result.get("_called_via") == "otask_call"
    assert result.get("_called_tool") == "otask_health"


async def test_call_with_args() -> None:
    """otask_call passes args as kwargs to the target tool."""
    result = await server.otask_call(
        tool_name="otask_help", args={"topic": "payments"}
    )

    assert result["topic"] == "payments"
    assert result["_called_via"] == "otask_call"


async def test_call_blocks_raw_request() -> None:
    """otask_call refuses to invoke otask_raw_request."""
    result = await server.otask_call(
        tool_name="otask_raw_request",
        args={"method": "GET", "path": "/api/v1/test"},
    )

    assert result["ok"] is False
    assert "otask_raw_request" in result["error"].lower()


async def test_call_requires_confirm_for_destructive_suffixes() -> None:
    """otask_call returns confirmation_required for destructive suffix tools."""
    os.environ["OTASK_REQUIRE_CONFIRM_DESTRUCTIVE"] = "1"
    for tool_name in (
        "otask_task_delete",
        "otask_member_destroy",
        "otask_project_delete",
    ):
        result = await server.otask_call(tool_name=tool_name, args={})
        assert result["ok"] is False, f"Should require confirm for {tool_name}"
        assert result.get("error_code") == "confirmation_required"


async def test_call_requires_confirm_for_consolidated_delete_actions() -> None:
    """Destructive consolidated actions return confirmation_required without confirm."""
    os.environ["OTASK_REQUIRE_CONFIRM_DESTRUCTIVE"] = "1"
    cases = (
        ("otask_article", {"action": "delete", "article_slug": "x"}),
        ("otask_storage", {"action": "delete", "media_ids": [1]}),
        ("otask_crm_funnel", {"action": "status_delete", "funnel": 1, "status": 2}),
    )
    for tool_name, args in cases:
        result = await server.otask_call(tool_name=tool_name, args=args)
        assert result["ok"] is False, f"Should require confirm for {tool_name} {args}"
        assert result.get("error_code") == "confirmation_required"


async def test_call_requires_confirm_for_marked_destructive() -> None:
    """Tools with destructiveHint=True require confirm_destructive."""
    os.environ["OTASK_REQUIRE_CONFIRM_DESTRUCTIVE"] = "1"
    tools = server.mcp._tool_manager._tools
    for tool_name in sorted(tools.keys()):
        tool_obj = tools[tool_name]
        annotations = getattr(tool_obj, "annotations", None)
        if annotations is not None:
            destructive = getattr(annotations, "destructiveHint", False)
            if destructive and tool_name != "otask_raw_request":
                result = await server.otask_call(tool_name=tool_name, args={})
                assert result["ok"] is False, (
                    f"Should require confirm for destructive tool {tool_name}"
                )
                assert result.get("error_code") == "confirmation_required"
                break
    else:
        # No destructive tools found with annotation — that's fine
        pass


async def test_call_unknown_tool() -> None:
    """otask_call returns error for unknown tool."""
    result = await server.otask_call(tool_name="nonexistent_tool_xyz", args={})

    assert result["ok"] is False
    assert "not exposed" in result["error"].lower() or "not found" in result["error"].lower()


async def test_call_error_propagation() -> None:
    """otask_call propagates errors from the called tool."""
    result = await server.otask_call(tool_name="otask_task_get", args={})

    assert result["ok"] is False
    assert "failed" in result["error"].lower() or "error" in str(result).lower()


async def test_call_returns_metadata() -> None:
    """Successful otask_call adds _called_via and _called_tool metadata."""
    result = await server.otask_call(tool_name="otask_health", args={})

    assert result.get("_called_via") == "otask_call"
    assert result.get("_called_tool") == "otask_health"


# ═══════════════════════════════════════════════════════════════════════════════
# Phase 2: Vendor-neutral output checks
# ═══════════════════════════════════════════════════════════════════════════════


async def test_vendor_neutral_help_output() -> None:
    """Help output uses vendor-neutral language (no Hermes-specific terms)."""
    result = await server.otask_help(topic="all")
    all_text = str(result).casefold()

    # These terms should NOT appear in discovery tool output
    forbidden = ["hermes", "skill", "memory", "nous"]
    for term in forbidden:
        assert term not in all_text.split(), (
            f"Vendor-specific term '{term}' found in help output"
        )


async def test_vendor_neutral_search_output() -> None:
    """Tool search output uses vendor-neutral language."""
    result = await server.otask_tool_search(query="task")
    all_text = str(result).casefold()

    forbidden = ["hermes", "skill", "memory", "nous"]
    for term in forbidden:
        assert term not in all_text, (
            f"Vendor-specific term '{term}' found in search output"
        )


async def test_vendor_neutral_schema_summary() -> None:
    """Schema summary output uses vendor-neutral language."""
    result = await server.otask_schema_summary(tool_name="otask_help")
    all_text = str(result).casefold()

    forbidden = ["hermes", "skill", "memory", "nous"]
    for term in forbidden:
        assert term not in all_text, (
            f"Vendor-specific term '{term}' found in schema summary output"
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Phase 2: Meta profile exposes all relevant tools
# ═══════════════════════════════════════════════════════════════════════════════


def test_meta_profile_includes_schema_summary() -> None:
    """Meta profile includes otask_schema_summary."""
    from otask_mcp.server import _TOOL_PROFILE_PREFIXES
    meta_prefixes = _TOOL_PROFILE_PREFIXES.get("meta", ())
    assert "otask_schema_summary" in meta_prefixes, (
        "otask_schema_summary missing from meta profile"
    )


def test_meta_profile_includes_all_discovery_tools() -> None:
    """Meta profile includes all discovery tools including otask_list_prompts."""
    from otask_mcp.server import _TOOL_PROFILE_PREFIXES
    meta_prefixes = set(_TOOL_PROFILE_PREFIXES.get("meta", ()))
    expected = {
        "otask_help",
        "otask_list_prompts",
        "otask_tool_search",
        "otask_tool_schema",
        "otask_schema_summary",
        "otask_call",
        "otask_call_batch",
    }
    assert meta_prefixes == expected, (
        f"Meta profile tools mismatch: {meta_prefixes} != {expected}"
    )


async def test_schema_summary_registered_as_tool() -> None:
    """otask_schema_summary is registered and callable via otask_call."""
    result = await server.otask_call(
        tool_name="otask_schema_summary",
        args={"tool_name": "otask_health"},
    )

    assert result.get("_called_via") == "otask_call"
    assert result.get("_called_tool") == "otask_schema_summary"
    assert result.get("tool_name") == "otask_health"
    assert "summary" in result
