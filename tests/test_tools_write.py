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


def test_task_create_posts_required_and_optional_fields_omitting_none(fake_setup: dict[str, Any]) -> None:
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


@pytest.mark.parametrize(
    "kwargs,missing",
    [
        ({"board_column_id": 1, "board_id": 2, "end_at": "2026-05-20"}, ["name"]),
        ({"name": " ", "board_column_id": 1, "board_id": 2, "end_at": "2026-05-20"}, ["name"]),
        ({"name": "Task", "board_id": 2, "end_at": "2026-05-20"}, ["board_column_id"]),
        ({"name": "Task", "board_column_id": 1, "end_at": "2026-05-20"}, ["board_id"]),
        ({"name": "Task", "board_column_id": 1, "board_id": 2}, ["end_at"]),
    ],
)
def test_task_create_validates_required_fields_before_client(fake_setup: dict[str, Any], kwargs: dict[str, Any], missing: list[str]) -> None:
    result = server.otask_task_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/tasks/create"
    assert result["missing_fields"] == missing
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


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

    assert result == {
        "ok": False,
        "error": "Task update body must not be empty",
        "method": "POST",
        "endpoint": "/api/v1/ws/main/tasks/task-1/update",
    }
    assert fake_setup["clients"] == []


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

    assert result == {
        "ok": False,
        "error": "comment must not be empty",
        "method": "POST",
        "endpoint": "/api/v1/ws/main/tasks/task-1/comments/store",
    }
    assert fake_setup["clients"] == []


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_task_create, {"name": "Task", "board_column_id": 1, "board_id": 2, "end_at": "2026-05-20"}, "/api/v1/ws/{ws_slug}/tasks/create"),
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

    assert result == {
        "ok": False,
        "error": "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured",
        "method": "POST",
        "endpoint": endpoint,
    }
    assert fake_setup["clients"] == []


def test_api_error_is_returned_with_endpoint_metadata(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=422, method="POST", path="/api/v1/ws/main/tasks/create", body={"message": "bad"})

    result = server.otask_task_create(name="Task", board_column_id=1, board_id=2, end_at="2026-05-20")

    assert result == {
        "ok": False,
        "error": "oTask API request failed",
        "status_code": 422,
        "method": "POST",
        "path": "/api/v1/ws/main/tasks/create",
        "body": {"message": "bad"},
        "endpoint": "/api/v1/ws/main/tasks/create",
    }
