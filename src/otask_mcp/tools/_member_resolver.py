"""Centralized member resolution helpers for otask-mcp tools."""

from __future__ import annotations

from typing import Any


def _get_helpers() -> tuple[Any, Any, Any, Any, Any, Any]:
    """Lazy import of server helpers to avoid circular imports."""
    from ..server import (
        _config_factory,
        _do_request,
        _extract_items,
        _extract_ws_slug_from_endpoint,
        _get_client,
        _resolve_ws_slug,
    )
    return _config_factory, _do_request, _extract_items, _extract_ws_slug_from_endpoint, _get_client, _resolve_ws_slug


def compact_member_candidate(member: dict[str, Any]) -> dict[str, Any]:
    """Extract user_id / name / email / slug from a raw member dict."""

    user = member.get("user") if isinstance(member.get("user"), dict) else None
    candidate_id = (
        member.get("user_id")
        or member.get("member_id")
        or member.get("id")
        or (user.get("id") if user else None)
    )
    name = (
        member.get("name")
        or member.get("full_name")
        or member.get("full_name_short")
        or (user.get("name") if user else None)
        or (user.get("full_name") if user else None)
        or (user.get("full_name_short") if user else None)
    )
    email = member.get("email") or (user.get("email") if user else None)
    slug = member.get("slug") or (user.get("slug") if user else None)
    return {
        "user_id": candidate_id,
        "name": name,
        "email": email,
        "slug": slug,
    }


def candidate_match_value(candidate: dict[str, Any]) -> str:
    """Join name/email/slug into a single casefolded string for fuzzy matching."""

    parts = [candidate.get("name"), candidate.get("email"), candidate.get("slug")]
    normalized = [str(part).strip().casefold() for part in parts if part is not None and str(part).strip()]
    return " ".join(normalized)


def candidate_exact_values(candidate: dict[str, Any]) -> set[str]:
    """Return a set of normalised exact-matchable values for a candidate."""

    values = {
        str(candidate.get("user_id")).strip().casefold() if candidate.get("user_id") is not None else "",
        str(candidate.get("name")).strip().casefold() if candidate.get("name") else "",
        str(candidate.get("email")).strip().casefold() if candidate.get("email") else "",
        str(candidate.get("slug")).strip().casefold() if candidate.get("slug") else "",
    }
    return {value for value in values if value}


def score_candidate(candidate: dict[str, Any], needle: str) -> tuple[int, str, str]:
    """Score a candidate against *needle*.

    Returns ``(rank, name_lower, email_lower)`` where rank is:
    0 = exact, 1 = prefix, 2 = contains, 3 = miss.
    """

    exact_values = candidate_exact_values(candidate)
    if needle in exact_values:
        rank = 0
    else:
        text = candidate_match_value(candidate)
        if text.startswith(needle):
            rank = 1
        elif needle in text:
            rank = 2
        else:
            rank = 3
    return (
        rank,
        str(candidate.get("name") or "").casefold(),
        str(candidate.get("email") or "").casefold(),
    )


def resolve_member(
    query: str,
    ws_slug: str | None = None,
    *,
    config: Any = None,
) -> dict[str, Any]:
    """Resolve a workspace member by id/name/email/slug.

    Returns::

        {
            "resolved": {"user_id", "name", "email"} | None,
            "matches": [...],  # ranked list of compact candidates
            "ambiguous": bool,
        }

    Raises :class:`ValueError` on missing workspace or empty query.
    Returns a dict with an ``"error"`` key on API errors.
    """

    if not query or not str(query).strip():
        raise ValueError("query must not be empty")

    needle = str(query).strip().casefold()

    # Pure numeric — skip search, return direct passthrough
    if needle.isdigit():
        return {
            "resolved": {"user_id": int(needle), "name": None, "email": None},
            "matches": [],
            "ambiguous": False,
        }

    _config_factory, _do_request, _extract_items, _extract_ws_slug_from_endpoint, _get_client, _resolve_ws_slug = _get_helpers()

    cfg = config or _config_factory()
    resolved_ws = _resolve_ws_slug(cfg, ws_slug)
    if not resolved_ws:
        raise ValueError("No workspace slug configured and none provided")

    endpoint = f"/api/v1/ws/{resolved_ws}/members"
    client = _get_client(cfg)
    data, err = _do_request(
        client,
        cfg,
        "GET",
        endpoint,
        params={"search": query},
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return {"error": err, "resolved": None, "matches": [], "ambiguous": False}

    raw_members = _extract_items(data, candidate_keys=("members", "items", "records", "data"))
    candidates = [compact_member_candidate(m) for m in raw_members]
    ranked = [c for c in candidates if score_candidate(c, needle)[0] < 3]
    ranked.sort(key=lambda c: score_candidate(c, needle))

    resolved: dict[str, Any] | None = None
    ambiguous = False

    if ranked:
        best_rank = score_candidate(ranked[0], needle)[0]
        top_matches = [c for c in ranked if score_candidate(c, needle)[0] == best_rank]
        ambiguous = len(top_matches) > 1
        if not ambiguous:
            winner = top_matches[0]
            resolved = {
                "user_id": winner.get("user_id"),
                "name": winner.get("name"),
                "email": winner.get("email"),
            }

    return {
        "resolved": resolved,
        "matches": ranked,
        "ambiguous": ambiguous,
    }
