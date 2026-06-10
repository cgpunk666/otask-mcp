from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import FakeClient, last_request

# ---------------------------------------------------------------------------
# task_create tests
# ---------------------------------------------------------------------------


async def test_task_create_with_only_name_and_project_id(fake_setup: dict[str, Any]) -> None:
    """task_create works with only name + project_id (no board fields)."""
    fake_setup["response"] = {"ok": True, "id": 42, "slug": "new-task-42"}
    result = await server.otask_task_create(name="Ship feature", project_id=5)

    assert result["ok"] is True
    assert result["task_slug"] == "new-task-42"
    assert result["task_url"] == "https://api.test/00000000-0000-0000-0000-000000000001/tasks/new-task-42"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/create"
    # board_id and board_column_id must NOT appear in the payload
    json_body = req["json"]
    assert "board_id" not in json_body
    assert "board_column_id" not in json_body
    assert json_body["name"] == "Ship feature"
    assert json_body["project_id"] == 5


async def test_task_create_with_project_id_as_uuid_string(monkeypatch: pytest.MonkeyPatch) -> None:
    """project_id UUID slug is resolved to integer id before create."""

    projects_response = {
        "data": [{"id": 99, "slug": "abc123-de45-6789-abcd-ef0123456789", "name": "P"}]
    }
    create_response = {"ok": True, "id": 1, "slug": "task-1"}

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/panel/projects"):
                return projects_response
            return create_response

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(user="u", password="p", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = await server.otask_task_create(name="Task with UUID", project_id="abc123-de45-6789-abcd-ef0123456789")

    assert result["ok"] is True
    json_body = clients[-1].requests[-1]["json"]
    assert json_body["project_id"] == 99
    assert isinstance(json_body["project_id"], int)


async def test_task_create_with_project_id_as_numeric_string(fake_setup: dict[str, Any]) -> None:
    """project_id accepts a numeric string and converts it to int."""
    result = await server.otask_task_create(name="Task with numeric project", project_id="42")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body["project_id"] == 42
    assert isinstance(json_body["project_id"], int)


async def test_task_create_posts_required_and_optional_fields_omitting_none(fake_setup: dict[str, Any]) -> None:
    """Full-featured call still works with board fields."""
    result = await server.otask_task_create(
        name="Ship feature",
        board_column_id=10,
        board_id=20,
        end_at="2026-05-20",
        description="details",
        priority_id=None,
        custom_fields={"cf_1": "value"},
    )

    assert result == {"ok": True, "method": "POST", "endpoint": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/create", "data": {"ok": True, "id": 1}}
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/create",
        "params": None,
        "json": {
            "name": "Ship feature",
            "board_column_id": 10,
            "board_id": 20,
            "end_at": "2026-05-20",
            "description": "details",
            "custom_fields": {"cf_1": "value"},
        },
    }


async def test_task_create_board_fields_omitted_when_not_provided(fake_setup: dict[str, Any]) -> None:
    """When no board_id/board_column_id/end_at are given, they are omitted from the API payload."""
    result = await server.otask_task_create(name="Simple task")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple task"}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": " "},  # blank name
        {"name": ""},  # empty name
    ],
)
async def test_task_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    """Only 'name' is required; blank/empty name returns a validation error."""
    result = await server.otask_task_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/create"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_task_create_no_longer_requires_board_fields(fake_setup: dict[str, Any]) -> None:
    """board_column_id, board_id, and end_at are no longer required."""
    result = await server.otask_task_create(name="Task", comment="A note")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert "board_column_id" not in json_body
    assert "board_id" not in json_body
    assert "end_at" not in json_body
    assert json_body["name"] == "Task"
    assert json_body["comment"] == "A note"


async def test_task_create_augments_response_with_slug_and_url(fake_setup: dict[str, Any]) -> None:
    """When the API returns a slug, the result includes task_slug and task_url."""
    fake_setup["response"] = {"id": 99, "slug": "my-task-99"}
    result = await server.otask_task_create(name="Task with slug")

    assert result["ok"] is True
    assert result["task_slug"] == "my-task-99"
    assert result["task_url"] == "https://api.test/00000000-0000-0000-0000-000000000001/tasks/my-task-99"


async def test_task_create_augments_response_with_nested_slug(fake_setup: dict[str, Any]) -> None:
    """When the API wraps slug inside data, it is still extracted."""
    fake_setup["response"] = {"data": {"id": 100, "slug": "nested-task"}}
    result = await server.otask_task_create(name="Nested slug task")

    assert result["ok"] is True
    assert result["task_slug"] == "nested-task"


async def test_task_create_augments_response_with_task_wrapper(fake_setup: dict[str, Any]) -> None:
    """Live API shape: success envelope with data.task.slug."""
    fake_setup["response"] = {
        "success": True,
        "data": {"task": {"id": 611326, "slug": "338db0dc-08df-4f72-9447-0ac5b2f50068"}},
    }
    result = await server.otask_task_create(name="Wrapped task")

    assert result["ok"] is True
    assert result["task_slug"] == "338db0dc-08df-4f72-9447-0ac5b2f50068"


async def test_task_create_no_slug_in_response(fake_setup: dict[str, Any]) -> None:
    """When API returns no slug, no task_slug or task_url is added."""
    fake_setup["response"] = {"id": 1, "message": "created"}
    result = await server.otask_task_create(name="No slug")

    assert result["ok"] is True
    assert "task_slug" not in result
    assert "task_url" not in result


async def test_task_create_auto_discovers_board_column_id(fake_setup: dict[str, Any]) -> None:
    """When board_id is given without board_column_id, auto-discovery is attempted."""
    # The first FakeClient call will be for auto-discovery (GET boards),
    # the second for task creation (POST).
    # We need the auto-discovery to return a board with columns.
    call_count = [0]

    def make_response(*args, **kwargs):
        pass  # unused

    # We need to control both client calls. Set up a multi-response client.
    class MultiResponseClient:
        def __init__(self) -> None:
            self.requests: list[dict[str, Any]] = []
            self.closed = False

        def __enter__(self) -> "MultiResponseClient":
            return self

        def __exit__(self, *exc_info: object) -> None:
            self.closed = True

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            call_count[0] += 1
            if call_count[0] == 1:
                # Auto-discovery: return a board with columns
                return {
                    "boards": [
                        {"id": 7, "columns": [{"id": 101, "name": "To Do"}, {"id": 102, "name": "Done"}]},
                    ]
                }
            return {"id": 50, "slug": "auto-task"}

    multi_client = MultiResponseClient()
    fake_setup["clients"].append(multi_client)

    # Patch _get_client to return our multi-response client
    original_get_client = server._get_client

    def patched_get_client(config):
        return multi_client

    server._get_client = patched_get_client
    try:
        result = await server.otask_task_create(name="Auto board task", board_id=7)
    finally:
        server._get_client = original_get_client

    assert result["ok"] is True
    assert result["task_slug"] == "auto-task"
    # The POST body should have the auto-discovered column id
    post_req = multi_client.requests[-1]
    assert post_req["method"] == "POST"
    assert post_req["json"]["board_column_id"] == 101
    assert post_req["json"]["board_id"] == 7


async def test_task_create_signature_does_not_accept_files(fake_setup: dict[str, Any]) -> None:
    with pytest.raises(TypeError):
        await server.otask_task_create(
            name="Task",
            board_column_id=1,
            board_id=2,
            end_at="2026-05-20",
            files=[{"name": "attachment.txt"}],  # type: ignore[call-arg]
        )

    assert fake_setup["clients"] == []


async def test_task_create_with_performers(fake_setup: dict[str, Any]) -> None:
    """task_create includes performers in the API body when provided."""
    fake_setup["response"] = {"ok": True, "id": 55, "slug": "task-perf-55"}
    result = await server.otask_task_create(name="Assigned task", performers=[10, 20])

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body["performers"] == [10, 20]


async def test_task_create_without_performers(fake_setup: dict[str, Any]) -> None:
    """task_create omits performers from the body when not provided."""
    result = await server.otask_task_create(name="Unassigned task")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert "performers" not in json_body


async def test_task_create_with_empty_performers(fake_setup: dict[str, Any]) -> None:
    """task_create omits performers from the body when given an empty list."""
    result = await server.otask_task_create(name="Empty performers", performers=[])

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert "performers" not in json_body


# ---------------------------------------------------------------------------
# task_update tests
# ---------------------------------------------------------------------------


async def test_task_update_posts_generic_json_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_update("task-1", json_body={"name": "New name", "priority_id": None, "done": False}, ws_slug="00000000-0000-0000-0000-000000000003")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000003/tasks/task-1/update"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000003/tasks/task-1/update"
    assert req["params"] is None
    assert req["json"]["name"] == "New name"
    assert "priority_id" not in req["json"]


async def test_task_update_partial_json_body_without_name_merges_existing_name(monkeypatch: pytest.MonkeyPatch) -> None:
    class TaskUpdateClient:
        def __init__(self, config: OtaskConfig | None = None) -> None:
            self.requests: list[dict[str, Any]] = []

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if method == "GET" and path.endswith("/tasks/task-1"):
                return {
                    "id": 1,
                    "name": "Existing task",
                    "project": {"id": 99},
                    "board_id": 58424,
                    "board_column_id": 299686,
                    "performers": [{"id": 10977}],
                }
            return {"ok": True}

    config = OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")
    client = TaskUpdateClient(config)
    monkeypatch.setattr(server, "_config_factory", lambda: config)
    monkeypatch.setattr(server, "_client_factory", lambda _cfg=None: client)

    result = await server.otask_task_update("task-1", json_body={"priority_id": 2})

    assert result["ok"] is True
    update_req = [r for r in client.requests if r["method"] == "POST" and r["path"].endswith("/tasks/task-1/update")][0]
    assert update_req["json"]["name"] == "Existing task"
    assert update_req["json"]["priority_id"] == 2


@pytest.mark.parametrize("json_body", [None, {}, {"name": None}])
async def test_task_update_rejects_empty_body_before_client(fake_setup: dict[str, Any], json_body: dict[str, Any] | None) -> None:
    result = await server.otask_task_update("task-1", json_body=json_body)

    assert result["ok"] is False
    assert result["error"] == "Task update body must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-1/update"
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# comments tests
# ---------------------------------------------------------------------------


async def test_comments_list_posts_optional_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_comments_list("task-1", excepit_ids=[1, 2], comment_id=None)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-1/comments/get"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-1/comments/get",
        "params": None,
        "json": {"excepit_ids": [1, 2]},
    }


async def test_comments_list_allows_empty_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_comments_list("task-1")

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {}


async def test_comment_add_posts_text_and_parent(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_comment_add("task-1", comment="Looks good", parent_id=7)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-1/comments/store"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-1/comments/store",
        "params": None,
        "json": {"comment": "Looks good", "parent_id": 7},
    }


@pytest.mark.parametrize("comment", [None, "", "   "])
async def test_comment_add_rejects_empty_comment_before_client(fake_setup: dict[str, Any], comment: str | None) -> None:
    result = await server.otask_comment_add("task-1", comment=comment)

    assert result["ok"] is False
    assert result["error"] == "comment must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/task-1/comments/store"
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# cross-cutting tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_task_create, {"name": "Task"}, "/api/v1/ws/{ws_slug}/tasks/create"),
        (server.otask_task_update, {"task_slug": "task-1", "json_body": {"name": "Updated"}}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"),
        (server.otask_comments_list, {"task_slug": "task-1"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/get"),
        (server.otask_comment_add, {"task_slug": "task-1", "comment": "Hi"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/comments/store"),
    ],
)
async def test_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = await tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] == "POST"
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


async def test_api_error_is_returned_with_endpoint_metadata(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=422, method="POST", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/create", body={"message": "bad"})

    result = await server.otask_task_create(name="Task", board_column_id=1, board_id=2, end_at="2026-05-20")

    assert result["ok"] is False
    assert result["error"] == "oTask API request failed"
    assert result["status_code"] == 422
    assert result["method"] == "POST"
    assert result["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/create"
    assert result["body"] == {"message": "bad"}
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/create"


# ---------------------------------------------------------------------------
# otask_task_interval_add tests
# ---------------------------------------------------------------------------


async def test_task_interval_add_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_interval_add(
        task_slug="abc-1",
        start_at="2025-01-01T09:00:00",
        end_at="2025-01-01T17:00:00",
        comment="Manual entry",
        user_id=10,
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/intervals"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/intervals"
    assert req["json"] == {
        "user_id": 10,
        "date": "2025-01-01",
        "seconds": 28800,
        "comment": "Manual entry",
    }


async def test_task_interval_add_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_interval_add(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/intervals"


async def test_task_interval_add_omits_none_fields(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_interval_add(
        task_slug="abc-1",
        start_at="2025-01-01T09:00:00",
        user_id=10,
    )

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"user_id": 10, "date": "2025-01-01"}


async def test_task_interval_add_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=422, method="POST", path="/t", message="Validation error")
    result = await server.otask_task_interval_add(task_slug="abc-1")

    assert result["ok"] is False
    assert "Validation error" in result["error"]


# ---------------------------------------------------------------------------
# otask_task_file_upload tests
# ---------------------------------------------------------------------------


async def test_task_file_upload_uses_expected_endpoint(fake_setup: dict[str, Any], tmp_path: Any) -> None:
    from pathlib import Path

    test_file = Path(tmp_path) / "doc.txt"
    test_file.write_text("hello")

    result = await server.otask_task_file_upload(task_slug="abc-1", file_path=str(test_file))

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/files/upload"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/files/upload"
    assert req["files"] is not None


async def test_task_file_upload_validates_file_exists(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_file_upload(task_slug="abc-1", file_path="/no/such/file.txt")

    assert result["ok"] is False
    assert "File not found" in result["error"]


async def test_task_file_upload_uses_explicit_workspace(fake_setup: dict[str, Any], tmp_path: Any) -> None:
    from pathlib import Path

    test_file = Path(tmp_path) / "report.csv"
    test_file.write_text("a,b")

    result = await server.otask_task_file_upload(task_slug="abc-1", file_path=str(test_file), ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/files/upload"


# ---------------------------------------------------------------------------
# otask_task_delete tests
# ---------------------------------------------------------------------------


async def test_task_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_delete(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/destroy"
    req = last_request(fake_setup)
    assert req["method"] == "DELETE"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/destroy"


async def test_task_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_delete(task_slug="abc-1", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/destroy"


async def test_task_delete_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=404, method="DELETE", path="/t", message="Not found")
    result = await server.otask_task_delete(task_slug="abc-1")

    assert result["ok"] is False
    assert "Not found" in result["error"]


# ---------------------------------------------------------------------------
# task write tools — missing ws_slug
# ---------------------------------------------------------------------------


async def test_task_operation_write_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_task_interval_add, {"task_slug": "abc-1"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals"),
        (server.otask_task_file_upload, {"task_slug": "abc-1", "file_path": "/no/such/file"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload"),
        (server.otask_task_delete, {"task_slug": "abc-1"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/destroy"),
    ]

    for tool, args, endpoint in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
        assert result["endpoint"] == endpoint

# ---------------------------------------------------------------------------
# otask_task_move tests
# ---------------------------------------------------------------------------


async def test_task_move_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"ok": True, "id": 1}
    result = await server.otask_task_move(task_slug="abc-1", board_column_id=5)

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/update"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/update"
    assert req["json"] == {"board_column_id": 5}


async def test_task_move_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"ok": True, "id": 1}
    result = await server.otask_task_move(task_slug="abc-1", board_column_id=3, ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/tasks/abc-1/update"


async def test_task_move_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=422, method="POST", path="/t", message="Bad column")
    result = await server.otask_task_move(task_slug="abc-1", board_column_id=99)

    assert result["ok"] is False
    assert "Bad column" in result["error"]


async def test_task_move_fallback_uses_minimal_update_body(monkeypatch: pytest.MonkeyPatch) -> None:
    """On 404 from /move, fallback update must not overwrite name/priority (#023)."""
    subtask = {
        "id": 2,
        "slug": "sub-1",
        "title": "Subtask title",
        "name": "Subtask title",
        "priority_id": 2,
        "board_id": 10,
        "project_id": 20,
        "parent_id": 1,
        "performers": [],
        "task": {
            "id": 1,
            "slug": "parent-1",
            "name": "Parent title",
            "priority_id": 1,
        },
    }

    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/move") and method == "POST":
                raise OtaskAPIError(status_code=404, method="POST", path=path, message="Not found")
            if path.endswith("/tasks/sub-1") and method == "GET":
                return {"success": True, "data": subtask}
            if path.endswith("/update") and method == "POST":
                return {"ok": True, "id": 2}
            raise AssertionError(f"Unexpected request: {method} {path}")

    clients: list[RoutingClient] = []
    cfg = OtaskConfig(
        user="u",
        password="p",
        base_url="https://api.test",
        default_ws_slug="00000000-0000-0000-0000-000000000001",
    )
    monkeypatch.setattr(server, "_config_factory", lambda: cfg)
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient()) or clients[-1],
    )

    result = await server.otask_task_move(task_slug="sub-1", board_column_id=99)

    assert result["ok"] is True
    assert result.get("fallback") is True
    update_req = next(r for r in clients[0].requests if r["path"].endswith("/update"))
    assert update_req["json"] == {
        "board_column_id": 99,
        "name": "Subtask title",
        "priority_id": 2,
        "board_id": 10,
        "project_id": 20,
    }
    assert update_req["json"]["name"] != "Parent title"


# ---------------------------------------------------------------------------
# otask_task_set_parent tests
# ---------------------------------------------------------------------------


async def test_task_set_parent_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"ok": True, "id": 1}
    result = await server.otask_task_set_parent(task_slug="sub-1", parent_slug="parent-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/sub-1/parent"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/sub-1/parent"
    assert req["json"] == {"parent_id": 1}


async def test_task_set_parent_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"ok": True, "id": 1}
    result = await server.otask_task_set_parent(task_slug="sub-1", parent_slug="parent-1", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/tasks/sub-1/parent"


# ---------------------------------------------------------------------------
# otask_task_set_reminder tests
# ---------------------------------------------------------------------------


async def test_task_set_reminder_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"ok": True, "id": 1}
    result = await server.otask_task_set_reminder(task_slug="abc-1", remind_at="2025-06-15T09:00:00Z")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/reminder"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/abc-1/reminder"
    assert req["data"] == {"date": "15.06.2025", "time": "09:00"}
    assert req.get("json") is None


async def test_task_set_reminder_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"ok": True, "id": 1}
    result = await server.otask_task_set_reminder(task_slug="abc-1", remind_at="2025-06-15T09:00:00Z", ws_slug="00000000-0000-0000-0000-000000000014")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tasks/abc-1/reminder"


async def test_task_set_reminder_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=400, method="POST", path="/t", message="Invalid date")
    result = await server.otask_task_set_reminder(task_slug="abc-1", remind_at="not-a-date")

    assert result["ok"] is False
    assert "Invalid date" in result["error"]


# ---------------------------------------------------------------------------
# Task meta-operation write tools: missing ws_slug guard
# ---------------------------------------------------------------------------


async def test_task_meta_write_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_task_move, {"task_slug": "abc-1", "board_column_id": 1}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/move"),
        (server.otask_task_set_parent, {"task_slug": "sub-1", "parent_slug": "parent-1"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/parent"),
        (server.otask_task_set_reminder, {"task_slug": "abc-1", "remind_at": "2025-06-15T09:00:00Z"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/reminder"),
    ]

    for tool, args, endpoint in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
        assert result["endpoint"] == endpoint
        assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# task_create_subtask tests
# ---------------------------------------------------------------------------


async def test_create_subtask_success(fake_setup: dict[str, Any]) -> None:
    """Full success: create child + resolve parent + link."""
    call_count = [0]

    class MultiClient:
        def __init__(self) -> None:
            self.requests: list[dict[str, Any]] = []
            self.closed = False

        def __enter__(self) -> "MultiClient":
            return self

        def __exit__(self, *a: object) -> None:
            self.closed = True

        async def request(self, method: str, path: str, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, **kwargs})
            call_count[0] += 1
            if call_count[0] == 1:
                # GET parent (for project inheritance) → return parent with project
                return {"id": 10, "slug": "parent-1", "project_id": 5}
            if call_count[0] == 2:
                # POST create → child task
                return {"id": 20, "slug": "child-1", "name": "Sub task"}
            if call_count[0] == 3:
                # GET parent again (resolve slug→id for linking)
                return {"id": 10, "slug": "parent-1"}
            # POST link parent
            return {"ok": True}

    mc = MultiClient()
    original = server._get_client

    def patched(config: Any) -> MultiClient:
        return mc

    server._get_client = patched
    try:
        result = await server.otask_task_create_subtask(
            name="Sub task", parent_slug="parent-1"
        )
    finally:
        server._get_client = original

    assert result["ok"] is True
    assert result["data"]["parent_linked"] is True
    assert result["data"]["parent_slug"] == "parent-1"
    assert result["data"]["child"]["slug"] == "child-1"
    assert result["data"]["child"]["name"] == "Sub task"
    assert result["_meta"]["project_inherited"] is True


async def test_create_subtask_missing_parent_slug(fake_setup: dict[str, Any]) -> None:
    """parent_slug is required — should return validation error."""
    result = await server.otask_task_create_subtask(name="Sub task")
    assert result["ok"] is False
    assert "parent_slug" in result.get("error", "")
    assert "parent_slug" in result.get("missing_fields", [])


async def test_create_subtask_inherits_project(fake_setup: dict[str, Any]) -> None:
    """When project_id not given, it is inherited from parent task."""
    call_count = [0]

    class MultiClient:
        def __init__(self) -> None:
            self.requests: list[dict[str, Any]] = []
            self.closed = False

        def __enter__(self) -> "MultiClient":
            return self

        def __exit__(self, *a: object) -> None:
            self.closed = True

        async def request(self, method: str, path: str, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, **kwargs})
            call_count[0] += 1
            if call_count[0] == 1:
                # GET parent → nested project structure
                return {"data": {"project": {"id": 99}, "id": 10}}
            if call_count[0] == 2:
                # POST create → verify project_id was inherited
                return {"id": 30, "slug": "child-2"}
            if call_count[0] == 3:
                # GET resolve parent
                return {"id": 10}
            return {"ok": True}

    mc = MultiClient()
    original = server._get_client

    def patched(config: Any) -> MultiClient:
        return mc

    server._get_client = patched
    try:
        result = await server.otask_task_create_subtask(
            name="Inherited sub", parent_slug="parent-2"
        )
    finally:
        server._get_client = original

    assert result["ok"] is True
    assert result["data"]["parent_linked"] is True
    assert result["_meta"]["project_inherited"] is True
    # Verify the create POST body included project_id=99
    create_req = mc.requests[1]
    assert create_req["method"] == "POST"
    assert create_req["json"]["project_id"] == 99


async def test_create_subtask_create_ok_link_fails(fake_setup: dict[str, Any]) -> None:
    """Task created successfully but parent linking fails → partial success."""
    call_count = [0]

    class MultiClient:
        def __init__(self) -> None:
            self.requests: list[dict[str, Any]] = []
            self.closed = False

        def __enter__(self) -> "MultiClient":
            return self

        def __exit__(self, *a: object) -> None:
            self.closed = True

        async def request(self, method: str, path: str, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, **kwargs})
            call_count[0] += 1
            if call_count[0] == 1:
                # GET parent (inherit) → simple
                return {"id": 10, "project_id": 5}
            if call_count[0] == 2:
                # POST create → success
                return {"id": 40, "slug": "child-3", "name": "Orphan"}
            if call_count[0] == 3:
                # GET resolve parent → success
                return {"id": 10}
            # POST link → failure
            raise OtaskAPIError(status_code=500, method="POST", path="/link")

    mc = MultiClient()
    original = server._get_client

    def patched(config: Any) -> MultiClient:
        return mc

    server._get_client = patched
    try:
        result = await server.otask_task_create_subtask(
            name="Orphan", parent_slug="parent-3"
        )
    finally:
        server._get_client = original

    assert result["ok"] is True
    assert result["data"]["parent_linked"] is False
    assert result["data"]["child"]["slug"] == "child-3"
    assert "could not link" in result["data"]["error"]
