"""Tests for v1.3.1 CRM/finance fixes: company/contact get, contact-company link, payment int id."""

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
from otask_mcp.tools._envelopes import lookup_payment_slug_by_id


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


class PaymentListClient(FakeClient):
    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if path.endswith("/payments") and method == "GET":
            return {
                "data": [
                    {"id": 209433, "slug": "082cf925-eda3-4a5d-a062-59d035c5f18b"},
                    {"id": 209434, "slug": "8f55ec09-f58c-4a6a-818c-0dd4476d1c71"},
                ],
                "meta": {"last_page": 1},
            }
        if path.endswith("/payments/082cf925-eda3-4a5d-a062-59d035c5f18b") and method == "GET":
            return {
                "slug": "082cf925-eda3-4a5d-a062-59d035c5f18b",
                "payment_date": "2026-01-01",
                "amount": 50000,
                "type_id": 200,
                "description": "Old description",
            }
        if path.endswith("/update") and method == "POST":
            return {"success": True}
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
        "response": {"data": {"id": 31609, "name": "Acme"}},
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


async def test_crm_company_get_accepts_company_id(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_company_get(company_id=31609)

    assert result["ok"] is True
    assert fake_setup["clients"][-1].requests[0]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/companies/31609"


async def test_crm_contact_get_accepts_contact_id(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_contact_get(contact_id=58789)

    assert result["ok"] is True
    assert fake_setup["clients"][-1].requests[0]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts/58789"


async def test_lookup_payment_slug_by_id() -> None:
    client = PaymentListClient()
    slug = await lookup_payment_slug_by_id(client, "00000000-0000-0000-0000-000000000001", 209433)
    assert slug == "082cf925-eda3-4a5d-a062-59d035c5f18b"


async def test_payment_update_accepts_payment_id(monkeypatch: pytest.MonkeyPatch, fake_setup: dict[str, Any]) -> None:
    clients: list[PaymentListClient] = []
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(PaymentListClient()) or clients[-1],
    )

    result = await server.otask_payment_update(payment_id=209433, amount=777)

    assert result["ok"] is True
    update_req = next(req for req in clients[-1].requests if req["path"].endswith("/update"))
    assert "082cf925-eda3-4a5d-a062-59d035c5f18b" in update_req["path"]
    assert update_req["json"]["amount"] == 777
