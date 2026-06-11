"""Shared CRM field mapping and compact projection helpers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..server_core import _compact_people, _first_present, _pick_name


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
        # Upstream CRM companies persist the site under ``url`` / ``website``.
        # The POST (create) endpoint accepts ``url``; the PATCH (update) endpoint
        # requires ``website``.  Send both so either works.
        body["url"] = website
        body["website"] = website
    if address is not None:
        body["address"] = address
    # ``inn`` is routed via CRM custom fields in ``prepare_crm_company_write_body`` (API rejects native ``inn``).
    if description is not None:
        body["description"] = description
    return body


_INN_FIELD_ALIASES = frozenset({"inn", "инн"})


def extract_crm_custom_field_items(payload: Any) -> list[dict[str, Any]]:
    """Extract custom-field definition rows from list API envelopes."""

    from otask_mcp.tools._envelopes import unwrap_list

    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]

    if not isinstance(payload, dict):
        return []

    for key in ("custom_fields", "fields", "data", "items", "records"):
        items = unwrap_list(payload, keys=(key,))
        if items:
            return [item for item in items if isinstance(item, dict)]
    return []


def build_crm_custom_field_maps(
    fields: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[Any, str]]:
    """Build ``name_lower -> id`` and ``id -> display name`` maps."""

    name_to_id: dict[str, Any] = {}
    id_to_name: dict[Any, str] = {}
    for field in fields:
        field_id = field.get("id")
        name = field.get("name") or field.get("title") or field.get("label")
        if field_id is None or not name:
            continue
        normalized = str(name).strip().lower()
        name_to_id[normalized] = field_id
        id_to_name[field_id] = str(name)
        id_to_name[str(field_id)] = str(name)
    return name_to_id, id_to_name


def encode_named_custom_fields(
    custom_fields: dict[str, Any] | None,
    *,
    name_to_id: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Map ``{"Tier": "A"}`` → ``{"_42": "A"}`` for the CRM companies API."""

    if not custom_fields:
        return {}, []

    encoded: dict[str, Any] = {}
    unknown: list[str] = []
    for key, value in custom_fields.items():
        if isinstance(key, str) and key.startswith("_"):
            encoded[key] = value
            continue
        lookup = str(key).strip().lower()
        field_id = name_to_id.get(lookup)
        if field_id is None:
            unknown.append(str(key))
            continue
        encoded[f"_{field_id}"] = value
    return encoded, unknown


def extract_crm_company_identity(payload: Any) -> dict[str, Any]:
    """Extract ``company_slug`` / ``company_id`` from CRM company API create responses.

    When upstream returns ``slug: null``, ``company_slug`` falls back to
    ``str(company_id)`` so agents can PATCH immediately after create.
    """
    if not isinstance(payload, dict):
        return {}

    candidates: list[dict[str, Any]] = []
    stack: list[Any] = [payload]
    while stack:
        current = stack.pop()
        if not isinstance(current, dict):
            continue
        if current.get("id") is not None:
            candidates.append(current)
        for key in ("data", "company", "item"):
            nested = current.get(key)
            if isinstance(nested, dict):
                stack.append(nested)

    company = candidates[0] if candidates else None
    if not isinstance(company, dict):
        return {}

    company_id = company.get("id")
    slug = company.get("slug")
    identity: dict[str, Any] = {"company_id": company_id, "slug": slug}
    if company_id is not None:
        identity["company_slug"] = slug if slug not in (None, "") else str(company_id)
    return identity


def find_inn_custom_field_id(name_to_id: dict[str, Any]) -> Any | None:
    for alias in _INN_FIELD_ALIASES:
        if alias in name_to_id:
            return name_to_id[alias]
    return None


def decode_company_custom_fields(
    company: dict[str, Any],
    *,
    id_to_name: dict[Any, str],
) -> dict[str, Any]:
    """Decode ``_{field_id}`` keys on a company record into a friendly ``custom_fields`` dict."""

    decoded: dict[str, Any] = {}
    for key, value in company.items():
        if not isinstance(key, str) or not key.startswith("_"):
            continue
        raw_id = key[1:]
        field_id: Any = int(raw_id) if raw_id.isdigit() else raw_id
        name = id_to_name.get(field_id) or id_to_name.get(raw_id)
        if name:
            decoded[name] = value
    return decoded


def enrich_crm_company_record(
    company: dict[str, Any],
    *,
    id_to_name: dict[Any, str] | None = None,
) -> dict[str, Any]:
    """Add ``website`` alias and decoded ``custom_fields`` to a company payload."""

    enriched = dict(company)
    url_value = enriched.get("url") or enriched.get("website") or enriched.get("link")
    if url_value is not None:
        enriched["url"] = url_value
        enriched["website"] = url_value
    if id_to_name:
        custom_fields = decode_company_custom_fields(enriched, id_to_name=id_to_name)
        if custom_fields:
            enriched["custom_fields"] = custom_fields
    return enriched


async def fetch_crm_company_custom_field_definitions(
    client: Any,
    ws_slug: str,
) -> list[dict[str, Any]]:
    data = await client.request("GET", f"/api/v1/ws/{ws_slug}/crm/companies/custom-fields")
    return extract_crm_custom_field_items(data)


async def prepare_crm_company_write_body(
    client: Any,
    ws_slug: str,
    base_body: dict[str, Any],
    *,
    custom_fields: dict[str, Any] | None = None,
    inn: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Encode friendly custom fields / INN into API ``_{id}`` keys; never send native ``inn``."""

    meta: dict[str, Any] = {}
    body = dict(base_body)
    body.pop("inn", None)

    definitions: list[dict[str, Any]] = []
    try:
        definitions = await fetch_crm_company_custom_field_definitions(client, ws_slug)
    except Exception:
        meta["custom_fields_warning"] = (
            "Could not load CRM company custom field definitions; "
            "custom_fields and inn were not encoded"
        )
        return body, meta

    name_to_id, id_to_name = build_crm_custom_field_maps(definitions)
    merged_custom_fields = dict(custom_fields) if custom_fields else {}

    if inn is not None and str(inn).strip():
        inn_field_id = find_inn_custom_field_id(name_to_id)
        if inn_field_id is not None:
            inn_name = id_to_name.get(inn_field_id) or "INN"
            merged_custom_fields.setdefault(inn_name, inn)
        else:
            meta["inn_warning"] = (
                "inn was omitted from the native API body (upstream rejects it); "
                "create an INN/ИНН custom field or pass inn inside custom_fields"
            )

    encoded, unknown = encode_named_custom_fields(merged_custom_fields, name_to_id=name_to_id)
    body.update(encoded)
    if unknown:
        meta["unknown_custom_fields"] = unknown
    return body, meta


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


async def resolve_deal_funnel_and_status(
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
        funnels_data = await client.request("GET", f"/api/v1/ws/{ws_slug}/crm/funnels")
        resolved_funnel = extract_first_entity_id(
            funnels_data,
            list_keys=("funnels", "data", "items", "records"),
        )
        if resolved_funnel is None:
            return None, None, "No CRM funnels found; provide funnel_id and status_id explicitly"

    resolved_status = status_id if has_status else None
    if resolved_status is None:
        statuses_data = await client.request(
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
    custom_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Map MCP deal fields to oTask API request body keys.

    ``custom_fields``: dict of raw API key-value pairs (e.g. ``{"_42": "value"}``).
    Pass display-name-keyed fields (``{"Tier": "A"}``) via the tool-level
    ``custom_fields`` parameter on deal_create/update, which resolves names to
    ``_{id}`` keys when definitions are available.
    """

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
    if custom_fields:
        body.update(custom_fields)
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


def _compact_crm_contact(contact: dict[str, Any]) -> dict[str, Any]:
    """Project a raw CRM contact into fields agents usually need."""

    return {
        "id": contact.get("id"),
        "slug": contact.get("slug"),
        "name": contact.get("name") or contact.get("title") or contact.get("full_name") or contact.get("full_name_short"),
        "email": contact.get("email"),
        "phone": contact.get("phone") or contact.get("phone_number"),
        "company": _pick_name(contact.get("company")),
        "responsible": _pick_name(contact.get("responsible") or contact.get("manager")),
        "created_at": contact.get("created_at"),
        "updated_at": contact.get("updated_at"),
        "url": contact.get("url") or contact.get("link"),
    }


def _compact_crm_company(company: dict[str, Any]) -> dict[str, Any]:
    """Project a raw CRM company into fields agents usually need."""

    return {
        "id": company.get("id"),
        "slug": company.get("slug"),
        "name": company.get("name") or company.get("title"),
        "email": company.get("email"),
        "phone": company.get("phone") or company.get("phone_number"),
        "responsible": _pick_name(company.get("responsible") or company.get("manager")),
        "created_at": company.get("created_at"),
        "updated_at": company.get("updated_at"),
        "url": company.get("url") or company.get("website") or company.get("link"),
        "website": company.get("website") or company.get("url") or company.get("link"),
    }


def _compact_crm_deal(
    deal: dict[str, Any],
    *,
    funnel_name: str | None = None,
    lookups: dict[str, dict[Any, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Project a raw CRM deal into fields agents usually need."""
    return compact_crm_deal(
        deal,
        pick_name=_pick_name,
        first_present=_first_present,
        compact_people=_compact_people,
        funnel_name=funnel_name,
        lookups=lookups,
    )
