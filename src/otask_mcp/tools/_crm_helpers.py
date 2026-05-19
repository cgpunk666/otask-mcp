"""Shared CRM field mapping and compact projection helpers."""

from __future__ import annotations

from typing import Any, Callable


def build_crm_company_api_body(
    *,
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    website: str | None = None,
    address: str | None = None,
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
    if description is not None:
        body["description"] = description
    return body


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
        body["company"] = company_id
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
