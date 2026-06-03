from __future__ import annotations

from typing import Any

from otask_mcp import server
from tests.conftest_tools import FakeClient

# otask_workspace_resolve tests
# ---------------------------------------------------------------------------

_WORKSPACE_FIXTURES = {
    "data": [
        {"slug": "097dae87-aaaa-bbbb-cccc-111111111111", "name": "My Workspace"},
        {"slug": "097dae87-aaaa-bbbb-cccc-222222222222", "name": "My Other Space"},
        {"slug": "097dae87-aaaa-bbbb-cccc-333333333333", "name": "Production"},
    ]
}


async def test_workspace_resolve_exact(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = await server.otask_workspace_resolve(query="My Workspace")

    assert result["ok"] is True
    assert result["resolved"]["slug"] == "097dae87-aaaa-bbbb-cccc-111111111111"
    assert result["resolved"]["name"] == "My Workspace"
    assert result["resolved"]["matched_by"] == "exact"
    assert result["ambiguous"] is False


async def test_workspace_resolve_prefix(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = await server.otask_workspace_resolve(query="my work")

    assert result["ok"] is True
    assert result["resolved"]["slug"] == "097dae87-aaaa-bbbb-cccc-111111111111"
    assert result["resolved"]["matched_by"] == "prefix"


async def test_workspace_resolve_contains(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = await server.otask_workspace_resolve(query="other")

    assert result["ok"] is True
    assert result["resolved"]["slug"] == "097dae87-aaaa-bbbb-cccc-222222222222"
    assert result["resolved"]["matched_by"] == "contains"


async def test_workspace_resolve_no_match(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = await server.otask_workspace_resolve(query="nonexistent")

    assert result["ok"] is False
    assert "No workspace matching" in result["error"]
    assert len(result["available"]) == 3


async def test_workspace_resolve_ambiguous(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = _WORKSPACE_FIXTURES
    result = await server.otask_workspace_resolve(query="my")

    assert result["ok"] is True
    assert result["ambiguous"] is True
    assert len(result["matches"]) == 2
    # "My Workspace" starts with "my" (prefix), "My Other Space" contains "my" → prefix first
    assert result["matches"][0]["matched_by"] == "prefix"


# ---------------------------------------------------------------------------
# otask_payments_summary & enriched otask_payments_list tests
# ---------------------------------------------------------------------------


def _setup_payments_response(
    state: dict[str, Any],
    payments: list[dict[str, Any]] | dict[str, Any],
    categories: list[dict[str, Any]] | None = None,
) -> None:
    """Configure fake_setup state to return specific payment/category data.

    Each call to _get_client creates a new FakeClient.  We assign a sequence
    of responses via a factory so the first client gets payments data and
    the second gets categories data.
    """
    call_index = {"n": 0}
    responses = [payments]
    if categories is not None:
        responses.append(categories)

    class _MultiResponseClient(FakeClient):
        async def request(self, method: str, path: str, **kwargs: Any) -> Any:
            idx = call_index["n"]
            call_index["n"] += 1
            if idx < len(responses):
                return responses[idx]
            return responses[-1]

    original_client_factory = state.get("_original_client_factory")

    def _factory(config: Any = None) -> _MultiResponseClient:
        return _MultiResponseClient()

    # Store so we only overwrite once
    if original_client_factory is None:
        state["_original_client_factory"] = True
    import otask_mcp.server as srv

    srv._client_factory = _factory


async def test_payments_summary_basic(fake_setup: dict[str, Any]) -> None:
    _setup_payments_response(
        fake_setup,
        payments=[
            {"id": 1, "amount": 1000, "type": 100, "category_id": None},
            {"id": 2, "amount": 500, "type": 200, "category_id": None},
            {"id": 3, "amount": 300, "type": 200, "category_id": None},
        ],
        categories=[],
    )

    result = await server.otask_payments_summary()

    assert result["ok"] is True
    assert result["total_income"] == 1000.0
    assert result["total_expense"] == 800.0
    assert result["net"] == 200.0
    assert result["burn_rate"] is None
    assert result["by_category"] == []
    assert result["_meta"]["payments_fetched"] == 3
    assert result["_meta"]["categories_fetched"] == 0


async def test_payments_summary_with_categories(fake_setup: dict[str, Any]) -> None:
    _setup_payments_response(
        fake_setup,
        payments=[
            {"id": 1, "amount": 5000, "type": 100, "category_id": 1},
            {"id": 2, "amount": 2000, "type": 200, "category_id": 2},
            {"id": 3, "amount": 1000, "type": 200, "category_id": 2},
            {"id": 4, "amount": 500, "type": 200, "category_id": 3},
        ],
        categories=[
            {"id": 1, "name": "Revenue", "type": "income"},
            {"id": 2, "name": "Salary", "type": "expense"},
            {"id": 3, "name": "Office", "type": "expense"},
        ],
    )

    result = await server.otask_payments_summary(
        date_from="2026-01-01",
        date_to="2026-01-31",
    )

    assert result["ok"] is True
    assert result["total_income"] == 5000.0
    assert result["total_expense"] == 3500.0
    assert result["net"] == 1500.0
    assert result["period"] == {"date_from": "2026-01-01", "date_to": "2026-01-31"}
    assert result["burn_rate"] is not None
    assert result["burn_rate"] == round(3500.0 / 30, 2)

    by_cat = {c["id"]: c for c in result["by_category"]}
    assert by_cat[2]["name"] == "Salary"
    assert by_cat[2]["amount"] == 3000.0
    assert by_cat[2]["count"] == 2
    assert by_cat[3]["name"] == "Office"
    assert by_cat[3]["amount"] == 500.0
    assert by_cat[3]["count"] == 1

    assert result["_meta"]["payments_fetched"] == 4
    assert result["_meta"]["categories_fetched"] == 3


async def test_payments_list_with_category_name(fake_setup: dict[str, Any]) -> None:
    _setup_payments_response(
        fake_setup,
        payments={
            "data": [
                {"id": 1, "amount": 100, "type": 200, "category_id": 5},
                {"id": 2, "amount": 200, "type": 100, "category_id": 10},
            ],
        },
        categories=[
            {"id": 5, "name": "Hardware", "type": "expense"},
            {"id": 10, "name": "Consulting", "type": "income"},
        ],
    )

    result = await server.otask_payments_list(include_category_name=True)

    assert result["ok"] is True
    assert result["_meta"]["category_names_resolved"] is True

    items = result["data"]["data"]
    assert items[0]["category_name"] == "Hardware"
    assert items[1]["category_name"] == "Consulting"


async def test_payments_list_max_items(fake_setup: dict[str, Any]) -> None:
    fake_setup["response"] = {
        "data": [
            {"id": 1, "amount": 100},
            {"id": 2, "amount": 200},
            {"id": 3, "amount": 300},
            {"id": 4, "amount": 400},
            {"id": 5, "amount": 500},
        ]
    }

    result = await server.otask_payments_list(max_items=3)

    assert result["ok"] is True
    items = result["data"]["data"]
    assert len(items) == 3
    assert items[0]["id"] == 1
    assert result["_meta"]["max_items_applied"] == 3


