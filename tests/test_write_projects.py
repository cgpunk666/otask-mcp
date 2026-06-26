from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# otask_project_create / update / close / delete / update_tags
# otask_board_create / update / delete — write tools
# ---------------------------------------------------------------------------


async def test_project_create_posts_required_and_optional_fields_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_create(
        name="New Project",
        description="A test project",
        status_id=1,
        member_ids=[10, 20],
        board_id=5,
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/create"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/create",
        "params": None,
        "json": {
            "name": "New Project",
            "description": "A test project",
            "status_id": 1,
            "member_ids": [10, 20],
            "board_id": 5,
        },
    }


async def test_project_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_create(name="Simple project")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple project"}


async def test_project_create_normalizes_optional_ids_and_filters_blank_members(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_create(
        name="Normalized project",
        status_id=" 12 ",
        board_id="34",
        member_ids=[" 7 ", "", "  ", "abc"],
    )

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {
        "name": "Normalized project",
        "status_id": 12,
        "board_id": 34,
        "member_ids": [7, "abc"],
    }


async def test_project_create_retries_without_optional_fields_on_500(monkeypatch: pytest.MonkeyPatch) -> None:
    state: dict[str, Any] = {"config": OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001")}

    class RetryClient:
        def __init__(self) -> None:
            self.requests: list[dict[str, Any]] = []
            self._calls = 0

        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self._calls += 1
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if self._calls == 1:
                raise OtaskAPIError(status_code=500, method=method, path=path, body={"message": "boom"})
            return {"ok": True, "id": 777}

    retry_client = RetryClient()

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> RetryClient:
        return retry_client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)

    result = await server.otask_project_create(
        name="Retry project",
        description="desc",
        status_id=1,
        board_id=2,
        member_ids=[10],
    )

    assert result["ok"] is True
    assert result["fallback"] is True
    assert result["fallback_reason"] == "project_create_optional_fields_retry"
    assert len(retry_client.requests) == 2
    assert retry_client.requests[0]["json"] == {
        "name": "Retry project",
        "description": "desc",
        "status_id": 1,
        "board_id": 2,
        "member_ids": [10],
    }
    assert retry_client.requests[1]["json"] == {"name": "Retry project", "description": "desc"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_project_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_project_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/create"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_project_create_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_create(name="Project", ws_slug="00000000-0000-0000-0000-000000000002")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000002/projects/create"


async def test_project_create_posts_folder_deadline_and_company_fields(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_create(
        name="Foldered project",
        folder_id=115,
        end_at="2026-07-09",
        company_id=20305,
    )

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {
        "name": "Foldered project",
        "folder_id": 115,
        "end_at": "2026-07-09",
        "company_id": 20305,
    }


async def test_project_patch_posts_partial_update(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_patch(
        "proj-1",
        folder_id=115,
        member_ids=[10117, 11431],
        end_at="2026-07-09",
    )

    assert result["ok"] is True
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1"
    assert last_request(fake_setup) == {
        "method": "PATCH",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1",
        "params": None,
        "json": {
            "folder_id": 115,
            "member_ids": [10117, 11431],
            "end_at": "2026-07-09",
        },
    }


async def test_project_folders_list_reads_folder_catalog(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "folders": [
                {"id": 115, "name": "TEST", "position": 1},
                {"id": 114, "name": "SALES", "position": 2},
            ]
        }
    }

    result = await server.otask_project_folders_list()

    assert result["ok"] is True
    assert result["data"]["count"] == 2
    assert result["data"]["folders"][0]["name"] == "TEST"


async def test_project_update_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_update("proj-1", name="Updated name", description="Updated desc")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/update-description"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/update-description",
        "params": None,
        "json": {"name": "Updated name", "description": "Updated desc"},
    }


async def test_project_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_update("proj-1", ws_slug="00000000-0000-0000-0000-000000000015", name="New name")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/update-description"


@pytest.mark.parametrize("body_kwargs", [{}, {"name": None, "description": None}])
async def test_project_update_rejects_empty_body(fake_setup: dict[str, Any], body_kwargs: dict[str, Any]) -> None:
    result = await server.otask_project_update("proj-1", **body_kwargs)

    assert result["ok"] is False
    assert result["error"] == "Project update body must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/update-description"
    assert fake_setup["clients"] == []


async def test_project_close_posts_to_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_close("proj-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/close"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/close",
        "params": None,
        "json": {},
    }


async def test_project_close_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_close("proj-1", ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/close"


async def test_project_delete_posts_to_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_delete("proj-1")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/destroy"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/destroy",
        "params": None,
        "json": {},
    }


async def test_project_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_delete("proj-1", ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/destroy"


async def test_project_update_tags_posts_tag_ids(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_update_tags("proj-1", tag_ids=[1, 2, 3])

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/update-tags"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/update-tags",
        "params": None,
        "json": {"tag_ids": [1, 2, 3]},
    }


async def test_project_update_tags_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_update_tags("proj-1", ws_slug="00000000-0000-0000-0000-000000000015", tag_ids=[5])

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/update-tags"


async def test_project_update_tags_omits_none_tag_ids(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_project_update_tags("proj-1")

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {}


async def test_board_create_posts_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_board_create("proj-1", name="Kanban Board")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards",
        "params": None,
        "json": {"name": "Kanban Board"},
    }


async def test_board_create_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_board_create("proj-1", name="Board", ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/boards"


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_board_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_board_create("proj-1", **kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_board_update_patches_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_board_update("proj-1", "board-1", name="Renamed Board")

    assert result["ok"] is True
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/board-1"
    assert last_request(fake_setup) == {
        "method": "PATCH",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/board-1",
        "params": None,
        "json": {"name": "Renamed Board"},
    }


async def test_board_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_board_update("proj-1", "board-1", ws_slug="00000000-0000-0000-0000-000000000015", name="New")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/boards/board-1"


@pytest.mark.parametrize("body_kwargs", [{}, {"name": None}])
async def test_board_update_rejects_empty_body(fake_setup: dict[str, Any], body_kwargs: dict[str, Any]) -> None:
    result = await server.otask_board_update("proj-1", "board-1", **body_kwargs)

    assert result["ok"] is False
    assert result["error"] == "Board update body must not be empty"
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/board-1"
    assert fake_setup["clients"] == []


async def test_board_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_board_delete("proj-1", "board-1")

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/board-1"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/proj-1/boards/board-1",
        "params": None,
    }


async def test_board_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_board_delete("proj-1", "board-1", ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/projects/proj-1/boards/board-1"


async def test_project_and_board_write_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    cases = [
        (server.otask_project_create, {"name": "P"}, "/api/v1/ws/{ws_slug}/projects/create"),
        (server.otask_project_update, {"project_slug": "p-1", "name": "N"}, "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-description"),
        (server.otask_project_close, {"project_slug": "p-1"}, "/api/v1/ws/{ws_slug}/projects/{project_slug}/close"),
        (server.otask_project_delete, {"project_slug": "p-1"}, "/api/v1/ws/{ws_slug}/projects/{project_slug}/destroy"),
        (server.otask_project_update_tags, {"project_slug": "p-1"}, "/api/v1/ws/{ws_slug}/projects/{project_slug}/update-tags"),
        (server.otask_board_create, {"project_slug": "p-1", "name": "B"}, "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards"),
        (server.otask_board_update, {"project_slug": "p-1", "board_slug": "b-1", "name": "N"}, "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"),
        (server.otask_board_delete, {"project_slug": "p-1", "board_slug": "b-1"}, "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"),
    ]

    for tool, args, endpoint in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
        assert result["endpoint"] == endpoint
        assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# otask_project_bootstrap — subtask linking
# ---------------------------------------------------------------------------


async def test_project_bootstrap_links_subtasks_via_parent_endpoint(
    fake_setup: dict[str, Any],
) -> None:
    """Bootstrap must link subtasks via POST /tasks/{slug}/parent (not /set-parent)."""
    call_count = [0]

    class BootstrapClient:
        def __init__(self) -> None:
            self.requests: list[dict[str, Any]] = []
            self.closed = False

        async def request(self, method: str, path: str, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, **kwargs})
            call_count[0] += 1
            if path.endswith("/projects/create"):
                return {"id": 100, "slug": "proj-bootstrap-1"}
            if path.endswith("/tasks/create"):
                body = kwargs.get("json") or {}
                if body.get("name") == "Parent task":
                    return {"data": {"task": {"id": 200, "slug": "parent-task-1"}}}
                return {"data": {"task": {"id": 201, "slug": "child-task-1"}}}
            if path.endswith("/parent"):
                return {"ok": True}
            return {"ok": True}

    bc = BootstrapClient()
    original = server._get_client

    def patched(_config: Any) -> BootstrapClient:
        return bc

    server._get_client = patched
    try:
        result = await server.otask_project_bootstrap(
            ws_slug="00000000-0000-0000-0000-000000000001",
            project_name="Bootstrap Project",
            tasks=[
                {
                    "name": "Parent task",
                    "subtasks": [{"name": "Child task"}],
                }
            ],
        )
    finally:
        server._get_client = original

    assert result["ok"] is True
    data = result["data"]
    assert data["stats"]["tasks_created"] == 1
    assert data["stats"]["subtasks_created"] == 1
    assert data["stats"]["subtasks_unlinked"] == 0

    parent = data["tasks"][0]
    assert parent["id"] == 200
    assert parent["slug"] == "parent-task-1"
    assert len(parent["subtasks"]) == 1
    sub = parent["subtasks"][0]
    assert sub["slug"] == "child-task-1"
    assert sub["parent_linked"] is True

    link_requests = [r for r in bc.requests if r["path"].endswith("/parent")]
    assert len(link_requests) == 1
    assert link_requests[0]["method"] == "POST"
    assert link_requests[0]["path"] == (
        "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/child-task-1/parent"
    )
    assert link_requests[0]["json"] == {"parent_id": 200}


async def test_project_bootstrap_subtask_link_failure_not_counted_as_created(
    fake_setup: dict[str, Any],
) -> None:
    """Unlinked subtasks must not increment subtasks_created."""
    call_count = [0]

    class BootstrapClient:
        def __init__(self) -> None:
            self.requests: list[dict[str, Any]] = []
            self.closed = False

        async def request(self, method: str, path: str, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, **kwargs})
            call_count[0] += 1
            if path.endswith("/projects/create"):
                return {"id": 100, "slug": "proj-bootstrap-2"}
            if path.endswith("/tasks/create"):
                body = kwargs.get("json") or {}
                if body.get("name") == "Parent":
                    return {"id": 300, "slug": "parent-300"}
                return {"id": 301, "slug": "child-301"}
            if path.endswith("/parent"):
                raise OtaskAPIError(
                    status_code=404,
                    method=method,
                    path=path,
                    message="link failed",
                )
            return {"ok": True}

    bc = BootstrapClient()
    original = server._get_client

    def patched(_config: Any) -> BootstrapClient:
        return bc

    server._get_client = patched
    try:
        result = await server.otask_project_bootstrap(
            ws_slug="00000000-0000-0000-0000-000000000001",
            project_name="Bootstrap Project",
            tasks=[{"name": "Parent", "subtasks": [{"name": "Child"}]}],
        )
    finally:
        server._get_client = original

    assert result["ok"] is True
    data = result["data"]
    assert data["stats"]["subtasks_created"] == 0
    assert data["stats"]["subtasks_unlinked"] == 1
    assert data["stats"]["errors"] == 1

    sub = data["tasks"][0]["subtasks"][0]
    assert sub["parent_linked"] is False
    assert "link_error" in sub
    assert len(data["errors"]) == 1

