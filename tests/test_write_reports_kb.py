from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Reports write tools
# ---------------------------------------------------------------------------


async def test_report_members_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_report_members(
        date_from="2026-01-01",
        date_to="2026-05-20",
        member_ids=[1, 2],
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/reports/members"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/reports/members",
        "params": None,
        "json": {"date_from": "2026-01-01", "date_to": "2026-05-20", "member_ids": [1, 2]},
    }


async def test_report_members_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_report_members(ws_slug="00000000-0000-0000-0000-000000000004")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/reports/members"
    assert last_request(fake_setup)["json"] == {}


async def test_report_members_omits_none_params(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_report_members()

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {}


async def test_report_projects_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_report_projects(
        date_from="2026-01-01",
        date_to="2026-05-20",
        project_ids=[5, 6],
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/reports/projects"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/reports/projects",
        "params": None,
        "json": {"date_from": "2026-01-01", "date_to": "2026-05-20", "project_ids": [5, 6]},
    }


async def test_report_projects_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_report_projects(ws_slug="00000000-0000-0000-0000-000000000004")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/reports/projects"


async def test_report_tasks_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_report_tasks(
        date_from="2026-01-01",
        date_to="2026-05-20",
        project_ids=[5],
        member_ids=[10, 11],
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/reports/tasks"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/reports/tasks",
        "params": None,
        "json": {
            "date_from": "2026-01-01",
            "date_to": "2026-05-20",
            "project_ids": [5],
            "member_ids": [10, 11],
        },
    }


async def test_report_tasks_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_report_tasks(ws_slug="00000000-0000-0000-0000-000000000004")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/reports/tasks"


async def test_report_subtasks_posts_to_task_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_report_subtasks("task-42")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/reports/tasks/task-42"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/reports/tasks/task-42",
        "params": None,
        "json": {},
    }


async def test_report_subtasks_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_report_subtasks("task-7", ws_slug="00000000-0000-0000-0000-000000000004")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000004/reports/tasks/task-7"


# ---------------------------------------------------------------------------
# Knowledge Base write tools
# ---------------------------------------------------------------------------


async def test_article_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_create(
        name="Getting Started",
        content="# Welcome\nThis is a guide.",
        parent_id=5,
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles",
        "params": None,
            "json": {
                "title": "Getting Started",
                "parent_id": 5,
            },
    }


async def test_article_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_create(name="Simple Article")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"title": "Simple Article"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_article_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_article_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_article_update_posts_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_update(
        "art-42",
        name="Updated Title",
        content="New content here",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-42/update"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-42/update",
        "params": None,
        "json": {"title": "Updated Title", "content": "New content here"},
    }


async def test_article_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_update("art-1", ws_slug="00000000-0000-0000-0000-000000000013", name="New Name")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000013/articles/art-1/update"


async def test_article_update_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_update("art-1")

    assert result["ok"] is False
    assert result["error"] == "Article update body must not be empty"
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-1/update"
    assert fake_setup["clients"] == []


async def test_article_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_delete("art-42")

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-42/delete"
    requests = fake_setup["clients"][-1].requests
    assert requests[0] == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-42/update",
        "params": None,
        "json": {"is_archive": True},
    }
    assert requests[1] == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/articles/art-42/delete",
        "params": None,
    }


async def test_article_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_delete("art-7", ws_slug="00000000-0000-0000-0000-000000000013")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000013/articles/art-7/delete"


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
async def test_new_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = await tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] in ("POST", "DELETE")
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []

