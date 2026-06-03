"""Tests for task tag attach/detach/list tools."""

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
from otask_mcp.config import OtaskConfig
from otask_mcp.tools._envelopes import (
    build_task_tags_update_body,
    resolve_tag_ids_by_name,
)


class TagRoutingFakeClient:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.task = {
            "id": 10,
            "slug": "task-1",
            "name": "Demo task",
            "tags": [{"id": 1, "name": "bug"}],
            "performers": [],
            "project_id": 5,
        }
        self.catalog = {
            "data": {
                "tags": [
                    {"id": 1, "name": "bug", "model_type": "App\\Models\\Task"},
                    {"id": 2, "name": "frontend", "model_type": "App\\Models\\Task"},
                ]
            }
        }

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if path.endswith("/kanbans/tags") and method == "GET":
            return self.catalog
        if path.endswith("/tasks/task-1") and method == "GET":
            return {"data": dict(self.task)}
        if path.endswith("/tasks/task-1/update") and method == "POST":
            body = kwargs.get("json") or {}
            self.task["tags"] = [{"id": tag_id, "name": f"tag-{tag_id}"} for tag_id in body.get("tags", [])]
            return {"data": {"task": dict(self.task)}}
        return {"ok": True}


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(
            user="user",
            password="pw",
            base_url="https://api.test",
            default_ws_slug="00000000-0000-0000-0000-000000000001",
        ),
    }
    clients: list[TagRoutingFakeClient] = []

    monkeypatch.setattr(server, "_config_factory", lambda: state["config"])
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(TagRoutingFakeClient()) or clients[-1],
    )
    state["clients"] = clients
    return state


def test_resolve_tag_ids_by_name() -> None:
    tags = [{"id": 7, "name": "Bug"}, {"id": 8, "name": "frontend"}]
    resolved, missing = resolve_tag_ids_by_name(tags, ["bug", "missing"])
    assert resolved == [7]
    assert missing == ["missing"]


def test_build_task_tags_update_body() -> None:
    body = build_task_tags_update_body({"name": "Demo", "tags": [{"id": 1}]}, [1, 2])
    assert body["tags"] == [1, 2]
    assert body["name"] == "Demo"


async def test_tags_list_returns_catalog(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tags_list(model_type="Task")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/kanbans/tags"
    assert result["data"]["count"] == 2
    assert fake_setup["clients"][-1].requests[0]["path"].endswith("/kanbans/tags")


async def test_task_tags_list_reads_task_tags(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_tags_list("task-1")

    assert result["ok"] is True
    assert result["data"]["tag_ids"] == [1]
    assert result["data"]["count"] == 1


async def test_task_tag_add_merges_and_updates(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_tag_add("task-1", tag_ids=[2])

    assert result["ok"] is True
    assert result["tag_ids"] == [1, 2]
    update_req = fake_setup["clients"][-1].requests[-1]
    assert update_req["path"].endswith("/tasks/task-1/update")
    assert update_req["json"]["tags"] == [1, 2]


async def test_task_tag_add_resolves_tag_names(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_tag_add("task-1", tag_names=["frontend"])

    assert result["ok"] is True
    assert result["tag_ids"] == [1, 2]


async def test_task_tag_remove_updates_remaining_tags(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_tag_remove("task-1", tag_ids=[1])

    assert result["ok"] is True
    assert result["tag_ids"] == []
    update_req = fake_setup["clients"][-1].requests[-1]
    assert update_req["json"]["tags"] == []


async def test_task_tag_add_requires_identifiers(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_tag_add("task-1")

    assert result["ok"] is False
    assert "tag_ids" in result["error"] or "tag_names" in result["error"]
