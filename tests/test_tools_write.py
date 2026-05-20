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
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig


class FakeClient:
    def __init__(self, response: Any = None, error: OtaskAPIError | None = None) -> None:
        self.response = response if response is not None else {"ok": True, "id": 1}
        self.error = error
        self.requests: list[dict[str, Any]] = []
        self.closed = False

    def __enter__(self) -> "FakeClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.closed = True

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if self.error:
            raise self.error
        return self.response


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"config": OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="main")}
    clients: list[FakeClient] = []

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> FakeClient:
        client = FakeClient(response=state.get("response"), error=state.get("error"))
        clients.append(client)
        state["last_config"] = config
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    state["clients"] = clients
    return state


def last_request(state: dict[str, Any]) -> dict[str, Any]:
    return state["clients"][-1].requests[-1]


# ---------------------------------------------------------------------------
# task_create tests
# ---------------------------------------------------------------------------


def test_task_create_with_only_name_and_project_id(fake_setup: dict[str, Any]) -> None:
    """task_create works with only name + project_id (no board fields)."""
    fake_setup["response"] = {"ok": True, "id": 42, "slug": "new-task-42"}
    result = server.otask_task_create(name="Ship feature", project_id=5)

    assert result["ok"] is True
    assert result["task_slug"] == "new-task-42"
    assert result["task_url"] == "https://api.test/main/tasks/new-task-42"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/main/tasks/create"
    # board_id and board_column_id must NOT appear in the payload
    json_body = req["json"]
    assert "board_id" not in json_body
    assert "board_column_id" not in json_body
    assert json_body["name"] == "Ship feature"
    assert json_body["project_id"] == 5


def test_task_create_with_project_id_as_uuid_string(fake_setup: dict[str, Any]) -> None:
    """project_id accepts a UUID-like string and passes it through."""
    result = server.otask_task_create(name="Task with UUID", project_id="abc123-de45")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body["project_id"] == "abc123-de45"


def test_task_create_with_project_id_as_numeric_string(fake_setup: dict[str, Any]) -> None:
    """project_id accepts a numeric string and converts it to int."""
    result = server.otask_task_create(name="Task with numeric project", project_id="42")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body["project_id"] == 42
    assert isinstance(json_body["project_id"], int)


def test_task_create_posts_required_and_optional_fields_omitting_none(fake_setup: dict[str, Any]) -> None:
    """Full-featured call still works with board fields."""
    result = server.otask_task_create(
        name="Ship feature",
        board_column_id=10,
        board_id=20,
        end_at="2026-05-20",
        description="details",
        priority_id=None,
        custom_fields={"cf_1": "value"},
    )

    assert result == {"ok": True, "method": "POST", "endpoint": "/api/v1/ws/main/tasks/create", "data": {"ok": True, "id": 1}}
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/tasks/create",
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


def test_task_create_board_fields_omitted_when_not_provided(fake_setup: dict[str, Any]) -> None:
    """When no board_id/board_column_id/end_at are given, they are omitted from the API payload."""
    result = server.otask_task_create(name="Simple task")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple task"}


@pytest.mark.parametrize(
    "kwargs",
    [
        {},  # no name at all
        {"name": " "},  # blank name
        {"name": ""},  # empty name
    ],
)
def test_task_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    """Only 'name' is required; missing name returns a validation error."""
    result = server.otask_task_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/tasks/create"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


def test_task_create_no_longer_requires_board_fields(fake_setup: dict[str, Any]) -> None:
    """board_column_id, board_id, and end_at are no longer required."""
    result = server.otask_task_create(name="Task", comment="A note")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert "board_column_id" not in json_body
    assert "board_id" not in json_body
    assert "end_at" not in json_body
    assert json_body["name"] == "Task"
    assert json_body["comment"] == "A note"


def test_task_create_augments_response_with_slug_and_url(fake_setup: dict[str, Any]) -> None:
    """When the API returns a slug, the result includes task_slug and task_url."""
    fake_setup["response"] = {"id": 99, "slug": "my-task-99"}
    result = server.otask_task_create(name="Task with slug")

    assert result["ok"] is True
    assert result["task_slug"] == "my-task-99"
    assert result["task_url"] == "https://api.test/main/tasks/my-task-99"


def test_task_create_augments_response_with_nested_slug(fake_setup: dict[str, Any]) -> None:
    """When the API wraps slug inside data, it is still extracted."""
    fake_setup["response"] = {"data": {"id": 100, "slug": "nested-task"}}
    result = server.otask_task_create(name="Nested slug task")

    assert result["ok"] is True
    assert result["task_slug"] == "nested-task"


def test_task_create_no_slug_in_response(fake_setup: dict[str, Any]) -> None:
    """When API returns no slug, no task_slug or task_url is added."""
    fake_setup["response"] = {"id": 1, "message": "created"}
    result = server.otask_task_create(name="No slug")

    assert result["ok"] is True
    assert "task_slug" not in result
    assert "task_url" not in result


def test_task_create_auto_discovers_board_column_id(fake_setup: dict[str, Any]) -> None:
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

        def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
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
        result = server.otask_task_create(name="Auto board task", board_id=7)
    finally:
        server._get_client = original_get_client

    assert result["ok"] is True
    assert result["task_slug"] == "auto-task"
    # The POST body should have the auto-discovered column id
    post_req = multi_client.requests[-1]
    assert post_req["method"] == "POST"
    assert post_req["json"]["board_column_id"] == 101
    assert post_req["json"]["board_id"] == 7


def test_task_create_signature_does_not_accept_files(fake_setup: dict[str, Any]) -> None:
    with pytest.raises(TypeError):
        server.otask_task_create(
            name="Task",
            board_column_id=1,
            board_id=2,
            end_at="2026-05-20",
            files=[{"name": "attachment.txt"}],  # type: ignore[call-arg]
        )

    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# task_update tests
# ---------------------------------------------------------------------------


def test_task_update_posts_generic_json_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_update("task-1", json_body={"name": "New name", "priority_id": None, "done": False}, ws_slug="custom")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/custom/tasks/task-1/update"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/custom/tasks/task-1/update",
        "params": None,
        "json": {"name": "New name", "done": False},
    }


@pytest.mark.parametrize("json_body", [None, {}, {"name": None}])
def test_task_update_rejects_empty_body_before_client(fake_setup: dict[str, Any], json_body: dict[str, Any] | None) -> None:
    result = server.otask_task_update("task-1", json_body=json_body)

    assert result["ok"] is False
    assert result["error"] == "Task update body must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/tasks/task-1/update"
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# comments tests
# ---------------------------------------------------------------------------


def test_comments_list_posts_optional_body(fake_setup: dict[str, Any]) -> None:
    result = server.otask_comments_list("task-1", excepit_ids=[1, 2], comment_id=None)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/main/tasks/task-1/comments/get"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/tasks/task-1/comments/get",
        "params": None,
        "json": {"excepit_ids": [1, 2]},
    }


def test_comments_list_allows_empty_body(fake_setup: dict[str, Any]) -> None:
    result = server.otask_comments_list("task-1")

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {}


def test_comment_add_posts_text_and_parent(fake_setup: dict[str, Any]) -> None:
    result = server.otask_comment_add("task-1", comment="Looks good", parent_id=7)

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/main/tasks/task-1/comments/store"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/tasks/task-1/comments/store",
        "params": None,
        "json": {"comment": "Looks good", "parent_id": 7},
    }


@pytest.mark.parametrize("comment", [None, "", "   "])
def test_comment_add_rejects_empty_comment_before_client(fake_setup: dict[str, Any], comment: str | None) -> None:
    result = server.otask_comment_add("task-1", comment=comment)

    assert result["ok"] is False
    assert result["error"] == "comment must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/tasks/task-1/comments/store"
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
def test_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] == "POST"
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


def test_api_error_is_returned_with_endpoint_metadata(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=422, method="POST", path="/api/v1/ws/main/tasks/create", body={"message": "bad"})

    result = server.otask_task_create(name="Task", board_column_id=1, board_id=2, end_at="2026-05-20")

    assert result["ok"] is False
    assert result["error"] == "oTask API request failed"
    assert result["status_code"] == 422
    assert result["method"] == "POST"
    assert result["path"] == "/api/v1/ws/main/tasks/create"
    assert result["body"] == {"message": "bad"}
    assert result["endpoint"] == "/api/v1/ws/main/tasks/create"
