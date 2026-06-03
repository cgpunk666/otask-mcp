"""Centralized member resolution helpers for otask-mcp tools."""

from __future__ import annotations

import copy
from typing import Any

MEMBER_LIST_KEYS: tuple[str, ...] = ("list", "members", "items", "records", "data")


def _get_helpers() -> tuple[Any, Any, Any, Any, Any, Any]:
    """Lazy import of runtime helpers to avoid circular imports."""
    from ..server import _config_factory, _get_client
    from ..server_core import (
        _do_request,
        _extract_items,
        _extract_ws_slug_from_endpoint,
        _resolve_ws_slug,
    )
    return _config_factory, _do_request, _extract_items, _extract_ws_slug_from_endpoint, _get_client, _resolve_ws_slug


def _join_name_parts(first_name: Any, last_name: Any) -> str | None:
    parts = [str(part).strip() for part in (first_name, last_name) if part is not None and str(part).strip()]
    return " ".join(parts) if parts else None


def compact_member_candidate(member: dict[str, Any]) -> dict[str, Any]:
    """Extract user_id / name / email / slug from a raw member dict."""

    user = member.get("user") if isinstance(member.get("user"), dict) else None
    first_name = member.get("first_name") or (user.get("first_name") if user else None)
    last_name = member.get("last_name") or (user.get("last_name") if user else None)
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
        or _join_name_parts(first_name, last_name)
        or (user.get("name") if user else None)
        or (user.get("full_name") if user else None)
        or (user.get("full_name_short") if user else None)
        or _join_name_parts(
            user.get("first_name") if user else None,
            user.get("last_name") if user else None,
        )
    )
    email = member.get("email") or (user.get("email") if user else None)
    slug = member.get("slug") or member.get("hash") or (user.get("slug") if user else None)
    return {
        "user_id": candidate_id,
        "name": name,
        "email": email,
        "slug": slug,
    }


def extract_member_items(data: Any) -> list[dict[str, Any]]:
    """Extract member dicts from common oTask members response shapes."""

    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if not isinstance(data, dict):
        return []

    for key in MEMBER_LIST_KEYS:
        value = data.get(key)
        if isinstance(value, list):
            items = [item for item in value if isinstance(item, dict)]
            if items:
                return items
        if isinstance(value, dict):
            nested = extract_member_items(value)
            if nested:
                return nested
    return []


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


def filter_member_items(members: list[dict[str, Any]], search: str) -> list[dict[str, Any]]:
    """Client-side member filter by name/email/slug/user_id."""

    needle = str(search).strip().casefold()
    if not needle:
        return members
    ranked = [member for member in members if score_candidate(compact_member_candidate(member), needle)[0] < 3]
    ranked.sort(key=lambda member: score_candidate(compact_member_candidate(member), needle))
    return ranked


def apply_members_list_search(data: Any, search: str | None) -> tuple[Any, bool]:
    """Apply client-side search filtering to a members list API payload."""

    if search is None or not str(search).strip():
        return data, False
    if not isinstance(data, dict):
        return data, False

    members = extract_member_items(data)
    if not members:
        return data, False

    filtered = filter_member_items(members, search)
    filtered_payload = copy.deepcopy(data)
    container = filtered_payload
    if isinstance(filtered_payload.get("data"), dict):
        container = filtered_payload["data"]

    if isinstance(container.get("list"), list):
        container["list"] = filtered
    elif isinstance(container.get("members"), list):
        container["members"] = filtered
    elif isinstance(container.get("items"), list):
        container["items"] = filtered
    else:
        filtered_payload["list"] = filtered

    meta = container.get("meta") if isinstance(container.get("meta"), dict) else None
    if meta is not None:
        meta["total"] = len(filtered)
        meta["from"] = 1 if filtered else 0
        meta["to"] = len(filtered)
        meta["last_page"] = 1 if filtered else 0

    return filtered_payload, True


def split_display_name(name: str) -> tuple[str, str | None]:
    """Split a display name into first_name and optional last_name."""

    parts = name.strip().split(None, 1)
    if not parts:
        raise ValueError("name must not be empty")
    first_name = parts[0]
    last_name = parts[1].strip() if len(parts) > 1 and parts[1].strip() else None
    return first_name, last_name


def build_user_profile_update_body(
    *,
    name: str | None = None,
    email: str | None = None,
) -> dict[str, Any]:
    """Map MCP profile fields to oTask API user update keys."""

    body: dict[str, Any] = {}
    if email is not None:
        body["email"] = email
    if name is not None:
        first_name, last_name = split_display_name(name)
        body["first_name"] = first_name
        if last_name is not None:
            body["last_name"] = last_name
    return body


async def _fetch_member_candidates(
    *,
    config: Any,
    ws_slug: str,
    query: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Fetch workspace members and return compact candidates."""

    _config_factory, _do_request, _extract_items, _extract_ws_slug_from_endpoint, _get_client, _resolve_ws_slug = _get_helpers()

    endpoint = f"/api/v1/ws/{ws_slug}/members"
    client = _get_client(config)
    params = {"search": query} if query else None
    data, err = await _do_request(
        client,
        config,
        "GET",
        endpoint,
        params=params,
        ws_slug=_extract_ws_slug_from_endpoint(endpoint),
    )
    if err is not None:
        return [], err

    raw_members = extract_member_items(data)
    candidates = [compact_member_candidate(member) for member in raw_members]
    return candidates, None


async def resolve_member(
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

    _config_factory, _do_request, _extract_items, _extract_ws_slug_from_endpoint, _get_client, _resolve_ws_slug = _get_helpers()

    cfg = config or _config_factory()
    resolved_ws = _resolve_ws_slug(cfg, ws_slug)
    if not resolved_ws:
        raise ValueError("No workspace slug configured and none provided")

    candidates, err = await _fetch_member_candidates(config=cfg, ws_slug=resolved_ws, query=query)
    if err is not None:
        return {"error": err, "resolved": None, "matches": [], "ambiguous": False}

    if needle.isdigit():
        user_id = int(needle)
        exact = next((candidate for candidate in candidates if candidate.get("user_id") == user_id), None)
        if exact is None:
            exact = next(
                (candidate for candidate in candidates if str(candidate.get("user_id")) == needle),
                None,
            )
        return {
            "resolved": {
                "user_id": user_id,
                "name": exact.get("name") if exact else None,
                "email": exact.get("email") if exact else None,
            },
            "matches": [exact] if exact else [],
            "ambiguous": False,
        }

    ranked = [candidate for candidate in candidates if score_candidate(candidate, needle)[0] < 3]
    ranked.sort(key=lambda candidate: score_candidate(candidate, needle))

    resolved: dict[str, Any] | None = None
    ambiguous = False

    if ranked:
        best_rank = score_candidate(ranked[0], needle)[0]
        top_matches = [candidate for candidate in ranked if score_candidate(candidate, needle)[0] == best_rank]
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
