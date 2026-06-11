"""Unit tests for Wave 3 fixes: CRM company, deal_id, articles, storage, cleanup."""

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
from otask_mcp.tools._crm_helpers import build_crm_company_api_body
from otask_mcp.tools._storage_helpers import extract_storage_root_folder_slug


class FakeClient:
    def __init__(self, response: Any = None) -> None:
        self.response = response if response is not None else {"data": {"id": 1, "slug": "item-1"}}
        self.requests: list[dict[str, Any]] = []

    def __enter__(self) -> FakeClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    async def login(self) -> dict[str, Any]:
        return {"token": "t"}

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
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


def test_company_api_body_maps_website_to_url_and_website() -> None:
    body = build_crm_company_api_body(name="Acme", website="https://acme.test")
    assert body == {"name": "Acme", "url": "https://acme.test", "website": "https://acme.test"}


async def test_crm_company_create_maps_website_to_url(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_company_create(name="Acme", website="https://acme.test")

    assert result["ok"] is True
    # Step 1: POST with just name
    all_reqs = [req for client in fake_setup["clients"] for req in client.requests]
    assert all_reqs[0]["json"] == {"name": "Acme"}
    # Step 2: GET custom-field definitions
    assert all_reqs[1]["method"] == "GET"
    assert all_reqs[1]["path"].endswith("/crm/companies/custom-fields")
    # Step 3: PATCH with website
    assert len(all_reqs) >= 3
    assert all_reqs[2]["method"] == "PATCH"
    assert all_reqs[2]["json"] == {
        "url": "https://acme.test",
        "website": "https://acme.test",
    }


async def test_crm_company_update_uses_company_id(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_company_update(company_id=31570, website="romashka.ru")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/companies/31570"
    assert fake_setup["clients"][-1].requests[-1]["json"] == {
        "url": "romashka.ru",
        "website": "romashka.ru",
    }


async def test_crm_deal_get_accepts_deal_id(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_get(deal_id=65243)

    assert result["ok"] is True
    assert fake_setup["clients"][-1].requests[0]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals/65243"


async def test_crm_deal_update_accepts_deal_id(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_deal_update(deal_id=65243, name="Updated")

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/crm/deals/65243"


async def test_article_update_accepts_parent_fields(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_article_update(
        "art-1",
        parent_id=38556,
        parent_slug="parent-slug",
    )

    assert result["ok"] is True
    assert fake_setup["clients"][-1].requests[-1]["json"] == {
        "parent_id": 38556,
        "parent_slug": "parent-slug",
    }


async def test_storage_create_folder_resolves_root_parent(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "meta": {"folder": {"slug": "root-folder-slug"}},
    }
    result = await server.otask_storage_create_folder(name="Clients")

    assert result["ok"] is True
    all_requests = [req for client in fake_setup["clients"] for req in client.requests]
    browse_req = next(req for req in all_requests if req["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages")
    create_req = next(req for req in all_requests if req["path"].endswith("/create-folder"))
    assert browse_req["method"] == "GET"
    assert create_req["json"] == {
        "folderNew": "Clients",
        "currentFolder": "root-folder-slug",
    }


def test_extract_storage_root_folder_slug_reads_meta_folder() -> None:
    slug = extract_storage_root_folder_slug(
        {"meta": {"folder": {"slug": "54efa36a-0339-4215-8ac5-1eb57d6d43c0"}}}
    )
    assert slug == "54efa36a-0339-4215-8ac5-1eb57d6d43c0"


async def test_workspace_cleanup_dry_run(monkeypatch: pytest.MonkeyPatch, fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": {
            "tasks": [
                {"id": 1, "slug": "t-1", "name": "TEST-prefix one"},
                {"id": 2, "slug": "t-2", "name": "Other"},
            ]
        },
        "meta": {"total": 2, "last_page": 1},
    }

    result = await server.otask_workspace_cleanup(
        ws_slug="00000000-0000-0000-0000-000000000001",
        prefix="TEST-",
        entity_types=["tasks"],
        confirm=False,
    )

    assert result["ok"] is True
    assert result["dry_run"] is True
    assert result["found"]["tasks"] == [
        {"id": 1, "slug": "t-1", "name": "TEST-prefix one", "ref": "t-1"}
    ]
    assert result["deleted"]["tasks"] == 0
