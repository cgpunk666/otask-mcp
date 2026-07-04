"""CRM bulk-delete helpers: id/slug resolution and post-delete verification."""

from __future__ import annotations

import asyncio
from typing import Any

from ..client import OtaskAPIError

_DELETE_NOT_VERIFIED_MSG = (
    "oTask API returned success but the record(s) still appear in list queries. "
    "This is a known upstream issue with bulk DELETE /crm/companies and /crm/contacts — "
    "try deleting in the oTask UI or contact oTask support."
)


def _coerce_numeric_id(value: int | str) -> int | None:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _dedupe_ids(ids: list[int]) -> list[int]:
    seen: set[int] = set()
    out: list[int] = []
    for value in ids:
        if value not in seen:
            seen.add(value)
            out.append(value)
    return out


async def resolve_company_ids_for_bulk_delete(
    client: Any,
    ws_slug: str,
    *,
    company_ids: list[int | str] | None,
    ids: list[int | str] | None,
    company_slugs: list[int | str] | None,
) -> tuple[list[int], list[str]]:
    """Merge ``company_ids``, ``ids``, and ``company_slugs`` into numeric ids for ``lists`` body."""

    resolved: list[int] = []
    errors: list[str] = []

    for raw in list(company_ids or []) + list(ids or []):
        numeric = _coerce_numeric_id(raw)
        if numeric is not None:
            resolved.append(numeric)
        else:
            errors.append(f"invalid company id: {raw!r}")

    for ref in company_slugs or []:
        numeric = _coerce_numeric_id(ref)
        if numeric is not None:
            resolved.append(numeric)
            continue
        ref_text = str(ref).strip()
        if not ref_text:
            errors.append("empty company_slug")
            continue
        endpoint = f"/api/v1/ws/{ws_slug}/crm/companies/{ref_text}"
        try:
            payload = await client.request("GET", endpoint)
        except OtaskAPIError as exc:
            errors.append(f"could not resolve company_slug {ref_text!r}: {exc.message}")
            continue
        company_id = _extract_entity_id(payload)
        if company_id is None:
            errors.append(f"company_slug {ref_text!r} did not return an id")
            continue
        resolved.append(company_id)

    return _dedupe_ids(resolved), errors


async def resolve_contact_ids_for_bulk_delete(
    client: Any,
    ws_slug: str,
    *,
    contact_ids: list[int | str] | None,
    ids: list[int | str] | None,
    contact_slugs: list[int | str] | None,
) -> tuple[list[int], list[str]]:
    """Merge contact id/slug lists into numeric ids for bulk DELETE."""

    resolved: list[int] = []
    errors: list[str] = []

    for raw in list(contact_ids or []) + list(ids or []):
        numeric = _coerce_numeric_id(raw)
        if numeric is not None:
            resolved.append(numeric)
        else:
            errors.append(f"invalid contact id: {raw!r}")

    for ref in contact_slugs or []:
        numeric = _coerce_numeric_id(ref)
        if numeric is not None:
            resolved.append(numeric)
            continue
        ref_text = str(ref).strip()
        if not ref_text:
            errors.append("empty contact_slug")
            continue
        endpoint = f"/api/v1/ws/{ws_slug}/crm/contacts/{ref_text}"
        try:
            payload = await client.request("GET", endpoint)
        except OtaskAPIError as exc:
            errors.append(f"could not resolve contact_slug {ref_text!r}: {exc.message}")
            continue
        contact_id = _extract_entity_id(payload)
        if contact_id is None:
            errors.append(f"contact_slug {ref_text!r} did not return an id")
            continue
        resolved.append(contact_id)

    return _dedupe_ids(resolved), errors


def _extract_entity_id(payload: Any) -> int | None:
    if not isinstance(payload, dict):
        return None
    for candidate in (payload, payload.get("data") if isinstance(payload.get("data"), dict) else None):
        if not isinstance(candidate, dict):
            continue
        raw_id = candidate.get("id")
        numeric = _coerce_numeric_id(raw_id) if raw_id is not None else None
        if numeric is not None:
            return numeric
    return None


async def _entity_still_exists_by_get(
    client: Any,
    ws_slug: str,
    *,
    entity: str,
    entity_id: int,
) -> bool:
    """True when GET by id returns 200 with an entity payload (not deleted)."""

    endpoint = f"/api/v1/ws/{ws_slug}/crm/{entity}/{entity_id}"
    try:
        payload = await client.request("GET", endpoint)
    except OtaskAPIError as exc:
        if exc.status_code == 404:
            return False
        raise
    if not isinstance(payload, dict):
        return True
    data = payload.get("data", payload)
    if isinstance(data, dict) and data.get("id") is not None:
        deleted_at = data.get("deleted_at")
        if deleted_at not in (None, ""):
            return False
        raw_id = data.get("id")
        if isinstance(raw_id, (int, str)):
            return _coerce_numeric_id(raw_id) == entity_id
        return False
    return True


async def find_companies_still_present(
    client: Any,
    ws_slug: str,
    company_ids: list[int],
) -> list[int]:
    """Return company ids still reachable via GET after bulk delete."""

    still: list[int] = []
    for company_id in company_ids:
        try:
            if await _entity_still_exists_by_get(client, ws_slug, entity="companies", entity_id=company_id):
                still.append(company_id)
        except OtaskAPIError:
            continue
    return still


async def find_contacts_still_present(
    client: Any,
    ws_slug: str,
    contact_ids: list[int],
) -> list[int]:
    """Return contact ids still reachable via GET after bulk delete."""

    still: list[int] = []
    for contact_id in contact_ids:
        try:
            if await _entity_still_exists_by_get(client, ws_slug, entity="contacts", entity_id=contact_id):
                still.append(contact_id)
        except OtaskAPIError:
            continue
    return still


def apply_delete_verification_meta(
    result: dict[str, Any],
    *,
    entity_label: str,
    requested_ids: list[int],
    still_present_ids: list[int],
    resolve_errors: list[str] | None = None,
) -> dict[str, Any]:
    """Augment a normalized success dict with verification outcome; flip ``ok`` when records remain."""

    meta = result.setdefault("_meta", {})
    if isinstance(meta, dict):
        meta["delete_requested_ids"] = requested_ids
        meta["delete_verified"] = len(still_present_ids) == 0
        meta["still_present_ids"] = still_present_ids
        if resolve_errors:
            meta["resolve_errors"] = resolve_errors

    if resolve_errors and not requested_ids:
        result["ok"] = False
        result["error"] = "; ".join(resolve_errors)
        result["error_code"] = "validation_error"
        return result

    if still_present_ids:
        result["ok"] = False
        result["error"] = _DELETE_NOT_VERIFIED_MSG
        result["error_code"] = "delete_not_verified"
        result["still_present_ids"] = still_present_ids
        result["entity"] = entity_label

    return result


async def _find_entity_ids_still_present(
    client: Any,
    ws_slug: str,
    *,
    entity: str,
    entity_ids: list[int],
) -> list[int]:
    """Return entity ids still reachable via GET after delete."""
    still: list[int] = []
    for eid in entity_ids:
        try:
            if await _entity_still_exists_by_get(client, ws_slug, entity=entity, entity_id=eid):
                still.append(eid)
        except OtaskAPIError:
            continue
    return still


_MAX_DELETE_RETRIES = 3
_RETRY_DELAY_S = 0.5


async def delete_and_verify_with_retry(
    client: Any,
    config: Any,
    ws_slug: str,
    *,
    entity: str,
    endpoint: str,
    effective_ids: list[int],
    max_retries: int = _MAX_DELETE_RETRIES,
) -> tuple[list[int], list[int]]:
    """Delete entities and verify with retry when upstream silently fails.

    Returns ``(still_present_ids, temporary_errors)``.
    """

    from ..server_core import _do_request

    remain: list[int] = list(effective_ids)
    temp_errors: list[int] = []

    for attempt in range(max_retries):
        if not remain:
            break

        _, err = await _do_request(
            client,
            config,
            "DELETE",
            endpoint,
            json={"lists": remain},
            ws_slug=ws_slug,
        )
        if err is not None:
            temp_errors.extend(remain)
            break

        if attempt < max_retries - 1:
            await asyncio.sleep(_RETRY_DELAY_S)

        remain = await _find_entity_ids_still_present(
            client, ws_slug, entity=entity, entity_ids=remain,
        )

    return remain, temp_errors
