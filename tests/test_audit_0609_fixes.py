"""Regression tests for 2026-06-09 live-audit issues #030, #031, #032."""

from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from otask_mcp.tools._destructive_preview import _unwrap_record
from otask_mcp.tools._storage_helpers import (
    build_media_id_slug_map,
    split_media_identifiers,
)
from tests.conftest_tools import last_request

WS = "00000000-0000-0000-0000-000000000001"


# ── #030 task_column_create default color ────────────────────────────────────


async def test_task_column_create_applies_default_color(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"data": {"id": 7, "name": "Col"}}

    result = await server.otask_task_column_create(name="Col", board_id=59845)

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"]["color"] == "#579DF8"
    assert result["_meta"]["default_color_applied"] == "#579DF8"


async def test_task_column_create_keeps_explicit_color(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {"data": {"id": 8}}

    result = await server.otask_task_column_create(name="Col", color="#FF0000")

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["json"]["color"] == "#FF0000"
    assert "default_color_applied" not in result.get("_meta", {})


async def test_task_column_create_422_color_hint(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(
        status_code=422,
        method="POST",
        path=f"/api/v1/ws/{WS}/tasks/columns",
        body={"message": "Поле цвет обязательно для заполнения"},
        message="validation failed",
    )

    result = await server.otask_task_column_create(name="Col", color="not-a-color")

    assert result["ok"] is False
    assert "'color'" in result["hint"]
    assert "#579DF8" in result["hint"]


# ── #031 storage_delete numeric id resolution ────────────────────────────────


def test_split_media_identifiers() -> None:
    slugs, numeric = split_media_identifiers(["94db82de-aa", "257447", 257460, " ", "x-1"])

    assert slugs == ["94db82de-aa", "x-1"]
    assert numeric == ["257447", "257460"]


def test_build_media_id_slug_map_nested() -> None:
    payload = {
        "data": {
            "folders": [
                {"id": 257447, "slug": "94db82de-1"},
                {"id": 257460, "slug": "94db82de-2", "children": [{"id": 9, "slug": "deep-slug"}]},
            ],
            "files": [{"id": 300, "slug": "file-slug"}],
        }
    }

    mapping = build_media_id_slug_map(payload)

    assert mapping["257447"] == "94db82de-1"
    assert mapping["257460"] == "94db82de-2"
    assert mapping["9"] == "deep-slug"
    assert mapping["300"] == "file-slug"


class _RoutingClient:
    """Fake client that routes responses by (method, path-substring)."""

    def __init__(self, routes: list[tuple[str, str, Any]]) -> None:
        self.routes = routes
        self.requests: list[dict[str, Any]] = []

    async def request(self, method: str, path: str, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, **kwargs})
        for r_method, r_sub, response in self.routes:
            if method == r_method and r_sub in path:
                if isinstance(response, OtaskAPIError):
                    raise response
                return response
        raise AssertionError(f"Unexpected request {method} {path}")

    async def close(self) -> None:
        return None


@pytest.fixture()
def routing_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"client": None}
    config = OtaskConfig(user="u", password="p", base_url="https://api.test", default_ws_slug=WS)

    def config_factory() -> OtaskConfig:
        return config

    def client_factory(_config: OtaskConfig | None = None) -> _RoutingClient:
        client = _RoutingClient(state["routes"])
        state["client"] = client
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    return state


async def test_storage_delete_resolves_numeric_ids(routing_setup: dict[str, Any]) -> None:
    routing_setup["routes"] = [
        ("GET", "/storages", {"data": {"folders": [{"id": 257447, "slug": "94db82de-1"}]}}),
        ("DELETE", "/storages/media/destroy", {"ok": True}),
    ]

    result = await server.otask_storage_delete(media_ids=[257447, "explicit-slug"])

    assert result["ok"] is True
    assert result["_meta"]["resolved_media_ids"] == {"257447": "94db82de-1"}
    delete_req = routing_setup["client"].requests[-1]
    assert delete_req["method"] == "DELETE"
    assert sorted(delete_req["json"]["lists"]) == ["94db82de-1", "explicit-slug"]


async def test_storage_delete_unresolved_numeric_id_returns_hint(
    routing_setup: dict[str, Any],
) -> None:
    routing_setup["routes"] = [
        ("GET", "/storages", {"data": {"folders": [{"id": 1, "slug": "other"}]}}),
    ]

    result = await server.otask_storage_delete(media_ids=[257447])

    assert result["ok"] is False
    assert "257447" in result["error"]
    assert "otask_storage_browse" in result["error"]
    # DELETE was never attempted
    assert all(r["method"] == "GET" for r in routing_setup["client"].requests)


async def test_storage_delete_slug_only_skips_browse(routing_setup: dict[str, Any]) -> None:
    routing_setup["routes"] = [
        ("DELETE", "/storages/media/destroy", {"ok": True}),
    ]

    result = await server.otask_storage_delete(media_ids=["94db82de-1"])

    assert result["ok"] is True
    assert "_meta" not in result or "resolved_media_ids" not in result.get("_meta", {})
    assert len(routing_setup["client"].requests) == 1


async def test_storage_delete_404_includes_slug_hint(routing_setup: dict[str, Any]) -> None:
    routing_setup["routes"] = [
        (
            "DELETE",
            "/storages/media/destroy",
            OtaskAPIError(
                status_code=404,
                method="DELETE",
                path=f"/api/v1/ws/{WS}/storages/media/destroy",
                message="Файлы не найдены",
            ),
        ),
    ]

    result = await server.otask_storage_delete(media_ids=["stale-slug"])

    assert result["ok"] is False
    assert "otask_storage_browse" in result["hint"]


# ── #032 crm_deal_delete preview enrichment ──────────────────────────────────


def test_unwrap_record_nested_data() -> None:
    record = _unwrap_record({"data": {"deal": {"id": 68992, "name": "Big Deal"}}})

    assert record["id"] == 68992
    assert record["name"] == "Big Deal"


async def test_crm_deal_delete_preview_includes_id_and_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OTASK_REQUIRE_CONFIRM_DESTRUCTIVE", "1")
    def _mock_deal_get(**_kwargs: Any) -> dict[str, Any]:
        return {
            "ok": True,
            "method": "GET",
            "endpoint": f"/api/v1/ws/{WS}/crm/deals/deal-slug",
            "data": {"data": {"id": 68992, "name": "Big Deal", "slug": "deal-slug"}},
        }

    tools = server.mcp._tool_manager._tools
    monkeypatch.setattr(tools["otask_crm_deal_get"], "fn", _mock_deal_get)
    monkeypatch.setattr(
        server,
        "_FULL_TOOL_REGISTRY",
        dict(server.mcp._tool_manager._tools),
        raising=False,
    )

    result = await server.otask_call(
        tool_name="otask_crm_deal_delete",
        args={"deal_id": 68992, "ws_slug": WS},
        confirm_destructive=False,
    )

    assert result["error_code"] == "confirmation_required"
    entity = result["entities"][0]
    assert entity["id"] == 68992
    assert entity["title"] == "Big Deal"
    assert entity.get("slug") == "deal-slug"


# ── RU search: «задача» top-3 prioritization ─────────────────────────────────


async def test_tool_search_ru_zadacha_top3_core_tools() -> None:
    result = await server.otask_tool_search(query="задача")

    top3 = [r["name"] for r in result["tools"][:3]]
    assert "otask_task_create" in top3
    assert "otask_tasks_list" in top3


async def test_tool_search_multiword_not_hijacked_by_single_token_boost() -> None:
    result = await server.otask_tool_search(query="delete task")

    top3 = [r["name"] for r in result["tools"][:3]]
    # Generic single-token boost (task_create/tasks_list/task_get) must not fire
    # on multi-word intents like "delete task".
    assert top3 != ["otask_task_create", "otask_tasks_list", "otask_task_get"]
    assert "otask_task_create" not in top3
