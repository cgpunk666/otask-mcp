"""Helpers for project folders, member sync, and partial project updates."""

from __future__ import annotations

from typing import Any

from ..client import OtaskAPIError
from ._envelopes import unwrap_list

_FOLDER_PAYLOAD_KEYS: tuple[str, ...] = (
    "folders",
    "projectFolders",
    "foldersOptions",
    "project_folders",
    "projectFoldersOptions",
    "sidebarFolders",
    "workspace_folders",
    "project_sidebar",
    "sidebar",
    "workspaceFolders",
)

_FOLDER_LIST_ATTEMPTS: tuple[tuple[str, str, dict[str, Any] | None], ...] = (
    ("POST", "/api/v1/ws/{ws_slug}", {}),
    ("GET", "/api/v1/ws/{ws_slug}/folders", None),
    ("GET", "/api/v1/ws/{ws_slug}/project-folders", None),
    ("GET", "/api/v1/ws/{ws_slug}/projects/folders", None),
    ("GET", "/api/v1/ws/{ws_slug}", None),
)


def normalize_optional_id(value: int | str | None) -> int | str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        if stripped.isdigit():
            return int(stripped)
        return stripped
    return value


def normalize_member_ids(member_ids: list[int] | list[str] | None) -> list[int | str] | None:
    if not member_ids:
        return None
    collected: list[int | str] = []
    for member_id in member_ids:
        normalized = normalize_optional_id(member_id)
        if normalized is not None:
            collected.append(normalized)
    return collected or None


def extract_project_folder_items(payload: Any) -> list[dict[str, Any]]:
    """Extract project sidebar folder dicts from heterogeneous API payloads."""

    if isinstance(payload, list):
        # If the list items are dicts with folder-like keys, return directly
        items = [item for item in payload if isinstance(item, dict)]
        if items and any(
            isinstance(item, dict) and (item.get("name") or item.get("title"))
            for item in items
        ):
            return items
        return items

    if not isinstance(payload, dict):
        return []

    for key in _FOLDER_PAYLOAD_KEYS:
        value = payload.get(key)
        if isinstance(value, list):
            items = [item for item in value if isinstance(item, dict)]
            if items:
                return items

    # Check one level of data nesting
    inner = payload.get("data")
    if inner is not None and inner is not payload:
        nested = extract_project_folder_items(inner)
        if nested:
            return nested

    # Check two levels of data nesting (data → data → folders)
    if isinstance(inner, dict):
        inner2 = inner.get("data")
        if inner2 is not None and inner2 is not inner:
            nested2 = extract_project_folder_items(inner2)
            if nested2:
                return nested2

    # Try unwrap_list with both default and folder-specific keys
    result = unwrap_list(payload, keys=_FOLDER_PAYLOAD_KEYS)
    if result:
        return result

    return unwrap_list(payload)


def match_folder_by_name(folders: list[dict[str, Any]], folder_name: str) -> dict[str, Any] | None:
    target = folder_name.strip().casefold()
    for folder in folders:
        name = folder.get("name") or folder.get("title")
        if isinstance(name, str) and name.strip().casefold() == target:
            return folder
    return None


async def fetch_project_folders(client: Any, ws_slug: str) -> tuple[list[dict[str, Any]], str | None]:
    """Return workspace project folders and the endpoint that produced them."""

    for method, template, body in _FOLDER_LIST_ATTEMPTS:
        endpoint = template.format(ws_slug=ws_slug)
        try:
            if method == "GET":
                data = await client.request(method, endpoint)
            else:
                data = await client.request(method, endpoint, json=body or {})
        except OtaskAPIError:
            continue
        folders = extract_project_folder_items(data)
        if folders:
            return folders, endpoint
    return [], None


async def resolve_project_folder_id(
    client: Any,
    ws_slug: str,
    *,
    folder_id: int | str | None = None,
    folder_name: str | None = None,
) -> tuple[int | str | None, str | None]:
    normalized_id = normalize_optional_id(folder_id)
    if normalized_id is not None:
        return normalized_id, None

    if folder_name is None or (isinstance(folder_name, str) and not folder_name.strip()):
        return None, None

    folders, _source = await fetch_project_folders(client, ws_slug)
    match = match_folder_by_name(folders, str(folder_name))
    if match is None:
        return None, f"Project folder {folder_name!r} not found (use otask_project_folders_list)"
    resolved = normalize_optional_id(match.get("id"))
    if resolved is None:
        return None, f"Project folder {folder_name!r} has no id"
    return resolved, None


def extract_created_project_identity(payload: Any) -> tuple[str | None, int | str | None]:
    """Extract created project slug/id from heterogeneous nested create responses."""

    if not isinstance(payload, dict):
        return (None, None)

    def _pick(record: dict[str, Any]) -> tuple[str | None, int | str | None]:
        slug_raw = record.get("slug")
        slug = str(slug_raw).strip() if isinstance(slug_raw, str) and slug_raw.strip() else None
        return slug, record.get("id")

    data_inner = payload.get("data")
    if isinstance(data_inner, dict):
        nested_project = data_inner.get("project")
        if isinstance(nested_project, dict):
            slug, project_id = _pick(nested_project)
            if slug or project_id is not None:
                return slug, project_id

    for container in (
        payload,
        data_inner if isinstance(data_inner, dict) else None,
        payload.get("project") if isinstance(payload.get("project"), dict) else None,
        payload.get("item") if isinstance(payload.get("item"), dict) else None,
        payload.get("result") if isinstance(payload.get("result"), dict) else None,
    ):
        if not isinstance(container, dict):
            continue
        slug, project_id = _pick(container)
        if slug or project_id is not None:
            return slug, project_id

    return (None, None)


def extract_project_member_ids(payload: Any) -> set[int | str]:
    """Collect member user ids from a project record or create response."""

    ids: set[int | str] = set()

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            members = node.get("members")
            if isinstance(members, list):
                for member in members:
                    if not isinstance(member, dict):
                        continue
                    member_id = normalize_optional_id(member.get("id") or member.get("user_id"))
                    if member_id is not None:
                        ids.add(member_id)
            for value in node.values():
                if isinstance(value, (dict, list)):
                    _walk(value)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(payload)
    return ids


async def request_project_patch(
    client: Any,
    ws_slug: str,
    project_slug: str,
    body: dict[str, Any],
) -> tuple[Any, str, str]:
    """Apply a partial project update; try PATCH then POST."""

    endpoint = f"/api/v1/ws/{ws_slug}/projects/{project_slug}"
    last_exc: OtaskAPIError | None = None
    for method in ("PATCH", "POST"):
        try:
            data = await client.request(method, endpoint, json=body)
            return data, method, endpoint
        except OtaskAPIError as exc:
            last_exc = exc
    if last_exc is not None:
        raise last_exc
    raise OtaskAPIError(status_code=500, method="PATCH", path=endpoint, body={"message": "project patch failed"})


def project_followup_needed(
    *,
    folder_id: int | str | None,
    member_ids: list[int | str] | None,
    end_at: str | None,
    company_id: int | str | None,
    create_body: dict[str, Any],
    omitted_on_fallback: set[str] | None = None,
) -> dict[str, Any]:
    """Build follow-up patch body for fields missing from the create request."""

    omitted = omitted_on_fallback or set()
    followup: dict[str, Any] = {}
    if folder_id is not None:
        followup["folder_id"] = folder_id
    if member_ids:
        followup["member_ids"] = member_ids
    if end_at is not None and not _is_missing(end_at) and ("end_at" in omitted or "end_at" not in create_body):
        followup["end_at"] = end_at
    if company_id is not None and ("company_id" in omitted or "company_id" not in create_body):
        followup["company_id"] = company_id
    return followup


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    return bool(isinstance(value, str) and not value.strip())
