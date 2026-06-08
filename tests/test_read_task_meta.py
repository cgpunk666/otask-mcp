from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# otask_task_timer_start tests
# ---------------------------------------------------------------------------


async def test_task_timer_start_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_timer_start(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/start-timer"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/start-timer"


async def test_task_timer_start_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_timer_start(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/tasks/abc-1/start-timer"


async def test_task_timer_start_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=404, method="POST", path="/t", message="Not found")
    result = await server.otask_task_timer_start(task_slug="abc-1")

    assert result["ok"] is False
    assert "Not found" in result["error"]


# ---------------------------------------------------------------------------
# otask_task_timer_stop tests
# ---------------------------------------------------------------------------


async def test_task_timer_stop_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_timer_stop(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/stop-timer"


async def test_task_timer_stop_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_timer_stop(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/stop-timer"


# ---------------------------------------------------------------------------
# otask_task_intervals tests
# ---------------------------------------------------------------------------


async def test_task_intervals_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_intervals(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/intervals/get"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/intervals/get"


async def test_task_intervals_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_intervals(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000018")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000018/tasks/abc-1/intervals/get"


# ---------------------------------------------------------------------------
# otask_task_files_list tests
# ---------------------------------------------------------------------------


async def test_task_files_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_files_list(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/files/get"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/files/get"


async def test_task_files_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_files_list(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/files/get"


# ---------------------------------------------------------------------------
# otask_task_calendar tests
# ---------------------------------------------------------------------------


async def test_task_calendar_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_calendar(date_from="2025-01-01", date_to="2025-01-07")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/calendar"
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/calendar"
    assert req["params"] == {"date_from": "2025-01-01", "date_to": "2025-01-07"}


async def test_task_calendar_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_calendar(ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/calendar"


async def test_task_calendar_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_calendar()

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["params"] is None


# ---------------------------------------------------------------------------
# task timer / intervals / files / calendar — missing ws_slug
# ---------------------------------------------------------------------------


async def test_task_operation_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_task_timer_start, {"task_slug": "abc-1"}),
        (server.otask_task_timer_stop, {"task_slug": "abc-1"}),
        (server.otask_task_intervals, {"task_slug": "abc-1"}),
        (server.otask_task_files_list, {"task_slug": "abc-1"}),
        (server.otask_task_calendar, {}),
    ]

    for tool, args in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert fake_setup["clients"] == []
# ---------------------------------------------------------------------------
# otask_task_duplicate tests
# ---------------------------------------------------------------------------


async def test_task_duplicate_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_duplicate(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/duplicate"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/duplicate"


async def test_task_duplicate_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_duplicate(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/tasks/abc-1/duplicate"


async def test_task_duplicate_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=404, method="POST", path="/t", message="Not found")
    result = await server.otask_task_duplicate(task_slug="abc-1")

    assert result["ok"] is False
    assert "Not found" in result["error"]


# ---------------------------------------------------------------------------
# otask_task_archive tests
# ---------------------------------------------------------------------------


async def test_task_archive_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_archive(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/in-archive"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/in-archive"


async def test_task_archive_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_archive(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/in-archive"


# ---------------------------------------------------------------------------
# otask_task_remove_reminder tests
# ---------------------------------------------------------------------------


async def test_task_remove_reminder_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_remove_reminder(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/reminder"
    req = last_request(fake_setup)
    assert req["method"] == "DELETE"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/reminder"


async def test_task_remove_reminder_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_remove_reminder(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/tasks/abc-1/reminder"


# ---------------------------------------------------------------------------
# otask_task_month_calendar tests
# ---------------------------------------------------------------------------


async def test_task_month_calendar_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_month_calendar(month="2025-06")

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/month-calendar"
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/month-calendar"
    assert req["params"] == {"month": "2025-06"}


async def test_task_month_calendar_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_month_calendar(month="2025-01", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/month-calendar"


# ---------------------------------------------------------------------------
# otask_kanban_list tests
# ---------------------------------------------------------------------------


async def test_kanban_list_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_kanban_list()

    assert result["ok"] is True
    assert result["method"] == "GET"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/kanbans"
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/kanbans"


async def test_kanban_list_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_kanban_list(ws_slug="00000000-0000-0000-0000-000000000018")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000018/kanbans"


# ---------------------------------------------------------------------------
# Task meta-operation read tools: missing ws_slug guard
# ---------------------------------------------------------------------------


async def test_task_meta_read_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_task_duplicate, {"task_slug": "abc-1"}),
        (server.otask_task_archive, {"task_slug": "abc-1"}),
        (server.otask_task_remove_reminder, {"task_slug": "abc-1"}),
        (server.otask_task_month_calendar, {"month": "2025-06"}),
        (server.otask_kanban_list, {}),
    ]

    for tool, args in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert "ws_slug is required" in result["error"]
        assert fake_setup["clients"] == []


# Task set_parent: resolves parent_slug to parent_id
# ---------------------------------------------------------------------------


async def test_task_set_parent_with_parent_id_sends_int(fake_setup: dict[str, Any]) -> None:
    """When parent_id is provided directly, body should contain {"parent_id": <int>}."""
    result = await server.otask_task_set_parent(task_slug="child-1", parent_id=42)

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"parent_id": 42}


async def test_task_set_parent_with_parent_slug_resolves_to_id(fake_setup: dict[str, Any]) -> None:
    """When parent_slug is given, tool should GET the parent task to resolve its id."""
    # The response is returned for both the GET (resolve) and POST (set parent) calls.
    fake_setup["response"] = {"id": 99, "name": "Parent task"}

    result = await server.otask_task_set_parent(task_slug="child-1", parent_slug="parent-slug")

    assert result["ok"] is True
    # Two clients are created: one for GET (resolve slug), one for POST (set parent)
    clients = fake_setup["clients"]
    assert len(clients) >= 2
    get_client = clients[-2]
    post_client = clients[-1]
    assert len(get_client.requests) == 1
    assert get_client.requests[0]["method"] == "GET"
    assert "parent-slug" in get_client.requests[0]["path"]
    assert len(post_client.requests) == 1
    assert post_client.requests[0]["method"] == "POST"
    assert post_client.requests[0]["json"] == {"parent_id": 99}


async def test_task_set_parent_with_digit_slug_uses_as_id(fake_setup: dict[str, Any]) -> None:
    """A digit-only parent_slug should be treated as an id without a GET lookup."""
    result = await server.otask_task_set_parent(task_slug="child-1", parent_slug="55")

    assert result["ok"] is True
    client = fake_setup["clients"][-1]
    # Only one request — no lookup needed
    assert len(client.requests) == 1
    assert client.requests[0]["json"] == {"parent_id": 55}


async def test_task_set_parent_with_neither_returns_error(fake_setup: dict[str, Any]) -> None:
    """When neither parent_slug nor parent_id is provided, return a validation error."""
    result = await server.otask_task_set_parent(task_slug="child-1")

    assert result["ok"] is False
    assert "required" in result["error"]


# ---------------------------------------------------------------------------
# otask_task_patch tests
# ---------------------------------------------------------------------------


async def test_task_patch_merge_true_gets_then_posts_merged_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    """merge=True: GET current task, merge provided fields, POST complete body."""
    responses = [
        # 1st request: GET current task
        {
            "data": {
                "id": 7,
                "slug": "task-7",
                "name": "Old name",
                "description": "Old desc",
                "end_at": "2026-05-20T12:00:00Z",
                "priority": {"id": 2, "name": "Medium"},
                "performers": [{"id": 10117, "full_name": "Alice"}, {"id": 42, "full_name": "Bob"}],
                "project": {"id": 3, "name": "Project X"},
                "board_id": 10,
                "board_column": {"id": 5, "name": "In Progress"},
            }
        },
        # 2nd request: POST update with merged body
        {"data": {"id": 7, "slug": "task-7", "name": "New name"}, "success": True},
    ]

    class SequenceClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.calls: list[dict[str, Any]] = []

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.calls.append({"method": method, "path": path, "params": params, **kwargs})
            return responses[len(self.calls) - 1]

        def close(self) -> None:
            return None

    created: list[SequenceClient] = []
    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")

    def config_factory() -> OtaskConfig:
        return config

    def client_factory(cfg: OtaskConfig | None = None) -> SequenceClient:
        client = SequenceClient(cfg)
        created.append(client)
        return client

    server._reset_shared_client()
    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", client_factory)

    task_patch = getattr(server, "otask_task_patch")
    result = await task_patch(
        task_slug="task-7",
        name="New name",
        priority_id=3,
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-7/update"

    # Should have made two requests: GET then POST
    assert len(created[0].calls) == 2

    # First call: GET current task
    get_call = created[0].calls[0]
    assert get_call["method"] == "GET"
    assert get_call["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-7"

    # Second call: POST update with merged body
    post_call = created[0].calls[1]
    assert post_call["method"] == "POST"
    assert post_call["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-7/update"
    post_body = post_call["json"]

    # Overridden fields
    assert post_body["name"] == "New name"
    assert post_body["priority_id"] == 3

    # Preserved from current task
    assert post_body["description"] == "Old desc"
    assert post_body["end_at"] == "2026-05-20T12:00:00Z"
    assert post_body["performers"] == [10117, 42]
    assert post_body["board_column_id"] == 5
    assert post_body["project_id"] == 3
    assert post_body["board_id"] == 10

    # _meta checks
    assert result["_meta"]["merge"] is True
    assert sorted(result["_meta"]["changed_fields"]) == ["name", "priority_id"]
    assert result["_meta"]["previous_values"]["name"] == "Old name"
    assert result["_meta"]["previous_values"]["priority_id"] == 2

    server._reset_shared_client()


async def test_task_patch_merge_false_posts_only_provided_fields(fake_setup: dict[str, Any]) -> None:
    """merge=False: POST only the provided fields, no GET."""
    task_patch = getattr(server, "otask_task_patch")
    result = await task_patch(
        task_slug="abc-1",
        name="Updated name",
        description="New desc",
        merge=False,
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/update"

    # Only one POST request (no GET)
    client = fake_setup["clients"][-1]
    assert len(client.requests) == 1
    assert client.requests[0]["method"] == "POST"
    assert client.requests[0]["json"] == {"name": "Updated name", "description": "New desc"}

    # _meta checks
    assert result["_meta"]["merge"] is False
    assert sorted(result["_meta"]["changed_fields"]) == ["description", "name"]
    assert "previous_values" not in result["_meta"]


async def test_task_patch_no_fields_returns_validation_error(fake_setup: dict[str, Any]) -> None:
    """No updatable fields provided → validation error."""
    task_patch = getattr(server, "otask_task_patch")
    result = await task_patch(task_slug="abc-1")

    assert result["ok"] is False
    assert "At least one field" in result["error"]
    assert result["method"] == "POST"

    # No client should have been created (validation fails before _get_client)
    assert len(fake_setup["clients"]) == 0


async def test_task_patch_merge_true_includes_changed_fields_and_previous_values(fake_setup: dict[str, Any]) -> None:
    """merge=True returns _meta with changed_fields and previous_values."""
    # First request (GET) returns current task
    # Second request (POST) returns updated task
    fake_setup["response"] = {
        "data": {
            "id": 5,
            "slug": "task-5",
            "name": "Original",
            "description": "Old description",
            "end_at": "2026-06-01T00:00:00Z",
            "priority": {"id": 1, "name": "Low"},
            "performers": [{"id": 10, "full_name": "User A"}],
        }
    }

    task_patch = getattr(server, "otask_task_patch")
    result = await task_patch(
        task_slug="task-5",
        end_at="2026-06-15T00:00:00Z",
        performers=[10, 20],
    )

    assert result["ok"] is True
    meta = result["_meta"]
    assert meta["merge"] is True
    assert sorted(meta["changed_fields"]) == ["end_at", "performers"]
    assert meta["previous_values"]["end_at"] == "2026-06-01T00:00:00Z"
    assert meta["previous_values"]["performers"] == [{"id": 10, "full_name": "User A"}]


async def test_task_patch_missing_ws_returns_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing workspace slug → _missing_ws_error."""
    config = OtaskConfig(user="user", password="pw", base_url="https://api.test")
    monkeypatch.setattr(server, "_config_factory", lambda: config)

    task_patch = getattr(server, "otask_task_patch")
    result = await task_patch(task_slug="abc-1", name="test")

    assert result["ok"] is False
    assert "ws_slug is required" in result["error"]


# ── otask_help tests ─────────────────────────────────────────────────────────


async def test_help_exact_topic() -> None:
    result = await server.otask_help(topic="payments")

    assert result.get("ok") is True
    assert result["topic"] == "payments"
    assert result["guide"]["summary"] == "List, create, and analyze payments."
    assert "otask_payments_list" in result["guide"]["tools"]
    assert len(result["guide"]["tips"]) >= 1
    assert "payments" in result["available_topics"]


async def test_help_exact_topic_normalizes_whitespace() -> None:
    result = await server.otask_help(topic="  Create Subtask  ")

    assert result["topic"] == "create-subtask"
    assert result["guide"]["summary"] == "Create a subtask under an existing parent task."


async def test_help_all_topics() -> None:
    result = await server.otask_help(topic="all")

    assert result["topic"] == "all"
    assert len(result["guide"]) >= 10
    # Each entry has summary and tools
    for name, entry in result["guide"].items():
        assert "summary" in entry
        assert "tools" in entry
    assert result["available_topics"] == list(result["guide"].keys())


async def test_help_fuzzy_match() -> None:
    result = await server.otask_help(topic="board")

    # "board" is a substring of "boards"
    assert result["topic"] == "boards"
    assert result["guide"]["summary"] == "Work with kanban boards and columns."
    assert "otask_board_snapshot" in result["guide"]["tools"]


async def test_help_fuzzy_match_reverse() -> None:
    # A longer input that contains a topic key as substring
    result = await server.otask_help(topic="crm-deal-flow")

    assert result["topic"] == "crm-deal"
    assert result["guide"] is not None


async def test_help_unknown_returns_available() -> None:
    result = await server.otask_help(topic="nonexistent-xyz")

    assert result["topic"] == "nonexistent-xyz"
    assert result["guide"] is None
    assert len(result["available_topics"]) >= 10
    assert "payments" in result["available_topics"]
    assert "boards" in result["available_topics"]


