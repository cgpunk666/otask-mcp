"""CRM bulk delete resolution and post-delete verification."""

from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from tests.conftest_tools import FakeClient

WS = "00000000-0000-0000-0000-000000000001"


class CrmDeleteVerifyFakeClient(FakeClient):
    """DELETE succeeds; GET by id returns 404 (verified deletion)."""

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if method == "DELETE" and ("/crm/companies" in path or "/crm/contacts" in path):
            return {"success": True, "message": "success"}
        if method == "GET" and ("/crm/companies/" in path or "/crm/contacts/" in path):
            from otask_mcp.client import OtaskAPIError

            raise OtaskAPIError(
                status_code=404,
                method="GET",
                path=path,
                message="not found",
            )
        return await super().request(method, path, params=params, **kwargs)


class CrmDeleteStillPresentFakeClient(FakeClient):
    """Simulate upstream bug: DELETE ok but GET by id still returns the row."""

    def __init__(self, *, entity_id: int = 99) -> None:
        super().__init__()
        self.entity_id = entity_id

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if method == "DELETE" and "/crm/companies" in path:
            return {"success": True}
        if method == "GET" and path.endswith(f"/crm/companies/{self.entity_id}"):
            return {"success": True, "data": {"id": self.entity_id, "name": "Still here", "deleted_at": None}}
        return await super().request(method, path, params=params, **kwargs)


async def test_crm_company_delete_sends_lists_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    client = CrmDeleteVerifyFakeClient()
    monkeypatch.setattr(server, "_get_client", lambda config=None: client)

    result = await server.otask_crm_company_delete(company_ids=[1, 2], ws_slug=WS)

    assert result["ok"] is True
    delete_req = next(r for r in client.requests if r["method"] == "DELETE")
    assert delete_req["json"] == {"lists": [1, 2]}
    assert result["_meta"]["delete_verified"] is True


async def test_crm_company_delete_company_slugs_numeric_strings(monkeypatch: pytest.MonkeyPatch) -> None:
    client = CrmDeleteVerifyFakeClient()
    monkeypatch.setattr(server, "_get_client", lambda config=None: client)

    result = await server.otask_crm_company_delete(company_slugs=["42", 7], ws_slug=WS)

    assert result["ok"] is True
    delete_req = next(r for r in client.requests if r["method"] == "DELETE")
    assert delete_req["json"] == {"lists": [42, 7]}


async def test_crm_company_delete_not_verified_sets_ok_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = CrmDeleteStillPresentFakeClient(entity_id=99)
    monkeypatch.setattr(server, "_get_client", lambda config=None: client)

    result = await server.otask_crm_company_delete(company_ids=[99], ws_slug=WS)

    assert result["ok"] is False
    assert result["error_code"] == "delete_not_verified"
    assert result["still_present_ids"] == [99]


async def test_crm_company_delete_skip_verify(monkeypatch: pytest.MonkeyPatch) -> None:
    client = CrmDeleteStillPresentFakeClient(entity_id=5)
    monkeypatch.setattr(server, "_get_client", lambda config=None: client)

    result = await server.otask_crm_company_delete(
        company_ids=[5],
        ws_slug=WS,
        verify_deletion=False,
    )

    assert result["ok"] is True
    assert "_meta" not in result or result.get("_meta", {}).get("delete_verified") is None
