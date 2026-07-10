"""Offline contract tests for the GET-only live capability probe."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import scripts.probe_live_capabilities as probe  # type: ignore[import-untyped]

from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from otask_mcp.tool_inventory import build_inventory_from_server_path
from otask_mcp.utils.endpoint_routes import TOOL_ENDPOINT_MAP

WS_SLUG = "00000000-0000-0000-0000-000000000001"
ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT_PATH = ROOT / "docs" / "contracts" / "api-catalog-v1.json"
_OBSERVED_GHOST_MAP_ENTRIES = {
    "otask_account_get",
    "otask_account_update",
    "otask_workspace_settings",
    "otask_payments_envelopes_list",
    "otask_payments_envelope_create",
    "otask_payments_envelope_update",
    "otask_payments_envelope_delete",
    "otask_kanban_tags_list",
}


class FakeClient:
    """Minimal async client recording probe requests without network access."""

    def __init__(self, responses: dict[str, Any]) -> None:
        self.responses = responses
        self.requests: list[tuple[str, str, bool]] = []
        self.closed = False

    async def request(self, method: str, path: str, *, auth: bool = True) -> Any:
        self.requests.append((method, path, auth))
        response = self.responses[path]
        if isinstance(response, Exception):
            raise response
        return response

    async def aclose(self) -> None:
        self.closed = True


def _config() -> OtaskConfig:
    return OtaskConfig(api_token="test-token", base_url="https://api.test")


def test_safe_probe_manifest_is_get_only_and_has_no_entity_placeholders() -> None:
    """The live probe must remain bounded to explicitly safe collection routes."""
    assert probe.SAFE_PROBES
    assert all(spec.method == "GET" for spec in probe.SAFE_PROBES)
    placeholders = {
        placeholder
        for spec in probe.SAFE_PROBES
        for placeholder in re.findall(r"\{([^}]+)\}", spec.endpoint_template)
    }
    assert placeholders <= {"ws_slug"}
    assert {spec.tool_name for spec in probe.SAFE_PROBES} >= {
        "otask_workspace_statistics",
        "otask_clients_list",
    }


def test_safe_probe_manifest_only_targets_registered_catalog_backed_get_tools() -> None:
    """Every upstream probe must be backed by both MCP and the static API catalog."""
    inventory = build_inventory_from_server_path(ROOT / "src" / "otask_mcp" / "server.py")
    registry = {entry["name"] for entry in inventory["tools"]}
    catalog = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))["catalog_endpoints"]
    catalog_routes = {(entry["method"], entry["path"]) for entry in catalog}

    for spec in probe.SAFE_PROBES:
        assert spec.tool_name in registry
        assert TOOL_ENDPOINT_MAP.get(spec.tool_name) == (spec.method, spec.endpoint_template)
        assert (spec.method, spec.endpoint_template) in catalog_routes


def test_observed_ghost_routes_are_not_advertised_as_upstream_tools() -> None:
    """Local health and stale map entries cannot become live-probe targets."""
    assert TOOL_ENDPOINT_MAP["otask_health"] == ("LOCAL", "otask_health")
    assert _OBSERVED_GHOST_MAP_ENTRIES.isdisjoint(TOOL_ENDPOINT_MAP)


async def test_run_probes_sanitizes_success_values_and_counts_outcomes() -> None:
    responses = {
        "/api/v1/teams": {"status": "ok", "token": "must-not-leak"},
        f"/api/v1/ws/{WS_SLUG}/clients": {"items": [{"name": "must-not-leak"}]},
    }
    specs = (
        probe.ProbeSpec("otask_teams_list", "/api/v1/teams"),
        probe.ProbeSpec("otask_clients_list", "/api/v1/ws/{ws_slug}/clients"),
    )
    client = FakeClient(responses)

    report = await probe.run_probes(_config(), WS_SLUG, client=client, probes=specs)

    assert [request[0] for request in client.requests] == ["GET", "GET"]
    assert report["meta"]["scan_count"] == 2
    assert report["summary"]["ok"] == 2
    assert report["summary"]["total_probes"] == 2
    assert report["probes"][0]["result_preview_keys"] == ["status", "token"]
    assert "must-not-leak" not in str(report)
    assert "body" not in report["probes"][0]


async def test_run_probes_normalizes_feature_unavailable_without_recording_body() -> None:
    endpoint = f"/api/v1/ws/{WS_SLUG}/clients"
    client = FakeClient(
        {
            endpoint: OtaskAPIError(
                status_code=404,
                method="GET",
                path=endpoint,
                body={"error": "internal plan details must-not-leak"},
            )
        }
    )
    specs = (probe.ProbeSpec("otask_clients_list", "/api/v1/ws/{ws_slug}/clients"),)

    report = await probe.run_probes(_config(), WS_SLUG, client=client, probes=specs)

    item = report["probes"][0]
    assert item["status_code"] == 404
    assert item["error_code"] == "feature_unavailable"
    assert "must-not-leak" not in str(report)
    assert report["summary"]["feature_unavailable"] == 1


async def test_run_probes_closes_only_the_client_it_creates(monkeypatch: pytest.MonkeyPatch) -> None:
    owned = FakeClient({"/api/v1/teams": {"ok": True}})
    monkeypatch.setattr(probe, "OtaskClient", lambda config: owned)
    spec = (probe.ProbeSpec("otask_teams_list", "/api/v1/teams"),)

    await probe.run_probes(_config(), WS_SLUG, probes=spec)

    assert owned.closed is True


async def test_run_probes_redacts_workspace_uuid_from_normalized_guidance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    endpoint = f"/api/v1/ws/{WS_SLUG}/clients"
    client = FakeClient({endpoint: OtaskAPIError(status_code=404, method="GET", path=endpoint)})
    monkeypatch.setattr(
        probe,
        "_normalize_error",
        lambda error, *, method, endpoint: {
            "error_code": "not_found",
            "hint": f"Workspace {WS_SLUG} was not found.",
            "alternative_tool": f"inspect-{WS_SLUG}",
        },
    )

    report = await probe.run_probes(
        _config(),
        WS_SLUG,
        client=client,
        probes=(probe.ProbeSpec("otask_clients_list", "/api/v1/ws/{ws_slug}/clients"),),
    )

    item = report["probes"][0]
    assert WS_SLUG not in str(item)
    assert "[REDACTED_WORKSPACE_UUID]" in item["error_hint"]
    assert "[REDACTED_WORKSPACE_UUID]" in item["alternative_tool"]


def test_validate_probe_workspace_accepts_valid_uuid() -> None:
    assert probe.validate_probe_workspace(WS_SLUG) == WS_SLUG


def test_probe_summary_counts_mixed_outcomes() -> None:
    summary = probe._probe_summary(
        [{"error_code": None}, {"error_code": "feature_unavailable"}, {"error_code": "not_found"}],
        17,
    )
    assert summary == {
        "total_probes": 3,
        "ok": 1,
        "errors": 2,
        "feature_unavailable": 1,
        "not_found": 1,
        "probe_duration_ms": 17,
    }


def test_run_probes_requires_valid_workspace_uuid() -> None:
    with pytest.raises(ValueError, match="workspace UUID"):
        probe.validate_probe_workspace("not-a-uuid")
