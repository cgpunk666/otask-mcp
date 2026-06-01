"""Shared CRM field mapping and compact projection helpers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def build_crm_company_api_body(
    *,
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    website: str | None = None,
    address: str | None = None,
    inn: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Map MCP company fields to oTask API request body keys."""

    body: dict[str, Any] = {}
    if name is not None:
        body["name"] = name
    if email is not None:
        body["email"] = email
    if phone is not None:
        body["phone"] = phone
    if website is not None:
        # Upstream CRM companies persist the site in ``url`` (compact list exposes it as ``url``).
        body["url"] = website
    if address is not None:
        body["address"] = address
    if inn is not None:
        body["inn"] = inn
    if description is not None:
        body["description"] = description
    return body


def extract_first_entity_id(
    payload: Any,
    *,
    list_keys: tuple[str, ...] = ("data", "items", "records", "funnels", "statuses", "status"),
) -> int | str | None:
    """Return the ``id`` of the first dict in a list-shaped API payload."""

    from otask_mcp.tools._envelopes import unwrap_list

    for item in unwrap_list(payload, keys=list_keys):
        if isinstance(item, dict) and item.get("id") is not None:
            return item["id"]
    return None


def resolve_deal_funnel_and_status(
    client: Any,
    ws_slug: str,
    funnel_id: int | str | None,
    status_id: int | str | None,
    *,
    is_missing: Callable[[Any], bool],
) -> tuple[int | str | None, int | str | None, str | None]:
    """Auto-resolve ``funnel_id`` / ``status_id`` when one or both are omitted."""

    has_funnel = funnel_id is not None and not is_missing(funnel_id)
    has_status = status_id is not None and not is_missing(status_id)
    if has_funnel and has_status:
        return funnel_id, status_id, None

    resolved_funnel = funnel_id if has_funnel else None
    if resolved_funnel is None:
        funnels_data = client.request("GET", f"/api/v1/ws/{ws_slug}/crm/funnels")
        resolved_funnel = extract_first_entity_id(
            funnels_data,
            list_keys=("funnels", "data", "items", "records"),
        )
        if resolved_funnel is None:
            return None, None, "No CRM funnels found; provide funnel_id and status_id explicitly"

    resolved_status = status_id if has_status else None
    if resolved_status is None:
        statuses_data = client.request(
            "POST",
            f"/api/v1/ws/{ws_slug}/crm/funnels/statuses",
            json={"funnel_id": resolved_funnel},
        )
        resolved_status = extract_first_entity_id(
            statuses_data,
            list_keys=("statuses", "status", "data", "items", "records"),
        )
        if resolved_status is None:
            return (
                resolved_funnel,
                None,
                f"No statuses found for funnel_id={resolved_funnel}; provide status_id explicitly",
            )

    return resolved_funnel, resolved_status, None


def build_crm_contact_api_body(
    *,
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    company_id: int | str | None = None,
    position: str | None = None,
) -> dict[str, Any]:
    """Map MCP contact fields to oTask API request body keys."""

    body: dict[str, Any] = {}
    if name is not None:
        body["name"] = name
    if email is not None:
        body["email"] = email
    if phone is not None:
        body["phone"] = phone
    if company_id is not None:
        # Upstream CRM contacts persist company links via ``companies`` (array of ids).
        body["companies"] = [company_id]
    if position is not None:
        body["post"] = position
    return body


def build_crm_deal_api_body(
    *,
    name: str | None = None,
    funnel_id: int | str | None = None,
    status_id: int | str | None = None,
    budget: float | int | str | None = None,
    contact_id: int | str | None = None,
    company_id: int | str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Map MCP deal fields to oTask API request body keys."""

    body: dict[str, Any] = {}
    if name is not None:
        body["name"] = name
    if funnel_id is not None:
        body["funnel_id"] = funnel_id
    if status_id is not None:
        body["status_id"] = status_id
    if budget is not None:
        body["amount"] = budget
    if description is not None:
        body["description"] = description
    if company_id is not None:
        body["companies"] = [company_id]
    if contact_id is not None:
        body["contacts"] = [contact_id]
    return body


def build_deal_list_lookups(data: Any) -> dict[str, dict[Any, dict[str, Any]]]:
    """Extract company/contact lookup maps from deals list response filters."""

    lookups: dict[str, dict[Any, dict[str, Any]]] = {
        "companies": {},
        "contacts": {},
    }
    if not isinstance(data, dict):
        return lookups

    payload = data.get("data", data)
    if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
        payload = payload["data"]

    filters = payload.get("filters") if isinstance(payload, dict) else None
    if not isinstance(filters, dict):
        return lookups

    for key in ("companies", "contacts"):
        items = filters.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("id") is not None:
                lookups[key][item["id"]] = item
    return lookups


def _relation_display(
    deal: dict[str, Any],
    *,
    object_key: str,
    id_key: str,
    pick_name: Callable[[Any], Any],
    lookup: dict[Any, dict[str, Any]] | None = None,
) -> Any:
    """Resolve a relation field from nested object, array, flat id, or lookup."""

    value = deal.get(object_key)
    if isinstance(value, list) and value:
        first = value[0]
        if isinstance(first, dict):
            return pick_name(first)
    elif isinstance(value, dict):
        return pick_name(value)

    rel_id = deal.get(id_key)
    if rel_id is None:
        return None

    if lookup and rel_id in lookup:
        return pick_name(lookup[rel_id])
    return {"id": rel_id, "name": None}


def compact_crm_deal(
    deal: dict[str, Any],
    *,
    pick_name: Callable[[Any], Any],
    first_present: Callable[[dict[str, Any], tuple[str, ...]], Any],
    compact_people: Callable[[Any], list[Any]],
    funnel_name: str | None = None,
    lookups: dict[str, dict[Any, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Project a raw CRM deal into fields agents usually need."""

    lookups = lookups or {}
    company_lookup = lookups.get("companies", {})
    contact_lookup = lookups.get("contacts", {})

    status = pick_name(deal.get("status") or deal.get("funnel_status"))
    if status is None and deal.get("status_id") is not None:
        status = {"id": deal["status_id"], "name": None}

    funnel = pick_name(deal.get("funnel"))
    if funnel is None and deal.get("funnel_id") is not None:
        funnel = {"id": deal["funnel_id"], "name": funnel_name}

    contact = _relation_display(
        deal,
        object_key="contact",
        id_key="contact_id",
        pick_name=pick_name,
        lookup=contact_lookup,
    )
    if contact is None:
        contact = _relation_display(
            deal,
            object_key="contacts",
            id_key="contact_id",
            pick_name=pick_name,
            lookup=contact_lookup,
        )

    company = _relation_display(
        deal,
        object_key="company",
        id_key="company_id",
        pick_name=pick_name,
        lookup=company_lookup,
    )
    if company is None:
        company = _relation_display(
            deal,
            object_key="companies",
            id_key="company_id",
            pick_name=pick_name,
            lookup=company_lookup,
        )

    responsibles = deal.get("responsible") or deal.get("manager")
    if responsibles is None:
        responsibles = deal.get("responsibles")

    return {
        "id": deal.get("id"),
        "slug": deal.get("slug"),
        "title": deal.get("title") or deal.get("name"),
        "amount": first_present(deal, ("amount", "budget", "price", "value")),
        "status": status,
        "funnel": funnel,
        "contact": contact,
        "company": company,
        "responsible": pick_name(responsibles),
        "performers": compact_people(deal.get("performers") or deal.get("members") or deal.get("users")),
        "created_at": deal.get("created_at"),
        "updated_at": deal.get("updated_at"),
        "closed_at": deal.get("closed_at"),
        "end_at": deal.get("end_at"),
        "url": deal.get("url") or deal.get("link"),
    }


def extract_crm_deal_identity(payload: Any) -> dict[str, Any]:
    """Extract ``deal_id`` / ``deal_slug`` from CRM deal API envelopes.

    When upstream returns ``slug: null``, ``deal_slug`` falls back to ``str(deal_id)``
    so agents can call ``otask_crm_deal_delete(deal_id=…)`` immediately after create.
    """

    if not isinstance(payload, dict):
        return {}

    candidates: list[dict[str, Any]] = []
    stack: list[Any] = [payload]
    while stack:
        current = stack.pop()
        if not isinstance(current, dict):
            continue
        if current.get("id") is not None and any(
            key in current for key in ("name", "title", "funnel_id", "status_id", "amount", "budget")
        ):
            candidates.append(current)
        for key in ("data", "deal", "item"):
            nested = current.get(key)
            if isinstance(nested, dict):
                stack.append(nested)

    deal = candidates[0] if candidates else None
    if not isinstance(deal, dict):
        return {}

    deal_id = deal.get("id")
    slug = deal.get("slug")
    identity: dict[str, Any] = {"deal_id": deal_id, "slug": slug}
    if deal_id is not None:
        identity["deal_slug"] = slug if slug not in (None, "") else str(deal_id)
    return identity
