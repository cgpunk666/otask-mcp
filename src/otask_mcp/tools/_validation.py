"""Shared input validation helpers for oTask MCP tools.

Provides reusable validators that return a human-readable error message
(or None on success) so callers can short-circuit with a clear local
error instead of forwarding a confusing 422 from the oTask API.
"""

from __future__ import annotations

import re
from typing import Any

# ── email ──────────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{1,}$")


def validate_email(email: str) -> str | None:
    """Return an error string if *email* is not a plausible email, else None."""
    if not isinstance(email, str) or not email.strip():
        return "Email must be a non-empty string"
    if not _EMAIL_RE.match(email.strip()):
        return f"Invalid email format: '{email}'"
    return None


# ── ISO dates ──────────────────────────────────────────────────────────

# Accept both YYYY-MM-DD and full ISO 8601 variants.
_ISO_DATE_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}"
    r"(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?"
    r"(Z|[+-]\d{2}:\d{2})?)?$"
)


def validate_iso_date(date_str: str | None) -> str | None:
    """Return an error string if *date_str* is not ISO-8601-ish, else None.

    Accepts ``None`` (passes), ``"2024-01-15"``, and full ISO forms.
    """
    if date_str is None:
        return None
    if not isinstance(date_str, str) or not date_str.strip():
        return "Date must be a non-empty string or None"
    if not _ISO_DATE_RE.match(date_str.strip()):
        return f"Invalid date format: '{date_str}' — expected ISO format (e.g. '2024-01-15' or '2024-01-15T12:00:00Z')"
    return None


# ── numeric amounts ────────────────────────────────────────────────────


def validate_amount(value: Any, name: str = "amount") -> str | None:
    """Return an error string if *value* is not a valid numeric amount.

    Accepts ``int``, ``float``, or a string that can be parsed as a number.
    ``None`` passes (optional field).
    """
    if value is None:
        return None
    try:
        float(value)
    except (TypeError, ValueError):
        return f"'{name}' must be a numeric value, got '{value}'"
    return None


# ── positive integers (page, per_page) ────────────────────────────────


def validate_positive_int(
    value: Any,
    name: str = "value",
    *,
    min_value: int = 1,
    max_value: int | None = None,
) -> str | None:
    """Return an error string if *value* is not a positive int in range.

    ``None`` passes (optional field).
    """
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        return f"'{name}' must be an integer, got '{value}'"
    if value < min_value:
        return f"'{name}' must be >= {min_value}, got {value}"
    if max_value is not None and value > max_value:
        return f"'{name}' must be <= {max_value}, got {value}"
    return None


# ── non-empty / non-whitespace ───────────────────────────────────────


def validate_non_empty(value: Any, name: str = "value") -> str | None:
    """Return an error string if *value* is a non-None empty or whitespace-only string.

    ``None`` passes (unset optional field). Numeric and other non-string
    types also pass — only string values are checked for emptiness.
    """
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return f"'{name}' must not be empty or whitespace-only"
    return None
