"""Kanban column enrichment for workspace task lists."""

from __future__ import annotations

from typing import Any

import pytest

from otask_mcp.tools._envelopes import (
    apply_kanban_placements,
    extract_kanban_placements_from_board_payload,
    post_filter_tasks,
)
from otask_mcp.tools._tasks_helpers import resolve_column_filter_ids, task_done_flag


def test_extract_kanban_placements_from_grouped_board_payload() -> None:
    payload = {
        "data": {
            "columns": [
                {
                    "id": 306690,
                    "name": "Сделать",
                    "type": "new",
                    "tasks": [{"id": 1, "slug": "todo-1", "board_column_id": 306690}],
                },
                {
                    "id": 306693,
                    "name": "Завершено",
                    "type": "completed",
                    "tasks": [{"id": 2, "slug": "done-1", "board_column_id": 306690}],
                },
            ]
        }
    }

    placements, columns = extract_kanban_placements_from_board_payload(payload)

    assert len(columns) == 2
    assert placements["slug:done-1"]["board_column_id"] == 306693
    assert placements["slug:done-1"]["board_column"]["type"] == "completed"


def test_apply_kanban_placements_overrides_stale_list_column() -> None:
    placements = {
        "slug:done-1": {
            "board_column_id": 306693,
            "board_column": {"id": 306693, "name": "Завершено", "type": "completed"},
            "column_name": "Завершено",
        }
    }
    tasks = [
        {
            "id": 2,
            "slug": "done-1",
            "name": "Done task",
            "board_column_id": 306690,
        }
    ]

    enriched, updated = apply_kanban_placements(tasks, placements)

    assert updated == 1
    assert enriched[0]["board_column_id"] == 306693
    assert enriched[0]["column_name"] == "Завершено"


def test_post_filter_tasks_supports_column_ids() -> None:
    tasks = [
        {"id": 1, "slug": "a", "board_column_id": 306690},
        {"id": 2, "slug": "b", "board_column_id": 306693},
    ]

    filtered, filtered_flag = post_filter_tasks(tasks, column_ids={"306693"})

    assert filtered_flag is True
    assert [task["slug"] for task in filtered] == ["b"]


def test_resolve_column_filter_ids_maps_done_shorthand() -> None:
    columns = [
        {"id": 306690, "name": "Сделать", "type": "new"},
        {"id": 306693, "name": "Завершено", "type": "completed"},
    ]

    resolved = resolve_column_filter_ids(column_value="done", status_id=None, columns=columns)

    assert resolved == {"306693"}


def test_task_done_flag_uses_board_column_type() -> None:
    assert task_done_flag({"board_column": {"id": 1, "type": "completed", "name": "Done"}}) is True
    assert task_done_flag({"board_column_id": 1, "name": "Open"}) is False


def test_board_column_filter_requested_ignores_workflow_status_active() -> None:
    from otask_mcp.tools._tasks_helpers import _board_column_filter_requested

    assert _board_column_filter_requested(column_value=None, status_id="active") is False
    assert _board_column_filter_requested(column_value="done", status_id=None) is True
    assert _board_column_filter_requested(column_value=None, status_id="306693") is True


class RoutingFakeClient:
    def __init__(self, routes: dict[str, Any]) -> None:
        self.routes = routes
        self.requests: list[dict[str, Any]] = []

    async def __aenter__(self) -> RoutingFakeClient:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        return None

    async def close(self) -> None:
        return None

    async def login(self) -> dict[str, Any]:
        return {"token": "t"}

    async def request(
        self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any
    ) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        matches = [
            (prefix, payload)
            for prefix, payload in self.routes.items()
            if path.startswith(prefix) or path == prefix
        ]
        if matches:
            _, payload = max(matches, key=lambda item: len(item[0]))
            return payload
        return {"data": []}


@pytest.mark.asyncio()
async def test_tasks_list_enriches_stale_board_column_from_project_board(
    fake_setup: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from otask_mcp import server

    project_slug = "proj-brand"
    board_slug = "board-1"
    fake_setup["response"] = {
        "data": [
            {
                "id": 2,
                "slug": "done-task",
                "name": "Done",
                "project_id": 10,
                "project": {"id": 10, "slug": project_slug},
                "board_column_id": 306690,
            }
        ]
    }

    routes = {
        f"/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/{project_slug}/boards": {
            "data": [{"id": 59834, "slug": board_slug, "name": "Board"}]
        },
        f"/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/{project_slug}/boards/{board_slug}": {
            "data": {
                "columns": [
                    {"id": 306690, "name": "Сделать", "type": "new", "tasks": []},
                    {
                        "id": 306693,
                        "name": "Завершено",
                        "type": "completed",
                        "tasks": [{"id": 2, "slug": "done-task", "name": "Done"}],
                    },
                ]
            }
        },
    }

    routing_client = RoutingFakeClient(routes)

    class Wrapper:
        async def __aenter__(self) -> RoutingFakeClient:
            return routing_client

        async def __aexit__(self, *exc_info: object) -> None:
            return None

        async def close(self) -> None:
            return None

        async def login(self) -> dict[str, Any]:
            return {"token": "t"}

        async def request(
            self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any
        ) -> Any:
            if path.endswith("/tasks"):
                return fake_setup["response"]
            return await routing_client.request(method, path, params=params, **kwargs)

    monkeypatch.setattr(server, "_client_factory", lambda config=None: Wrapper())
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", lambda config=None: Wrapper())

    result = await server.otask_tasks_list(project=project_slug, ws_slug="00000000-0000-0000-0000-000000000001")

    assert result["ok"] is True
    assert result["_meta"]["kanban_enriched"] is True
    task_row = result["data"]["data"][0]
    assert task_row["board_column_id"] == 306693


@pytest.mark.asyncio()
async def test_tasks_list_numeric_project_id_resolves_to_slug(
    fake_setup: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Caller-supplied numeric project ID resolves to slug from task data for board endpoint."""
    from otask_mcp import server

    project_slug = "proj-brand"
    board_slug = "board-1"
    # Numeric project ID = 10, task data has project.slug = "proj-brand"
    fake_setup["response"] = {
        "data": [
            {
                "id": 2,
                "slug": "done-task",
                "name": "Done",
                "project_id": 10,
                "project": {"id": 10, "slug": project_slug},
                "board_column_id": 306690,
            }
        ]
    }

    routes = {
        f"/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/{project_slug}/boards": {
            "data": [{"id": 59834, "slug": board_slug, "name": "Board"}]
        },
        f"/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/{project_slug}/boards/{board_slug}": {
            "data": {
                "columns": [
                    {"id": 306690, "name": "Сделать", "type": "new", "tasks": []},
                    {
                        "id": 306693,
                        "name": "Завершено",
                        "type": "completed",
                        "tasks": [{"id": 2, "slug": "done-task", "name": "Done"}],
                    },
                ]
            }
        },
    }

    routing_client = RoutingFakeClient(routes)

    class Wrapper:
        async def __aenter__(self) -> RoutingFakeClient:
            return routing_client

        async def __aexit__(self, *exc_info: object) -> None:
            return None

        async def close(self) -> None:
            return None

        async def login(self) -> dict[str, Any]:
            return {"token": "t"}

        async def request(
            self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any
        ) -> Any:
            if path.endswith("/tasks"):
                return fake_setup["response"]
            return await routing_client.request(method, path, params=params, **kwargs)

    monkeypatch.setattr(server, "_client_factory", lambda config=None: Wrapper())
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", lambda config=None: Wrapper())

    # Pass numeric project ID (int) — should resolve to slug "proj-brand" from task data
    result = await server.otask_tasks_list(
        project=10,
        ws_slug="00000000-0000-0000-0000-000000000001",
    )

    assert result["ok"] is True
    assert result["_meta"]["kanban_enriched"] is True
    task_row = result["data"]["data"][0]
    assert task_row["board_column_id"] == 306693


@pytest.mark.asyncio()
async def test_tasks_list_numeric_project_id_unresolvable_skips_enrichment(
    fake_setup: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Numeric project ID with no matching task data skips board enrichment; result stays successful."""
    from otask_mcp import server

    project_slug = "proj-brand"
    fake_setup["response"] = {
        "data": [
            {
                "id": 2,
                "slug": "done-task",
                "name": "Done",
                "project_id": 10,
                "project": {"id": 10, "slug": project_slug},
                "board_column_id": 306690,
            }
        ]
    }

    # Use project=999 — no task has project_id 999, so slug resolution fails
    result = await server.otask_tasks_list(
        project=999,
        ws_slug="00000000-0000-0000-0000-000000000001",
    )

    # Result must still be successful
    assert result["ok"] is True
    # Board enrichment should be skipped with honest metadata
    assert result["_meta"].get("board_enrichment_skipped") is True
    assert "board_enrichment_reason" in result["_meta"]
    # No kanban enrichment occurred
    assert result["_meta"].get("kanban_enriched") is not True
    # No board API calls were made (would fail with 404 on numeric ID)
    client = fake_setup["clients"][0]
    board_reqs = [r for r in client.requests if "boards" in r.get("path", "")]
    assert not board_reqs, f"Board API was called but should have been skipped: {board_reqs}"


@pytest.mark.asyncio()
async def test_tasks_list_column_value_done_filters_completed_tasks(
    fake_setup: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from otask_mcp import server

    project_slug = "proj-brand"
    board_slug = "board-1"
    fake_setup["response"] = {
        "data": [
            {"id": 1, "slug": "open-task", "name": "Open", "project": {"slug": project_slug}, "board_column_id": 306690},
            {"id": 2, "slug": "done-task", "name": "Done", "project": {"slug": project_slug}, "board_column_id": 306690},
        ]
    }

    routes = {
        f"/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/{project_slug}/boards": {
            "data": [{"id": 59834, "slug": board_slug}]
        },
        f"/api/v1/ws/00000000-0000-0000-0000-000000000001/projects/{project_slug}/boards/{board_slug}": {
            "data": {
                "columns": [
                    {"id": 306690, "name": "Сделать", "type": "new", "tasks": [{"id": 1, "slug": "open-task"}]},
                    {"id": 306693, "name": "Завершено", "type": "completed", "tasks": [{"id": 2, "slug": "done-task"}]},
                ]
            }
        },
    }

    routing_client = RoutingFakeClient(routes)

    class Wrapper:
        async def __aenter__(self) -> RoutingFakeClient:
            return routing_client

        async def __aexit__(self, *exc_info: object) -> None:
            return None

        async def close(self) -> None:
            return None

        async def login(self) -> dict[str, Any]:
            return {"token": "t"}

        async def request(
            self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any
        ) -> Any:
            if path.endswith("/tasks"):
                return fake_setup["response"]
            return await routing_client.request(method, path, params=params, **kwargs)

    wrapper = Wrapper()
    monkeypatch.setattr(server, "_client_factory", lambda config=None: wrapper)
    monkeypatch.setattr(server, "_DEFAULT_CLIENT_FACTORY", lambda config=None: wrapper)

    result = await server.otask_tasks_list(
        project=project_slug,
        column_value="done",
        ws_slug="00000000-0000-0000-0000-000000000001",
    )

    assert result["ok"] is True
    assert len(result["data"]["data"]) == 1
    assert result["data"]["data"][0]["slug"] == "done-task"
    assert result["data"]["data"][0]["board_column_id"] == 306693


def test_resolve_project_ref_to_slug_slug_passthrough() -> None:
    """Non-numeric refs are returned as-is (already a slug)."""
    from otask_mcp.tools._tasks_helpers import _resolve_project_ref_to_slug

    assert _resolve_project_ref_to_slug("proj-brand", []) == "proj-brand"
    assert _resolve_project_ref_to_slug("my-project", []) == "my-project"
    assert _resolve_project_ref_to_slug("proj_123", []) == "proj_123"


def test_resolve_project_ref_to_slug_numeric_matched_via_project_id() -> None:
    """Numeric ref resolves via task.project_id -> project.slug."""
    from otask_mcp.tools._tasks_helpers import _resolve_project_ref_to_slug

    tasks = [
        {"id": 1, "project_id": 42, "project": {"id": 42, "slug": "proj-alpha"}},
        {"id": 2, "project_id": 99, "project": {"id": 99, "slug": "proj-beta"}},
    ]
    assert _resolve_project_ref_to_slug(42, tasks) == "proj-alpha"
    assert _resolve_project_ref_to_slug("99", tasks) == "proj-beta"


def test_resolve_project_ref_to_slug_numeric_matched_via_project_obj_id() -> None:
    """Numeric ref resolves via task.project.id even without project_id field."""
    from otask_mcp.tools._tasks_helpers import _resolve_project_ref_to_slug

    tasks = [
        {"id": 1, "project": {"id": 42, "slug": "proj-alpha"}},
    ]
    assert _resolve_project_ref_to_slug(42, tasks) == "proj-alpha"


def test_resolve_project_ref_to_slug_matches_string_project_ids() -> None:
    """Numeric references match project identifiers returned as strings by the API."""
    from otask_mcp.tools._tasks_helpers import _resolve_project_ref_to_slug

    tasks = [
        {"id": 1, "project_id": "42", "project": {"id": "42", "slug": "proj-alpha"}},
    ]
    assert _resolve_project_ref_to_slug(42, tasks) == "proj-alpha"


def test_resolve_project_ref_to_slug_numeric_unresolved() -> None:
    """Numeric ref with no matching task data returns None."""
    from otask_mcp.tools._tasks_helpers import _resolve_project_ref_to_slug

    tasks = [
        {"id": 1, "project_id": 10, "project": {"id": 10, "slug": "proj-brand"}},
    ]
    assert _resolve_project_ref_to_slug(999, tasks) is None
    assert _resolve_project_ref_to_slug("999", tasks) is None


def test_resolve_project_ref_to_slug_none_or_empty() -> None:
    """None or empty ref returns None."""
    from otask_mcp.tools._tasks_helpers import _resolve_project_ref_to_slug

    assert _resolve_project_ref_to_slug(None, []) is None
    assert _resolve_project_ref_to_slug("", []) is None
    assert _resolve_project_ref_to_slug("  ", []) is None
