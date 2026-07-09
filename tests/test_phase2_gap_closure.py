"""Phase 2 gap-closure tools — async contract tests."""

from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.tools._crm_helpers import (
    build_crm_custom_field_maps,
    decode_company_custom_fields,
    encode_named_custom_fields,
    enrich_crm_company_record,
    prepare_crm_company_write_body,
)
from tests.conftest_tools import FakeClient, last_request

WS = "00000000-0000-0000-0000-000000000001"


class RoutingFakeClient(FakeClient):
    """Route GET custom-fields vs other paths for company write tests."""

    def __init__(self) -> None:
        super().__init__(
            default_response={
                "ok": True,
                "data": {"id": 1, "slug": "company-1", "name": "Acme"},
            }
        )

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if method == "GET" and path.endswith("/crm/companies/custom-fields"):
            return {
                "data": [
                    {"id": 7, "name": "INN"},
                    {"id": 9, "name": "Tier"},
                ]
            }
        if method in ("POST", "PATCH") and "/crm/companies" in path:
            return {"ok": True, "data": {"id": 1, "slug": "company-1", "name": "Acme"}}
        return await super().request(method, path, params=params, **kwargs)


def test_encode_named_custom_fields_maps_names_to_ids() -> None:
    name_to_id = {"tier": 9, "inn": 7}
    encoded, unknown = encode_named_custom_fields({"Tier": "A", "INN": "7700"}, name_to_id=name_to_id)
    assert encoded == {"_9": "A", "_7": "7700"}
    assert unknown == []


def test_decode_company_custom_fields_round_trip() -> None:
    _, id_to_name = build_crm_custom_field_maps([{"id": 9, "name": "Tier"}])
    company = {"name": "Acme", "_9": "A"}
    assert decode_company_custom_fields(company, id_to_name=id_to_name) == {"Tier": "A"}


def test_enrich_crm_company_adds_website_alias() -> None:
    enriched = enrich_crm_company_record({"url": "https://acme.test"})
    assert enriched["website"] == "https://acme.test"


async def test_prepare_crm_company_write_body_routes_inn() -> None:
    client = RoutingFakeClient()
    body, meta = await prepare_crm_company_write_body(
        client,
        WS,
        {"name": "Acme"},
        inn="7700123456",
    )
    assert "inn" not in body
    assert body.get("_7") == "7700123456"
    assert meta == {}


async def test_crm_company_create_encodes_custom_fields(
    fake_setup: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = RoutingFakeClient()
    monkeypatch.setattr(server, "_get_client", lambda config=None: client)

    result = await server.otask_crm_company_create(
        name="Acme",
        custom_fields={"Tier": "Gold"},
        inn="123",
    )

    assert result["ok"] is True
    # Step 1: POST create with name only
    assert client.requests[0]["json"] == {"name": "Acme"}
    # Step 2: GET custom-field definitions (from prepare_crm_company_write_body)
    assert client.requests[1]["method"] == "GET"
    assert client.requests[1]["path"].endswith("/crm/companies/custom-fields")
    # Step 3: PATCH with encoded custom fields
    assert len(client.requests) >= 3
    patch_req = client.requests[2]
    assert patch_req["method"] == "PATCH"
    assert patch_req["json"]["_9"] == "Gold"
    assert patch_req["json"]["_7"] == "123"
    assert "inn" not in patch_req["json"]


async def test_crm_company_custom_fields_list(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_company_custom_fields_list()
    assert result["ok"] is True
    assert last_request(fake_setup)["path"].endswith("/crm/companies/custom-fields")


async def test_crm_company_delete_bulk(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_crm_bulk_delete import CrmDeleteVerifyFakeClient

    client = CrmDeleteVerifyFakeClient()
    monkeypatch.setattr(server, "_get_client", lambda config=None: client)

    result = await server.otask_crm_company_delete(company_ids=[1, 2], ws_slug=WS)
    assert result["ok"] is True
    delete_req = next(r for r in client.requests if r["method"] == "DELETE")
    assert delete_req["json"] == {"lists": [1, 2]}


async def test_crm_deal_complete(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_complete(deal_id=99, completed=True)
    assert result["ok"] is True
    assert "/crm/deals/99/complete" in last_request(fake_setup)["path"]


async def test_crm_tasks_list(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_tasks_list(page=1, per_page=20)
    assert result["ok"] is True
    # otask_crm_tasks_list uses POST /crm/tasks (column/kanban view).
    # otask_crm_tasks_list_view uses POST /crm/tasks/list (flat list view).
    assert last_request(fake_setup)["path"].endswith("/crm/tasks")


async def test_custom_fields_list(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_fields_list()
    assert result["ok"] is True
    assert last_request(fake_setup)["path"].endswith("/tasks/custom-fields")


async def test_payment_category_get(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_payment_category_get(category=5)
    assert result["ok"] is True
    assert last_request(fake_setup)["path"].endswith("/payments/categories/5")


async def test_clients_delete(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_clients_delete(client_ids=["c-1"])
    assert result["ok"] is True
    assert last_request(fake_setup)["path"].endswith("/clients/destroy")


async def test_role_delete(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_role_delete(role_slug="admin")
    assert result["ok"] is True
    assert last_request(fake_setup)["path"].endswith("/roles/admin/destroy")


async def test_task_comment_update(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_comment_update("task-1", comment_slug=42, comment="Updated text")
    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["path"].endswith("/tasks/task-1/comments/42/update")
    assert req["json"] == {"comment": "Updated text"}


async def test_article_duplicate(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_duplicate("art-1")
    assert result["ok"] is True
    assert last_request(fake_setup)["path"].endswith("/articles/art-1/duplicate")


async def test_crm_company_create_missing_ws() -> None:
    result = await server.otask_crm_company_custom_fields_list(ws_slug="")
    assert result["ok"] is False
