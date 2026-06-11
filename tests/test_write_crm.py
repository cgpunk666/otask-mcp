from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import FakeClient, last_request

# ---------------------------------------------------------------------------
# CRM Write tools
# ---------------------------------------------------------------------------


async def test_crm_contact_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_contact_create(
        name="Иван Петров",
        email="ivan@example.test",
        phone="+799****0000",
        company_id=31,
        position="Manager",
    )

    assert result["ok"] is True
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts/create",
        "params": None,
        "json": {
            "name": "Иван Петров",
            "email": "ivan@example.test",
            "phone": "+799****0000",
            "companies": [31],
            "post": "Manager",
        },
    }


async def test_crm_contact_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_contact_create(name="Елена")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Елена"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_crm_contact_create_validates_name_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_crm_contact_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts/create"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_crm_contact_update_patches_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_contact_update(
        "contact-42",
        name="Пётр",
        email="petr@example.test",
    )

    assert result["ok"] is True
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts/contact-42"
    assert last_request(fake_setup) == {
        "method": "PATCH",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts/contact-42",
        "params": None,
        "json": {"name": "Пётр", "email": "petr@example.test"},
    }


async def test_crm_contact_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_contact_update("contact-1", ws_slug="00000000-0000-0000-0000-000000000012", name="New Name")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/contacts/contact-1"


async def test_crm_contact_update_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_contact_update("contact-1")

    assert result["ok"] is False
    assert result["error"] == "CRM contact update body must not be empty"
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts/contact-1"
    assert fake_setup["clients"] == []


async def test_crm_company_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_company_create(
        name="ООО Ромашка",
        email="info@romashka.test",
        phone="+749****0000",
        website="https://romashka.test",
        address="Москва, ул. Ленина 1",
        description="Цветочный бизнес",
    )

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/companies/create"
    # Step 1: POST create with name only
    all_reqs = [req for client in fake_setup["clients"] for req in client.requests]
    assert all_reqs[0] == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/companies/create",
        "params": None,
        "json": {"name": "ООО Ромашка"},
    }
    # Step 2: GET custom-field definitions
    assert all_reqs[1]["method"] == "GET"
    assert all_reqs[1]["path"].endswith("/crm/companies/custom-fields")
    # Step 3: PATCH remaining fields
    assert len(all_reqs) >= 3
    patch_req = all_reqs[2]
    assert patch_req["method"] == "PATCH"
    assert patch_req["json"] == {
        "email": "info@romashka.test",
        "phone": "+749****0000",
        "url": "https://romashka.test",
        "website": "https://romashka.test",
        "address": "Москва, ул. Ленина 1",
        "description": "Цветочный бизнес",
    }


async def test_crm_company_create_with_only_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_company_create(name="Simple Corp")

    assert result["ok"] is True
    json_body = last_request(fake_setup)["json"]
    assert json_body == {"name": "Simple Corp"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_crm_company_create_validates_name_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_crm_company_create(**kwargs)

    assert result["ok"] is False
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_crm_deal_create_posts_required_and_optional_fields(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_create(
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
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals",
        "params": None,
        "json": {
            "name": "Enterprise licence",
            "funnel_id": 7,
            "status_id": 3,
            "amount": 150000,
            "contacts": [21],
            "companies": [31],
            "description": "Annual licence deal",
        },
    }


async def test_crm_deal_create_with_only_name(fake_setup: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    class RoutingClient(FakeClient):
        async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if self.error:
                raise self.error
            if path.endswith("/crm/funnels") and method == "GET":
                return {"funnels": [{"id": 1}]}
            if path.endswith("/crm/funnels/statuses"):
                return {"statuses": [{"id": 2}]}
            return self.response

    clients: list[RoutingClient] = []
    monkeypatch.setattr(
        server,
        "_client_factory",
        lambda config=None: clients.append(RoutingClient(response=fake_setup.get("response"))) or clients[-1],
    )

    result = await server.otask_crm_deal_create(name="Simple deal")

    assert result["ok"] is True
    deal_request = next(req for req in clients[-1].requests if req["path"].endswith("/crm/deals"))
    assert deal_request["json"] == {"name": "Simple deal", "funnel_id": 1, "status_id": 2}


async def test_crm_deal_create_exposes_deal_id_when_slug_null(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "success": True,
        "data": {"id": 66210, "slug": None, "name": "Orphan deal", "funnel_id": 1},
    }

    result = await server.otask_crm_deal_create(name="Orphan deal", funnel_id=1, status_id=2)

    assert result["ok"] is True
    assert result["deal_id"] == 66210
    assert result["deal_slug"] == "66210"
    assert result["_meta"]["slug_was_null"] is True


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_crm_deal_create_validates_name_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_create(**kwargs)

    assert result["ok"] is False
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_crm_deal_create_returns_helpful_error_on_invalid_status_id(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(
        status_code=404,
        method="POST",
        message="Этап не найден",
        path="/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals",
        body={},
    )
    result = await server.otask_crm_deal_create(name="Bad deal", funnel_id=1, status_id=999)

    assert result["ok"] is False
    assert "status_id belongs to the specified funnel_id" in result["error"]


async def test_crm_deal_update_patches_body_omitting_none(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_update(
        "deal-42",
        name="Updated deal",
        budget=200000,
    )

    assert result["ok"] is True
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals/deal-42"
    assert last_request(fake_setup) == {
        "method": "PATCH",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals/deal-42",
        "params": None,
        "json": {"name": "Updated deal", "amount": 200000},
    }


async def test_crm_deal_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_update("deal-1", ws_slug="00000000-0000-0000-0000-000000000012", status_id=5)

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000012/crm/deals/deal-1"


async def test_crm_deal_update_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_update("deal-1")

    assert result["ok"] is False
    assert result["error"] == "CRM deal update body must not be empty"
    assert result["method"] == "PATCH"
    assert fake_setup["clients"] == []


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
async def test_crm_write_tools_return_safe_error_when_ws_missing(
    fake_setup: dict[str, Any], tool: Any, args: dict[str, Any], endpoint: str
) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")

    result = await tool(**args)

    assert result["ok"] is False
    assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
    assert result["method"] in ("POST", "PATCH")
    assert result["endpoint"] == endpoint
    assert fake_setup["clients"] == []


# ---------------------------------------------------------------------------
# CRM write tools — API error propagation
# ---------------------------------------------------------------------------


async def test_crm_contact_create_propagates_api_error(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=422, method="POST", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts/create", body={"message": "duplicate"})

    result = await server.otask_crm_contact_create(name="Test")

    assert result["ok"] is False
    assert result["status_code"] == 422
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/contacts/create"


async def test_crm_deal_create_propagates_api_error(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=400, method="POST", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals", body={"message": "bad"})

    result = await server.otask_crm_deal_create(name="Test")

    assert result["ok"] is False
    assert result["status_code"] == 400
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals"


async def test_client_create_propagates_api_error(fake_setup: dict[str, Any]) -> None:
    fake_setup["error"] = OtaskAPIError(status_code=500, method="POST", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/clients/create", body={"message": "server error"})

    result = await server.otask_client_create(name="Test")

    assert result["ok"] is False
    assert result["status_code"] == 500
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/clients/create"


# ---------------------------------------------------------------------------
# CRM Funnel CRUD tests
# ---------------------------------------------------------------------------


async def test_crm_funnel_create_posts_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_create(name="Sales Pipeline")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels",
        "params": None,
        "json": {"name": "Sales Pipeline"},
    }


async def test_crm_funnel_create_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_create(name="Funnel", ws_slug="00000000-0000-0000-0000-000000000016")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000016/crm/funnels"


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_crm_funnel_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_create(**kwargs)

    assert result["ok"] is False
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels"
    assert result["missing_fields"] == ["name"]
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_crm_funnel_update_patches_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_update(funnel=5, name="Renamed Funnel")

    assert result["ok"] is True
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/5"
    assert last_request(fake_setup) == {
        "method": "PATCH",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/5",
        "params": None,
        "json": {"name": "Renamed Funnel"},
    }


async def test_crm_funnel_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_update(funnel=5, ws_slug="00000000-0000-0000-0000-000000000014", name="New")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/crm/funnels/5"


@pytest.mark.parametrize("body_kwargs", [{}, {"name": None}])
async def test_crm_funnel_update_rejects_empty_body(fake_setup: dict[str, Any], body_kwargs: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_update(funnel=5, **body_kwargs)

    assert result["ok"] is False
    assert result["error"] == "CRM funnel update body must not be empty"
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/5"
    assert fake_setup["clients"] == []


async def test_crm_funnel_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_delete(funnel=7)

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/7"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/7",
        "params": None,
    }


async def test_crm_funnel_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_delete(funnel=7, ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/crm/funnels/7"


# ---------------------------------------------------------------------------
# CRM Funnel Status CRUD tests
# ---------------------------------------------------------------------------


async def test_crm_funnel_status_create_posts_name_and_color(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_status_create(funnel=3, name="New Lead", color="#ff0000")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/3/statuses"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/3/statuses",
        "params": None,
        "json": {"name": "New Lead", "color": "#ff0000"},
    }


async def test_crm_funnel_status_create_omits_none_color(fake_setup: dict[str, Any]) -> None:
    await server.otask_crm_funnel_status_create(funnel=3, name="Status")

    assert last_request(fake_setup)["json"] == {"name": "Status"}


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_crm_funnel_status_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_status_create(funnel=3, **kwargs)

    assert result["ok"] is False
    assert result["missing_fields"] == ["name"]
    assert fake_setup["clients"] == []


async def test_crm_funnel_status_update_patches_name_and_color(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_status_update(funnel=3, status=10, name="Renamed", color="#00ff00")

    assert result["ok"] is True
    assert result["method"] == "PATCH"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/3/statuses/10"
    assert last_request(fake_setup) == {
        "method": "PATCH",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/3/statuses/10",
        "params": None,
        "json": {"name": "Renamed", "color": "#00ff00"},
    }


async def test_crm_funnel_status_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_status_update(funnel=3, status=10, ws_slug="00000000-0000-0000-0000-000000000014", name="X")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/crm/funnels/3/statuses/10"


@pytest.mark.parametrize("body_kwargs", [{}, {"name": None, "color": None}])
async def test_crm_funnel_status_update_rejects_empty_body(fake_setup: dict[str, Any], body_kwargs: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_status_update(funnel=3, status=10, **body_kwargs)

    assert result["ok"] is False
    assert result["error"] == "CRM funnel status update body must not be empty"
    assert fake_setup["clients"] == []


async def test_crm_funnel_status_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_status_delete(funnel=3, status=10)

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/3/statuses/10"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/funnels/3/statuses/10",
        "params": None,
    }


async def test_crm_funnel_status_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_funnel_status_delete(funnel=3, status=10, ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/crm/funnels/3/statuses/10"


