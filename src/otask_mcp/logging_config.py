"""Structured JSON logging for oTask MCP server.

Controlled by ``OTASK_LOG_FORMAT`` env var:

- ``json`` — structured JSON output (one log entry per line)
- ``text`` (default) — standard human-readable log format (backward-compatible)

Usage::

    from otask_mcp.logging_config import setup_logging
    setup_logging()  # call once at server startup
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import UTC, datetime
from typing import Any


class JsonFormatter(logging.Formatter):
    """Format log records as newline-delimited JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "module": record.name,
            "message": record.getMessage(),
        }

        # Optional extra fields from LogRecord.__dict__
        for extra_key in ("duration_ms", "status_code", "tool"):
            val = getattr(record, extra_key, None)
            if val is not None:
                payload[extra_key] = val

        # Include exception info when present
        if record.exc_info and record.exc_info[1]:
            payload["exception"] = {
                "type": type(record.exc_info[1]).__name__,
                "message": str(record.exc_info[1]),
            }

        return json.dumps(payload, default=str, ensure_ascii=False)


def setup_logging() -> None:
    """Configure Python logging for the oTask MCP server.

    Reads ``OTASK_LOG_FORMAT`` (default ``text``) to choose formatter.
    Log level is controlled by ``LOG_LEVEL`` (default ``INFO``).

    Safe to call multiple times — only configures the root logger once.
    """
    log_format = os.getenv("OTASK_LOG_FORMAT", "text").strip().lower()
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    root = logging.getLogger()

    # Avoid duplicate handlers on repeated calls
    if root.handlers:
        return

    root.setLevel(getattr(logging, log_level, logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(logging.DEBUG)

    if log_format == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )

    root.addHandler(handler)
