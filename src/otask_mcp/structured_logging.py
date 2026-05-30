"""Structured JSON logging helpers for oTask MCP request execution."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

_SENSITIVE_TEXT_MARKERS = (
    "authorization",
    "bearer ",
    "password",
    "token",
    "refresh_token",
    "access_token",
)

_CORRELATION_KEYS = (
    "correlation_id",
    "x_correlation_id",
    "x-correlation-id",
    "request_id",
)


logger = logging.getLogger("otask_mcp")


def extract_correlation_id(*sources: Any) -> str | None:
    """Return a caller-provided correlation ID if one is present in known containers."""

    for source in sources:
        if isinstance(source, str) and source.strip():
            return source.strip()
        if isinstance(source, dict):
            for key in _CORRELATION_KEYS:
                value = source.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return None


def ensure_correlation_id(*sources: Any) -> str:
    """Return a correlation ID, generating one when missing."""

    return extract_correlation_id(*sources) or str(uuid.uuid4())


def mask_ws_slug(ws_slug: str | None) -> str | None:
    """Return a redacted workspace slug safe for logs."""

    if not ws_slug:
        return None
    if len(ws_slug) <= 4:
        return "*" * len(ws_slug)
    return f"{ws_slug[:2]}***{ws_slug[-2:]}"


def log_tool_event(
    *,
    level: str,
    event: str,
    tool_name: str | None,
    path: str | None,
    ws_slug: str | None,
    correlation_id: str,
    duration_ms: int | None,
    status: str,
    error_code: str | None,
) -> None:
    """Emit one JSON-structured log line for tool/API execution."""

    payload: dict[str, Any] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": level.upper(),
        "event": event,
        "tool_name": tool_name,
        "path": path,
        "ws_slug": mask_ws_slug(ws_slug),
        "correlation_id": correlation_id,
        "duration_ms": duration_ms,
        "status": status,
        "error_code": error_code,
    }
    log_line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    lowered = log_line.casefold()
    if any(marker in lowered for marker in _SENSITIVE_TEXT_MARKERS):
        # Defense in depth: never emit a line that might leak credentials.
        logger.error(
            json.dumps(
                {
                    "timestamp": datetime.now(UTC).isoformat(),
                    "level": "ERROR",
                    "event": "otask.logging.redaction_blocked",
                    "tool_name": tool_name,
                    "path": path,
                    "correlation_id": correlation_id,
                    "status": "error",
                    "error_code": "redaction_blocked",
                },
                separators=(",", ":"),
            )
        )
        return
    getattr(logger, level.lower(), logger.info)(log_line)
