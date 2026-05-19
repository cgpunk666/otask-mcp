#!/usr/bin/env python3
"""Safe local smoke check for the oTask MCP HTTP client.

This script intentionally prints only environment variable names, high-level
status, response shape, and sanitized OtaskAPIError summaries. It never prints
credential values or raw response dumps.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

# Support running from a source checkout without requiring editable install:
#   python scripts/smoke_otask.py
REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from otask_mcp.client import OtaskAPIError, OtaskClient  # noqa: E402
from otask_mcp.config import OtaskConfig  # noqa: E402


REQUIRED_ENV = ("OTASK_USER", "OTASK_PASSWORD")
OPTIONAL_ENV = (
    "OTASK_BASE_URL",
    "OTASK_DEFAULT_WS_SLUG",
    "OTASK_TIMEOUT",
    "OTASK_ENABLE_RAW_REQUEST",
)


def _present_env_names(names: tuple[str, ...]) -> list[str]:
    """Return configured environment variable names without exposing values."""

    return [name for name in names if os.getenv(name)]


def _response_summary(data: Any) -> dict[str, Any]:
    """Create a bounded shape/count summary without dumping API data."""

    if isinstance(data, list):
        return {"type": "list", "count": len(data)}
    if isinstance(data, dict):
        keys = sorted(str(key) for key in data.keys())[:20]
        summary: dict[str, Any] = {"type": "object", "keys": keys}
        for container_key in ("data", "items", "teams", "result"):
            value = data.get(container_key)
            if isinstance(value, list):
                summary[f"{container_key}_count"] = len(value)
            elif isinstance(value, dict):
                summary[f"{container_key}_keys"] = sorted(str(key) for key in value.keys())[:20]
        return summary
    return {"type": type(data).__name__}


def main() -> int:
    print("oTask smoke: checking environment variable presence by name only", flush=True)
    print(f"present required env: {_present_env_names(REQUIRED_ENV)}", flush=True)
    print(f"present optional env: {_present_env_names(OPTIONAL_ENV)}", flush=True)

    missing = [name for name in REQUIRED_ENV if not os.getenv(name)]
    if missing:
        print(
            "Missing required environment variable(s): "
            + ", ".join(missing)
            + ". Set them in your shell or secret manager; values are not printed by this script.",
            file=sys.stderr,
        )
        return 2

    try:
        config = OtaskConfig.from_env()
        print(
            "config: credentials_present=True, "
            f"base_url_configured={bool(config.base_url)}, "
            f"default_ws_slug_configured={bool(config.default_ws_slug)}, "
            f"timeout_seconds={config.timeout:g}, "
            f"raw_request_enabled={config.enable_raw_request}"
        )
        with OtaskClient(config) as client:
            data = client.request("GET", "/api/v1/teams")
    except OtaskAPIError as exc:
        print("oTask API smoke failed with sanitized error summary:", file=sys.stderr)
        print(json.dumps(exc.to_dict(), ensure_ascii=False, indent=2, sort_keys=True), file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover - defensive CLI boundary
        print(f"oTask smoke failed before response: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("oTask API smoke succeeded: GET /api/v1/teams")
    print("response summary:")
    print(json.dumps(_response_summary(data), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
