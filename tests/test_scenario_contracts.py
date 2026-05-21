from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "scenario_contracts"

# Lightweight payload budgets to prevent accidental bloat.
# Keep scenario payloads compact for agent UX and transport efficiency.
PAYLOAD_BUDGET_BYTES: dict[str, int] = {
    "otask_tasks_for_member": 8_000,
    "otask_board_snapshot": 8_000,
    "otask_task_tree": 8_000,
}

# Scenario call-budget guideline for one user request:
# R1 target <= 3 API calls (best-effort operational gate, documented for reviewers).
SCENARIO_CALL_BUDGET_TARGET = 3


def _load_fixture(name: str) -> dict[str, Any]:
    payload = json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise AssertionError(f"Fixture {name} must be a JSON object")
    return payload


def _payload_size_bytes(payload: dict[str, Any]) -> int:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return len(encoded)


def _assert_common_success_shape(payload: dict[str, Any]) -> None:
    assert payload["ok"] is True
    assert isinstance(payload["method"], str) and payload["method"]
    assert isinstance(payload["endpoint"], str) and payload["endpoint"].startswith("/api/v1/")
    assert isinstance(payload["data"], dict)


def test_otask_tasks_for_member_contract_fixture_shape() -> None:
    payload = _load_fixture("otask_tasks_for_member")
    _assert_common_success_shape(payload)

    assert payload["method"] == "GET"
    data = payload["data"]
    assert {"count", "items", "meta", "pagination", "aggregates"}.issubset(data)
    assert isinstance(data["items"], list)
    assert data["count"] == len(data["items"])
    assert isinstance(data["aggregates"].get("by_project"), dict)
    assert isinstance(data["aggregates"].get("by_column"), dict)
    assert isinstance(payload.get("filters"), dict)


def test_otask_board_snapshot_contract_fixture_shape() -> None:
    payload = _load_fixture("otask_board_snapshot")
    _assert_common_success_shape(payload)

    assert payload["method"] == "GET"
    data = payload["data"]
    assert {"project", "board", "count", "total_before_limit", "truncated", "filters", "columns"}.issubset(data)
    assert isinstance(data["columns"], list)
    assert data["count"] <= data["total_before_limit"]

    bucket_count = 0
    for bucket in data["columns"]:
        assert {"column_key", "column_name", "count", "items"}.issubset(bucket)
        assert isinstance(bucket["items"], list)
        assert bucket["count"] == len(bucket["items"])
        bucket_count += bucket["count"]

    assert bucket_count == data["count"]


def test_otask_task_tree_contract_fixture_shape() -> None:
    payload = _load_fixture("otask_task_tree")
    _assert_common_success_shape(payload)

    assert payload["method"] == "POST"
    data = payload["data"]
    assert {"depth", "compact", "include_done", "counters", "root"}.issubset(data)
    assert 1 <= data["depth"] <= 6

    counters = data["counters"]
    assert {"total", "done", "open"}.issubset(counters)
    assert counters["total"] == counters["done"] + counters["open"]

    root = data["root"]
    assert {"id", "slug", "title", "done", "children"}.issubset(root)
    assert isinstance(root["children"], list)


def test_scenario_contract_fixtures_fit_payload_budgets() -> None:
    for scenario_name, budget_bytes in PAYLOAD_BUDGET_BYTES.items():
        payload = _load_fixture(scenario_name)
        size = _payload_size_bytes(payload)
        assert size <= budget_bytes, (
            f"{scenario_name} fixture payload is {size} bytes, exceeds budget {budget_bytes} bytes"
        )


def test_scenario_call_budget_guidance_constant_is_reasonable() -> None:
    assert SCENARIO_CALL_BUDGET_TARGET <= 3
