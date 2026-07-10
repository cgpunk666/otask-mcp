#!/usr/bin/env python3
"""Run a bounded, GET-only capability probe against an oTask workspace.

This is an opt-in operational probe, never a CI test. It records route-level
outcomes and response *shape* only: no response values, request credentials,
workspace UUID, or error body are written to the report.

Usage:
    OTASK_API_TOKEN=... python scripts/probe_live_capabilities.py \
        --ws-slug <workspace-uuid> --output artifacts/capabilities.json

The probe deliberately treats 403/404/500 responses as observations. A
non-zero exit indicates only missing credentials, invalid input, or an
unexpected local failure; a plan-gated route is not a failed probe run.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
# Safe during import/linting: this only enables running the standalone script
# from a source checkout; no I/O or network action happens at module import.
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from otask_mcp.client import OtaskAPIError, OtaskClient
from otask_mcp.config import OtaskConfig
from otask_mcp.server_core import _normalize_error

REPORT_VERSION = 1
_WORKSPACE_UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE
)


class ReadClient(Protocol):
    """The minimal async client surface needed by this probe."""

    async def request(self, method: str, path: str, *, auth: bool = True) -> Any: ...

    async def aclose(self) -> None: ...


@dataclass(frozen=True, slots=True)
class ProbeSpec:
    """One explicitly approved read-only route.

    ``endpoint_template`` may contain only ``{ws_slug}``; entity placeholders
    are forbidden so the probe can never need to discover or create records.
    """

    tool_name: str
    endpoint_template: str
    requires_auth: bool = True
    method: str = "GET"


SAFE_PROBES: tuple[ProbeSpec, ...] = (
    # The route is intentionally included because live preflight has observed
    # its current 404 HTML response, exposing a stale route-map entry.
    ProbeSpec("otask_health", "/api/v1/health", requires_auth=False),
    ProbeSpec("otask_teams_list", "/api/v1/teams"),
    ProbeSpec("otask_account_get", "/api/v1/account"),
    ProbeSpec("otask_members_list", "/api/v1/ws/{ws_slug}/members"),
    ProbeSpec("otask_projects_list", "/api/v1/ws/{ws_slug}/panel/projects"),
    ProbeSpec("otask_workspace_statistics", "/api/v1/ws/{ws_slug}/statistics"),
    ProbeSpec("otask_workspace_settings", "/api/v1/ws/{ws_slug}/settings"),
    ProbeSpec("otask_payment_categories_list", "/api/v1/ws/{ws_slug}/payments/categories"),
    ProbeSpec("otask_articles_list", "/api/v1/ws/{ws_slug}/articles"),
    ProbeSpec("otask_payments_envelopes_list", "/api/v1/ws/{ws_slug}/payments-envelopes"),
    ProbeSpec("otask_clients_list", "/api/v1/ws/{ws_slug}/clients"),
    ProbeSpec("otask_kanban_tags_list", "/api/v1/ws/{ws_slug}/kanbans/tags"),
    ProbeSpec("otask_crm_funnels_list", "/api/v1/ws/{ws_slug}/crm/funnels"),
)


def validate_probe_workspace(ws_slug: str) -> str:
    """Validate and normalize a workspace UUID without contacting oTask."""

    text = ws_slug.strip()
    try:
        uuid.UUID(text)
    except ValueError as exc:
        raise ValueError("--ws-slug must be a workspace UUID") from exc
    return text


def _result_shape(data: Any) -> tuple[str, list[str]]:
    """Return safe response metadata without retaining data values."""

    if isinstance(data, dict):
        return "object", sorted(str(key) for key in data)[:20]
    if isinstance(data, list):
        return "array", []
    if data is None:
        return "null", []
    return type(data).__name__, []


def _auth_method(config: OtaskConfig) -> str:
    if config.uses_api_token:
        return "api_token"
    if config.user and config.password:
        return "login"
    return "none"


def _sanitize_guidance(value: Any) -> str | None:
    """Keep middleware guidance useful while removing any workspace UUID."""

    if not isinstance(value, str):
        return None
    return _WORKSPACE_UUID_RE.sub("[REDACTED_WORKSPACE_UUID]", value)


def _probe_summary(probes: Sequence[dict[str, Any]], duration_ms: int) -> dict[str, int]:
    """Count observed outcomes without interpreting workspace-specific policy."""

    summary: dict[str, int] = {"total_probes": len(probes), "ok": 0, "errors": 0}
    for item in probes:
        error_code = item.get("error_code")
        if error_code is None:
            summary["ok"] += 1
            continue
        summary["errors"] += 1
        code = str(error_code)
        summary[code] = summary.get(code, 0) + 1
    summary["probe_duration_ms"] = duration_ms
    return summary


async def run_probes(
    config: OtaskConfig,
    ws_slug: str,
    *,
    client: ReadClient | None = None,
    probes: Sequence[ProbeSpec] = SAFE_PROBES,
) -> dict[str, Any]:
    """Execute approved GET-only probes and return a sanitized report."""

    workspace = validate_probe_workspace(ws_slug)
    if any(spec.method != "GET" for spec in probes):
        raise ValueError("capability probe accepts GET-only ProbeSpec entries")

    owns_client = client is None
    active_client: ReadClient = client or OtaskClient(config)
    started = time.perf_counter()
    collected: list[dict[str, Any]] = []

    try:
        for spec in probes:
            path = spec.endpoint_template.format(ws_slug=workspace)
            probe_started = time.perf_counter()
            try:
                data = await active_client.request(spec.method, path, auth=spec.requires_auth)
                result_shape, preview_keys = _result_shape(data)
                collected.append(
                    {
                        "tool_name": spec.tool_name,
                        "method": spec.method,
                        "endpoint": spec.endpoint_template,
                        "requires_auth": spec.requires_auth,
                        "status_code": 200,
                        "error_code": None,
                        "error_hint": None,
                        "alternative_tool": None,
                        "duration_ms": round((time.perf_counter() - probe_started) * 1000),
                        "result_shape": result_shape,
                        "result_preview_keys": preview_keys,
                    }
                )
            except OtaskAPIError as exc:
                normalized = _normalize_error(exc, method=spec.method, endpoint=path)
                collected.append(
                    {
                        "tool_name": spec.tool_name,
                        "method": spec.method,
                        "endpoint": spec.endpoint_template,
                        "requires_auth": spec.requires_auth,
                        "status_code": exc.status_code,
                        "error_code": normalized["error_code"],
                        "error_hint": _sanitize_guidance(normalized.get("hint")),
                        "alternative_tool": _sanitize_guidance(normalized.get("alternative_tool")),
                        "duration_ms": round((time.perf_counter() - probe_started) * 1000),
                        "result_shape": None,
                        "result_preview_keys": [],
                    }
                )
    finally:
        if owns_client:
            await active_client.aclose()

    duration_ms = round((time.perf_counter() - started) * 1000)
    return {
        "meta": {
            "version": REPORT_VERSION,
            "probe_timestamp": datetime.now(UTC).isoformat(),
            "target_url": config.base_url,
            "scan_count": len(collected),
            "read_only": True,
        },
        "workspace_identity": {
            "ws_slug_provided": True,
            "ws_resolution_ok": True,
            "auth_method": _auth_method(config),
        },
        "probes": collected,
        "summary": _probe_summary(collected, duration_ms),
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ws-slug", help="Workspace UUID; defaults to OTASK_DEFAULT_WS_SLUG")
    parser.add_argument("--output", type=Path, help="Optional JSON report path; stdout is always emitted")
    return parser.parse_args()


async def _main_async(args: argparse.Namespace) -> int:
    config = OtaskConfig.from_env()
    if not config.has_credentials:
        print("Credentials required: set OTASK_API_TOKEN or OTASK_USER and OTASK_PASSWORD.", file=sys.stderr)
        return 2

    ws_slug = args.ws_slug or config.default_ws_slug
    if not ws_slug:
        print("Workspace UUID required: pass --ws-slug or set OTASK_DEFAULT_WS_SLUG.", file=sys.stderr)
        return 2

    try:
        report = await run_probes(config, ws_slug)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Probe failed unexpectedly ({type(exc).__name__}).", file=sys.stderr)
        return 1

    rendered = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0


def main() -> int:
    """CLI entry point for manual, credentialed capability observations."""

    return asyncio.run(_main_async(_parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
