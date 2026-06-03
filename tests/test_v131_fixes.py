"""Tests for v1.3.1 simulation fixes: CRM company phone, deal auto-resolve, cleanup scope."""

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
from otask_mcp.tools._crm_helpers import build_crm_company_api_body, resolve_deal_funnel_and_status
from otask_mcp.tools._pagination import resolve_page_and_limit


def test_resolve_page_and_limit_maps_limit_to_per_page() -> None:
    page, per_page = resolve_page_and_limit(page=2, limit=5, per_page=25)
    assert page == 2
    assert per_page == 5


def test_resolve_page_and_limit_falls_back_to_per_page() -> None:
    page, per_page = resolve_page_and_limit(page=1, per_page=25)
    assert page == 1
    assert per_page == 25


class FakeClient:
    def __init__(self, response: Any = None) -> None:
        self.response = response if response is not None else {"data": {"id": 1, "slug": "item-1"}}
        self.requests: list[dict[str, Any]] = []

    def __enter__(self) -> FakeClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        return self.response


class RoutingFakeClient(FakeClient):
    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if path.endswith("/crm/funnels") and method == "GET":
            return {"funnels": [{"id": 7, "name": "Main funnel"}]}
        if path.endswith("/crm/funnels/statuses") and method == "POST":
            return {"statuses": [{"id": 3, "name": "New lead"}]}
        if path.endswith("/crm/deals") and method == "POST":
            return {"data": {"id": 55, "name": kwargs.get("json", {}).get("name")}}
        return self.response


@pytest.fixture()
def fake_setup(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(
            user="user",
            password="pw",
            base_url="https://api.test",
            default_ws_slug="00000000-0000-0000-0000-000000000001",
        ),
        "response": {"data": {"id": 42, "slug": "item-42"}},
    }
    clients: list[FakeClient] = []

    monkeypatch.setattr(server, "_config_factory", lambda: state["config"])

    def client_factory() -> FakeClient:
        client = FakeClient(response=state["response"])
        clients.append(client)
        return client

    monkeypatch.setattr(server, "_client_factory", lambda config=None: client_factory())
    state["clients"] = clients
    return state


def test_company_api_body_maps_phone_not_native_inn() -> None:
    body = build_crm_company_api_body(name="Acme", phone="79001234567", inn="7701234567")
    assert body == {"name": "Acme", "phone": "79001234567"}
    assert "inn" not in body


async def test_crm_company_update_accepts_phone_email_address_inn(
    fake_setup: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.test_phase2_gap_closure import RoutingFakeClient

    client = RoutingFakeClient()
    monkeypatch.setattr(server, "_get_client", lambda config=None: client)

    result = await server.otask_crm_company_update(
        company_id=31570,
        phone="79001234567",
        email="info@acme.test",
        address="Moscow",
        inn="7701234567",
    )

    assert result["ok"] is True
    assert client.requests[-1]["json"] == {
        "phone": "79001234567",
        "email": "info@acme.test",
        "address": "Moscow",
        "_7": "7701234567",
    }


async def test_resolve_deal_funnel_and_status_auto_selects_first() -> None:
    client = RoutingFakeClient()

    def _is_missing(value: Any) -> bool:
        return value is None or (isinstance(value, str) and not value.strip())

    funnel_id, status_id, error = await resolve_deal_funnel_and_status(
        client,
        "main",
        None,
        None,
        is_missing=_is_missing,
    )

    assert error is None
    assert funnel_id == 7
    assert status_id == 3


async def test_crm_deal_create_auto_resolves_funnel_status(monkeypatch: pytest.MonkeyPatch, fake_setup: dict[str, Any]) -> None:
    clients: list[RoutingFakeClient] = []

    def routing_factory() -> RoutingFakeClient:
        client = RoutingFakeClient()
        clients.append(client)
        return client

    monkeypatch.setattr(server, "_client_factory", lambda config=None: routing_factory())

    result = await server.otask_crm_deal_create(name="Simple deal", funnel_id=7)

    assert result["ok"] is True
    assert result["auto_resolved"] == {"funnel_id": 7, "status_id": 3}
    deal_request = next(req for req in clients[-1].requests if req["path"].endswith("/crm/deals"))
    assert deal_request["json"] == {
        "name": "Simple deal",
        "funnel_id": 7,
        "status_id": 3,
    }


async def test_workspace_cleanup_finds_payments_by_description(monkeypatch: pytest.MonkeyPatch, fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "items": [
            {"id": 10, "slug": "pay-10", "description": "FullSim Invoice #1"},
            {"id": 11, "slug": "pay-11", "description": "Other payment"},
        ],
        "meta": {"total": 2, "last_page": 1},
    }

    result = await server.otask_workspace_cleanup(
        ws_slug="00000000-0000-0000-0000-000000000001",
        prefix="FullSim",
        entity_types=["payments"],
        confirm=False,
    )

    assert result["ok"] is True
    assert result["found"]["payments"] == [
        {"id": 10, "slug": "pay-10", "name": "FullSim Invoice #1", "ref": "pay-10"}
    ]


async def test_workspace_cleanup_finds_projects_and_crm(monkeypatch: pytest.MonkeyPatch, fake_setup: dict[str, Any]) -> None:
    responses: dict[tuple[str, str], Any] = {
        ("GET", "/api/v1/ws/00000000-0000-0000-0000-000000000001/panel/projects"): {
            "items": [{"id": 46787, "slug": "proj-slug", "name": "FullSim Sprint"}],
            "meta": {"last_page": 1},
        },
        ("POST", "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/companies"): {
            "items": [{"id": 31607, "name": "FullSim Client Co"}],
            "meta": {"last_page": 1},
        },
        ("GET", "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels"): {"funnels": [{"id": 9097, "name": "Sales"}]},
        ("POST", "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/9097/deals/list"): {
            "items": [{"id": 65252, "name": "FullSim Deal"}],
            "meta": {"last_page": 1},
        },
    }

    class MultiFakeClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            return responses.get((method, path), {"items": [], "meta": {"last_page": 1}})

    clients: list[MultiFakeClient] = []
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(MultiFakeClient()) or clients[-1],
    )

    result = await server.otask_workspace_cleanup(
        ws_slug="00000000-0000-0000-0000-000000000001",
        prefix="FullSim",
        entity_types=["projects", "crm_companies", "crm_deals"],
        confirm=False,
    )

    assert result["found"]["projects"][0]["name"] == "FullSim Sprint"
    assert result["found"]["crm_companies"][0]["name"] == "FullSim Client Co"
    assert result["found"]["crm_deals"][0]["name"] == "FullSim Deal"
