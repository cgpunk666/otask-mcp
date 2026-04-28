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


# ---------------------------------------------------------------------------
# Finance write tools
# ---------------------------------------------------------------------------


def test_payment_create_posts_required_and_optional_fields_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_create(
        name="Office rent",
        amount=50000,
        type="expense",
        date="2026-05-20",
        project_id=3,
        member_id=10,
        category_id=2,
        description="Monthly rent payment",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/payments/create"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/payments/create",
        "params": None,
        "json": {
            "name": "Office rent",
            "amount": 50000,
            "type": "expense",
            "date": "2026-05-20",
            "project_id": 3,
            "member_id": 10,
            "category_id": 2,
            "description": "Monthly rent payment",
        },
    }


def test_payment_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_create(name="Simple payment")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple payment"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
def test_payment_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_payment_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/payments/create"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


def test_payment_update_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_update(
        "pay-42",
        name="Updated payment",
        amount=75000,
        description="Updated description",
    )

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/main/payments/pay-42/update"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/payments/pay-42/update",
        "params": None,
        "json": {
            "name": "Updated payment",
            "amount": 75000,
            "description": "Updated description",
        },
    }


def test_payment_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_update("pay-42", ws_slug="finance-ws", name="New name")

    assert result["endpoint"] == "/api/v1/ws/finance-ws/payments/pay-42/update"


@pytest.mark.parametrize("body_kwargs", [{}, {"name": None, "amount": None}])
def test_payment_update_rejects_empty_body(fake_setup: dict[str, Any], body_kwargs: dict[str, Any]) -> None:
    result = server.otask_payment_update("pay-42", **body_kwargs)

    assert result["ok"] is False
    assert result["error"] == "Payment update body must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/payments/pay-42/update"
    assert fake_setup["clients"] == []


def test_payments_delete_sends_ids_in_json_body(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payments_delete(payment_ids=[1, 2, 3])

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/main/payments/destroy"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/main/payments/destroy",
        "params": None,
        "json": {"ids": [1, 2, 3]},
    }


def test_payments_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payments_delete(payment_ids=[5], ws_slug="finance-ws")

    assert result["endpoint"] == "/api/v1/ws/finance-ws/payments/destroy"


@pytest.mark.parametrize("payment_ids", [None, []])
def test_payments_delete_rejects_empty_ids(fake_setup: dict[str, Any], payment_ids: list[int] | None) -> None:
    result = server.otask_payments_delete(payment_ids=payment_ids)

    assert result["ok"] is False
    assert result["error"] == "payment_ids must not be empty"
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/main/payments/destroy"
    assert fake_setup["clients"] == []


def test_payment_category_create_posts_name_and_type(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_category_create(name="Rent", type="expense")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/payments/categories"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/payments/categories",
        "params": None,
        "json": {"name": "Rent", "type": "expense"},
    }


def test_payment_category_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_payment_category_create(name="Services")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Services"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
def test_payment_category_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_payment_category_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/payments/categories"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Storage write tools
# ---------------------------------------------------------------------------


def test_storage_create_folder_posts_name_and_optional_parent(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_create_folder(name="Documents", parent_slug="parent-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/storages/media/create-folder"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/storages/media/create-folder",
        "params": None,
        "json": {"name": "Documents", "parent_id": "parent-1"},
    }


def test_storage_create_folder_without_parent(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_create_folder(name="Root Folder")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Root Folder"}
    assert "parent_id" not in json_body


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
def test_storage_create_folder_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_storage_create_folder(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/storages/media/create-folder"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


def test_storage_upload_uses_media_upload_endpoint(fake_setup: dict[str, Any], tmp_path: Any) -> None:
    test_file = tmp_path / "report.pdf"
    test_file.write_bytes(b"%PDF-1.4 test content")

    result = server.otask_storage_upload(file_path=str(test_file))

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/main/storages/media/upload"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/main/storages/media/upload"
    # Verify files was passed
    assert req.get("files") is not None


def test_storage_upload_uses_folder_endpoint_when_folder_slug_provided(fake_setup: dict[str, Any], tmp_path: Any) -> None:
    test_file = tmp_path / "doc.txt"
    test_file.write_text("hello")

    result = server.otask_storage_upload(file_path=str(test_file), folder_slug="folder-5")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/main/storages/folder-5/upload"
    req = last_request(fake_setup)
    assert req["path"] == "/api/v1/ws/main/storages/folder-5/upload"


@pytest.mark.parametrize("file_path", [None, "", "   "])
def test_storage_upload_validates_file_path_required(fake_setup: dict[str, Any], file_path: str | None) -> None:
    result = server.otask_storage_upload(file_path=file_path)

    assert result["ok"] is False
    assert "file_path" in result["error"]
    assert result["missing_fields"] == ["file_path"]


def test_storage_upload_validates_file_exists(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_upload(file_path="/nonexistent/file.txt")

    assert result["ok"] is False
    assert "File not found" in result["error"]


def test_storage_rename_posts_new_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_rename(media_slug="media-7", new_name="Updated Name")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/main/storages/media/media-7/editname"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/storages/media/media-7/editname",
        "params": None,
        "json": {"name": "Updated Name"},
    }


def test_storage_rename_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_rename(media_slug="m1", new_name="New", ws_slug="files-ws")

    assert result["endpoint"] == "/api/v1/ws/files-ws/storages/media/m1/editname"


@pytest.mark.parametrize(
    "kwargs",
    [
        {},  # both missing
        {"media_slug": "m1"},  # new_name missing
        {"new_name": "New"},  # media_slug missing
        {"media_slug": "", "new_name": "New"},  # blank media_slug
        {"media_slug": "m1", "new_name": ""},  # blank new_name
    ],
)
def test_storage_rename_validates_required_fields(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_storage_rename(**kwargs)

    assert result["ok"] is False
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


def test_storage_delete_sends_ids_in_json_body(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_delete(media_ids=[10, 20, 30])

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/main/storages/media/destroy"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/main/storages/media/destroy",
        "params": None,
        "json": {"ids": [10, 20, 30]},
    }


def test_storage_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_storage_delete(media_ids=[5], ws_slug="files-ws")

    assert result["endpoint"] == "/api/v1/ws/files-ws/storages/media/destroy"


@pytest.mark.parametrize("media_ids", [None, []])
def test_storage_delete_rejects_empty_ids(fake_setup: dict[str, Any], media_ids: list[int] | None) -> None:
    result = server.otask_storage_delete(media_ids=media_ids)

    assert result["ok"] is False
    assert result["error"] == "media_ids must not be empty"
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/main/storages/media/destroy"
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Storage write tools — ws_slug missing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_storage_create_folder, {"name": "Folder"}, "/api/v1/ws/{ws_slug}/storages/media/create-folder"),
        (server.otask_storage_delete, {"media_ids": [1]}, "/api/v1/ws/{ws_slug}/storages/media/destroy"),
    ],
)
def test_storage_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] in ("POST", "DELETE")
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Finance write tools — ws_slug missing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_payment_create, {"name": "Pay"}, "/api/v1/ws/{ws_slug}/payments/create"),
        (server.otask_payment_update, {"payment_slug": "pay-1", "name": "New"}, "/api/v1/ws/{ws_slug}/payments/{payment_slug}/update"),
        (server.otask_payments_delete, {"payment_ids": [1]}, "/api/v1/ws/{ws_slug}/payments/destroy"),
        (server.otask_payment_category_create, {"name": "Cat"}, "/api/v1/ws/{ws_slug}/payments/categories"),
    ],
)
def test_finance_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] in ("POST", "DELETE")
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# CRM Write tools
# ---------------------------------------------------------------------------


def test_crm_contact_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_contact_create(
        name="Иван Петров",
        email="ivan@example.test",
        phone="+799****0000",
        company_id=31,
        position="Manager",
    )

    assert result["ok"] is True
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/crm/contacts/create",
        "params": None,
        "json": {
            "name": "Иван Петров",
            "email": "ivan@example.test",
            "phone": "+799****0000",
            "company_id": 31,
            "position": "Manager",
        },
    }


def test_crm_contact_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_contact_create(name="Елена")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Елена"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
def test_crm_contact_create_validates_name_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_crm_contact_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/crm/contacts/create"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


def test_crm_contact_update_patches_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_contact_update(
        "contact-42",
        name="Пётр",
        email="petr@example.test",
    )

    assert result["ok"] is True
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/main/crm/contacts/contact-42"
    assert last_request(fake_setup) == {
        "method": "PATCH",
        "path": "/api/v1/ws/main/crm/contacts/contact-42",
        "params": None,
        "json": {"name": "Пётр", "email": "petr@example.test"},
    }


def test_crm_contact_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_contact_update("contact-1", ws_slug="sales", name="New Name")

    assert result["endpoint"] == "/api/v1/ws/sales/crm/contacts/contact-1"


def test_crm_contact_update_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_contact_update("contact-1")

    assert result["ok"] is False
    assert result["error"] == "CRM contact update body must not be empty"
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/main/crm/contacts/contact-1"
    assert fake_setup["clients"] == []


def test_crm_company_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_company_create(
        name="ООО Ромашка",
        email="info@romashka.test",
        phone="+74950000000",
        website="https://romashka.test",
        address="Москва, ул. Ленина 1",
        description="Цветочный бизнес",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/crm/companies/create"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/crm/companies/create",
        "params": None,
        "json": {
            "name": "ООО Ромашка",
            "email": "info@romashka.test",
            "phone": "+74950000000",
            "website": "https://romashka.test",
            "address": "Москва, ул. Ленина 1",
            "description": "Цветочный бизнес",
        },
    }


def test_crm_company_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_company_create(name="Simple Corp")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple Corp"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
def test_crm_company_create_validates_name_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_crm_company_create(**kwargs)

    assert result["ok"] is False
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


def test_crm_deal_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_deal_create(
        name="Enterprise licence",
        funnel_id=7,
        status_id=3,
        budget=150000,
        contact_id=21,
        company_id=31,
        description="Annual licence deal",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/crm/deals"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/crm/deals",
        "params": None,
        "json": {
            "name": "Enterprise licence",
            "funnel_id": 7,
            "status_id": 3,
            "budget": 150000,
            "contact_id": 21,
            "company_id": 31,
            "description": "Annual licence deal",
        },
    }


def test_crm_deal_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_deal_create(name="Simple deal")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple deal"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
def test_crm_deal_create_validates_name_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_crm_deal_create(**kwargs)

    assert result["ok"] is False
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


def test_crm_deal_create_returns_helpful_error_on_invalid_status_id(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(
        status_code=404,
        method="POST",
        message="Этап не найден",
        path="/api/v1/ws/main/crm/deals",
        body={},
    )
    result = server.otask_crm_deal_create(name="Bad deal", funnel_id=1, status_id=999)

    assert result["ok"] is False
    assert "status_id belongs to the specified funnel_id" in result["error"]


def test_crm_deal_update_patches_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_deal_update(
        "deal-42",
        name="Updated deal",
        budget=200000,
    )

    assert result["ok"] is True
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/main/crm/deals/deal-42"
    assert last_request(fake_setup) == {
        "method": "PATCH",
        "path": "/api/v1/ws/main/crm/deals/deal-42",
        "params": None,
        "json": {"name": "Updated deal", "budget": 200000},
    }


def test_crm_deal_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_deal_update("deal-1", ws_slug="sales", status_id=5)

    assert result["endpoint"] == "/api/v1/ws/sales/crm/deals/deal-1"


def test_crm_deal_update_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    result = server.otask_crm_deal_update("deal-1")

    assert result["ok"] is False
    assert result["error"] == "CRM deal update body must not be empty"
    assert result["method"] == "PATCH"
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Clients write tools
# ---------------------------------------------------------------------------


def test_client_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = server.otask_client_create(
        name="Acme Corp",
        email="info@acme.test",
        phone="+1234567890",
        company_name="Acme International",
        description="Big client",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/clients/create"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/clients/create",
        "params": None,
        "json": {
            "name": "Acme Corp",
            "email": "info@acme.test",
            "phone": "+1234567890",
            "company_name": "Acme International",
            "description": "Big client",
        },
    }


def test_client_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_client_create(name="Simple Client")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple Client"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
def test_client_create_validates_name_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_client_create(**kwargs)

    assert result["ok"] is False
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


def test_client_update_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_client_update(
        "client-42",
        name="Updated Client",
        email="new@acme.test",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/clients/client-42/update"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/clients/client-42/update",
        "params": None,
        "json": {"name": "Updated Client", "email": "new@acme.test"},
    }


def test_client_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_client_update("client-1", ws_slug="other-ws", description="New desc")

    assert result["endpoint"] == "/api/v1/ws/other-ws/clients/client-1/update"


def test_client_update_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    result = server.otask_client_update("client-1")

    assert result["ok"] is False
    assert result["error"] == "Client update body must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/clients/client-1/update"
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# CRM write tools — ws_slug missing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_crm_contact_create, {"name": "Test"}, "/api/v1/ws/{ws_slug}/crm/contacts/create"),
        (server.otask_crm_contact_update, {"contact_slug": "c-1", "name": "Test"}, "/api/v1/ws/{ws_slug}/crm/contacts/{contact_slug}"),
        (server.otask_crm_company_create, {"name": "Test"}, "/api/v1/ws/{ws_slug}/crm/companies/create"),
        (server.otask_crm_deal_create, {"name": "Test"}, "/api/v1/ws/{ws_slug}/crm/deals"),
        (server.otask_crm_deal_update, {"deal_slug": "d-1", "name": "Test"}, "/api/v1/ws/{ws_slug}/crm/deals/{deal_slug}"),
    ],
)
def test_crm_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] in ("POST", "PATCH")
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Clients write tools — ws_slug missing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_client_create, {"name": "Test"}, "/api/v1/ws/{ws_slug}/clients/create"),
        (server.otask_client_update, {"client_slug": "cl-1", "name": "Test"}, "/api/v1/ws/{ws_slug}/clients/{client_slug}/update"),
    ],
)
def test_clients_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] == "POST"
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# CRM write tools — API error propagation
# ---------------------------------------------------------------------------


def test_crm_contact_create_propagates_api_error(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=422, method="POST", path="/api/v1/ws/main/crm/contacts/create", body={"message": "duplicate"})

    result = server.otask_crm_contact_create(name="Test")

    assert result["ok"] is False
    assert result["status_code"] == 422
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/crm/contacts/create"


def test_crm_deal_create_propagates_api_error(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=400, method="POST", path="/api/v1/ws/main/crm/deals", body={"message": "bad"})

    result = server.otask_crm_deal_create(name="Test")

    assert result["ok"] is False
    assert result["status_code"] == 400
    assert result["endpoint"] == "/api/v1/ws/main/crm/deals"


def test_client_create_propagates_api_error(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=500, method="POST", path="/api/v1/ws/main/clients/create", body={"message": "server error"})

    result = server.otask_client_create(name="Test")

    assert result["ok"] is False
    assert result["status_code"] == 500
    assert result["endpoint"] == "/api/v1/ws/main/clients/create"


# ---------------------------------------------------------------------------
# Reports write tools
# ---------------------------------------------------------------------------


def test_report_members_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_report_members(
        date_from="2026-01-01",
        date_to="2026-05-20",
        member_ids=[1, 2],
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/reports/members"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/reports/members",
        "params": None,
        "json": {"date_from": "2026-01-01", "date_to": "2026-05-20", "member_ids": [1, 2]},
    }


def test_report_members_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_report_members(ws_slug="other-ws")

    assert result["endpoint"] == "/api/v1/ws/other-ws/reports/members"
    assert last_request(fake_setup)["json"] == {}


def test_report_members_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = server.otask_report_members()

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {}


def test_report_projects_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_report_projects(
        date_from="2026-01-01",
        date_to="2026-05-20",
        project_ids=[5, 6],
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/reports/projects"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/reports/projects",
        "params": None,
        "json": {"date_from": "2026-01-01", "date_to": "2026-05-20", "project_ids": [5, 6]},
    }


def test_report_projects_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_report_projects(ws_slug="other-ws")

    assert result["endpoint"] == "/api/v1/ws/other-ws/reports/projects"


def test_report_tasks_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_report_tasks(
        date_from="2026-01-01",
        date_to="2026-05-20",
        project_ids=[5],
        member_ids=[10, 11],
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/reports/tasks"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/reports/tasks",
        "params": None,
        "json": {
            "date_from": "2026-01-01",
            "date_to": "2026-05-20",
            "project_ids": [5],
            "member_ids": [10, 11],
        },
    }


def test_report_tasks_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_report_tasks(ws_slug="other-ws")

    assert result["endpoint"] == "/api/v1/ws/other-ws/reports/tasks"


def test_report_subtasks_posts_to_task_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_report_subtasks("task-42")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/reports/tasks/task-42"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/reports/tasks/task-42",
        "params": None,
        "json": {},
    }


def test_report_subtasks_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_report_subtasks("task-7", ws_slug="other-ws")

    assert result["endpoint"] == "/api/v1/ws/other-ws/reports/tasks/task-7"


# ---------------------------------------------------------------------------
# Knowledge Base write tools
# ---------------------------------------------------------------------------


def test_article_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_create(
        name="Getting Started",
        content="# Welcome\nThis is a guide.",
        parent_id=5,
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/articles"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/articles",
        "params": None,
        "json": {
            "name": "Getting Started",
            "content": "# Welcome\nThis is a guide.",
            "parent_id": 5,
        },
    }


def test_article_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_create(name="Simple Article")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple Article"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
def test_article_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_article_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/articles"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


def test_article_update_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_update(
        "art-42",
        name="Updated Title",
        content="New content here",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/articles/art-42/update"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/articles/art-42/update",
        "params": None,
        "json": {"name": "Updated Title", "content": "New content here"},
    }


def test_article_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_update("art-1", ws_slug="kb-ws", name="New Name")

    assert result["endpoint"] == "/api/v1/ws/kb-ws/articles/art-1/update"


def test_article_update_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_update("art-1")

    assert result["ok"] is False
    assert result["error"] == "Article update body must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/articles/art-1/update"
    assert fake_setup["clients"] == []


def test_article_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_delete("art-42")

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/main/articles/art-42/delete"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/main/articles/art-42/delete",
        "params": None,
    }


def test_article_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_article_delete("art-7", ws_slug="kb-ws")

    assert result["endpoint"] == "/api/v1/ws/kb-ws/articles/art-7/delete"


# ---------------------------------------------------------------------------
# Reports & Knowledge Base write tools — ws_slug missing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tool,args,endpoint",
    [
        (server.otask_report_members, {}, "/api/v1/ws/{ws_slug}/reports/members"),
        (server.otask_report_projects, {}, "/api/v1/ws/{ws_slug}/reports/projects"),
        (server.otask_report_tasks, {}, "/api/v1/ws/{ws_slug}/reports/tasks"),
        (server.otask_report_subtasks, {"task_slug": "t-1"}, "/api/v1/ws/{ws_slug}/reports/tasks/{task_slug}"),
        (server.otask_article_create, {"name": "Test"}, "/api/v1/ws/{ws_slug}/articles"),
        (server.otask_article_update, {"article_slug": "a-1", "name": "Test"}, "/api/v1/ws/{ws_slug}/articles/{article_slug}/update"),
        (server.otask_article_delete, {"article_slug": "a-1"}, "/api/v1/ws/{ws_slug}/articles/{article_slug}/delete"),
    ],
)
def test_new_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] in ("POST", "DELETE")
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# Team/Workspace write tools
# ---------------------------------------------------------------------------


def test_member_invite_posts_emails_and_role(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_invite(emails=["alice@example.com", "bob@example.com"], role_id=3)

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/members/invite"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/members/invite",
        "params": None,
        "json": {"emails": ["alice@example.com", "bob@example.com"], "role_id": 3},
    }


def test_member_invite_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_invite(emails=["x@y.z"], ws_slug="other")

    assert result["endpoint"] == "/api/v1/ws/other/members/invite"


def test_member_invite_omits_none_role_id(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_invite(emails=["x@y.z"])

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {"emails": ["x@y.z"]}


def test_member_invite_rejects_empty_emails(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_invite(emails=[])

    assert result["ok"] is False
    assert result["error"] == "emails must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/members/invite"
    assert fake_setup["clients"] == []


def test_member_change_role_posts_member_and_role(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_change_role(member_id=42, role_id=5)

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/members/change-role"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/members/change-role",
        "params": None,
        "json": {"member_id": 42, "role_id": 5},
    }


def test_member_change_role_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_change_role(member_id=1, role_id=2, ws_slug="org-ws")

    assert result["endpoint"] == "/api/v1/ws/org-ws/members/change-role"


def test_member_remove_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_remove(member_id=99)

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/main/members/99/destroy"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/main/members/99/destroy",
        "params": None,
    }


def test_member_remove_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_member_remove(member_id=7, ws_slug="team-ws")

    assert result["endpoint"] == "/api/v1/ws/team-ws/members/7/destroy"


def test_role_create_posts_name_and_permissions(fake_setup: dict[str, Any]) -> None:
    result = server.otask_role_create(name="Developer", permissions=["tasks.read", "tasks.write"])

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/roles/create"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/main/roles/create",
        "params": None,
        "json": {"name": "Developer", "permissions": ["tasks.read", "tasks.write"]},
    }


def test_role_create_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_role_create(name="Admin", ws_slug="org-ws")

    assert result["endpoint"] == "/api/v1/ws/org-ws/roles/create"


def test_role_create_omits_none_permissions(fake_setup: dict[str, Any]) -> None:
    result = server.otask_role_create(name="Viewer")

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {"name": "Viewer"}


@pytest.mark.parametrize("kwargs", [{"name": ""}, {"name": " "}])
def test_role_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = server.otask_role_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/roles/create"
    assert result["missing_fields"] == ["name"]
    assert "name is required" in result["error"]
    assert fake_setup["clients"] == []


def test_team_write_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_member_invite, {"emails": ["a@b.c"]}, "/api/v1/ws/{ws_slug}/members/invite"),
        (server.otask_member_change_role, {"member_id": 1, "role_id": 2}, "/api/v1/ws/{ws_slug}/members/change-role"),
        (server.otask_member_remove, {"member_id": 1}, "/api/v1/ws/{ws_slug}/members/{member_id}/destroy"),
        (server.otask_role_create, {"name": "Role"}, "/api/v1/ws/{ws_slug}/roles/create"),
    ]

    for tool, args, endpoint in cases:
        result = tool(**args)
        assert result["ok"] is False
        assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
        assert result["method"] in ("POST", "DELETE")
        assert result["endpoint"] == endpoint
        assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# otask_task_interval_add tests
# ---------------------------------------------------------------------------


def test_task_interval_add_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_interval_add(
        task_slug="abc-1",
        start_at="2025-01-01T09:00:00",
        end_at="2025-01-01T17:00:00",
        comment="Manual entry",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/main/tasks/abc-1/intervals"
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"] == "/api/v1/ws/main/tasks/abc-1/intervals"
    assert req["json"] == {
        "start_at": "2025-01-01T09:00:00",
        "end_at": "2025-01-01T17:00:00",
        "comment": "Manual entry",
    }


def test_task_interval_add_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_interval_add(task_slug="abc-1", ws_slug="org-ws")

    assert result["endpoint"] == "/api/v1/ws/org-ws/tasks/abc-1/intervals"


def test_task_interval_add_omits_none_fields(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_interval_add(task_slug="abc-1", start_at="2025-01-01T09:00:00")

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"] == {"start_at": "2025-01-01T09:00:00"}


def test_task_interval_add_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=422, method="POST", path="/t", message="Validation error")
    result = server.otask_task_interval_add(task_slug="abc-1")

    assert result["ok"] is False
    assert "Validation error" in result["error"]


# ---------------------------------------------------------------------------
# otask_task_file_upload tests
# ---------------------------------------------------------------------------


def test_task_file_upload_uses_expected_endpoint(fake_setup: dict[str, Any], tmp_path: Any) -> None:
    from pathlib import Path

    test_file = Path(tmp_path) / "doc.txt"
    test_file.write_text("hello")

    result = server.otask_task_file_upload(task_slug="abc-1", file_path=str(test_file))

    assert result["ok"] is True
    assert result["method"] == "PUT"
    assert result["endpoint"] == "/api/v1/ws/main/tasks/abc-1/files/upload"
    req = last_request(fake_setup)
    assert req["method"] == "PUT"
    assert req["path"] == "/api/v1/ws/main/tasks/abc-1/files/upload"
    assert req["files"] is not None


def test_task_file_upload_validates_file_exists(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_file_upload(task_slug="abc-1", file_path="/no/such/file.txt")

    assert result["ok"] is False
    assert "File not found" in result["error"]


def test_task_file_upload_uses_explicit_workspace(fake_setup: dict[str, Any], tmp_path: Any) -> None:
    from pathlib import Path

    test_file = Path(tmp_path) / "report.csv"
    test_file.write_text("a,b")

    result = server.otask_task_file_upload(task_slug="abc-1", file_path=str(test_file), ws_slug="org-ws")

    assert result["endpoint"] == "/api/v1/ws/org-ws/tasks/abc-1/files/upload"


# ---------------------------------------------------------------------------
# otask_task_delete tests
# ---------------------------------------------------------------------------


def test_task_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_delete(task_slug="abc-1")

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/main/tasks/abc-1/destroy"
    req = last_request(fake_setup)
    assert req["method"] == "DELETE"
    assert req["path"] == "/api/v1/ws/main/tasks/abc-1/destroy"


def test_task_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = server.otask_task_delete(task_slug="abc-1", ws_slug="org-ws")

    assert result["endpoint"] == "/api/v1/ws/org-ws/tasks/abc-1/destroy"


def test_task_delete_returns_error_on_api_failure(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=404, method="DELETE", path="/t", message="Not found")
    result = server.otask_task_delete(task_slug="abc-1")

    assert result["ok"] is False
    assert "Not found" in result["error"]


# ---------------------------------------------------------------------------
# task write tools — missing ws_slug
# ---------------------------------------------------------------------------


def test_task_operation_write_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_task_interval_add, {"task_slug": "abc-1"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/intervals"),
        (server.otask_task_file_upload, {"task_slug": "abc-1", "file_path": "/no/such/file"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/upload"),
        (server.otask_task_delete, {"task_slug": "abc-1"}, "/api/v1/ws/{ws_slug}/tasks/{task_slug}/destroy"),
    ]

    for tool, args, endpoint in cases:
        result = tool(**args)
        assert result["ok"] is False
        assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
        assert result["endpoint"] == endpoint
