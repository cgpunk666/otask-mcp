"""Pagination helper for oTask API list endpoints."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ._envelopes import DEFAULT_LIST_KEYS, extract_response_meta, unwrap_list
from ._validation import validate_positive_int

LIST_PAGINATION_DOC = (
    "Pagination: use ``limit`` to control page size (maps to API ``per_page``), "
    "``page`` for the 1-based page number."
)


def validate_pagination(
    page: int | None = None,
    per_page: int | None = None,
) -> str | None:
    """Validate pagination parameters, return an error message or None."""

    err = validate_positive_int(page, "page", min_value=1)
    if err:
        return err
    err = validate_positive_int(per_page, "per_page", min_value=1, max_value=200)
    if err:
        return err
    return None


def resolve_page_and_limit(
    *,
    page: int | None = None,
    limit: int | None = None,
    per_page: int | None = None,
) -> tuple[int | None, int | None]:
    """Map agent-friendly ``limit``/``page`` to API ``per_page``/``page``.

    ``limit`` is an alias for ``per_page``. When both are provided, ``limit`` wins.
    """

    resolved_per_page = limit if limit is not None else per_page
    return page, resolved_per_page


async def paginate_all(
    do_request,
    client,
    config,
    method: str,
    endpoint: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    page_size: int = 50,
    max_pages: int = 20,
    data_key: str = "data",
    list_keys: tuple[str, ...] | None = None,
    extract_items: Callable[[Any], list[dict[str, Any]]] | None = None,
    ws_slug: str | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if params is None:
        params = {}
    else:
        params = dict(params)

    params["per_page"] = page_size
    params["page"] = 1

    all_items: list[Any] = []
    pages_fetched = 0
    total: int | None = None
    truncated = False

    list_keys = list_keys or (data_key, *DEFAULT_LIST_KEYS)

    request_kwargs: dict[str, Any] = {}
    if ws_slug is not None:
        request_kwargs["ws_slug"] = ws_slug
    if json_body is not None:
        request_kwargs["json"] = json_body

    for page_num in range(1, max_pages + 1):
        params["page"] = page_num
        request_kwargs["params"] = params

        data, error = await do_request(client, config, method, endpoint, **request_kwargs)
        if error is not None:
            return None, error

        pages_fetched += 1
        if extract_items is not None:
            page_items = extract_items(data)
        else:
            page_items = unwrap_list(data, keys=list_keys)
        all_items.extend(page_items)

        response_meta = extract_response_meta(data)
        meta = response_meta.get("meta")
        if isinstance(meta, dict):
            if total is None:
                total = meta.get("total")
            last_page = meta.get("last_page") or meta.get("total_pages")
            if last_page is not None and page_num >= int(last_page):
                break
            has_more = meta.get("has_more")
            if has_more is False:
                break

        pagination = response_meta.get("pagination")
        if isinstance(pagination, dict):
            if total is None:
                total = pagination.get("total")
            last_page = pagination.get("last_page") or pagination.get("total_pages")
            if last_page is not None and page_num >= int(last_page):
                break

        links = response_meta.get("links")
        if isinstance(links, dict) and links.get("next") is None and page_num > 0:
            break

        if len(page_items) < page_size:
            break
    else:
        truncated = True

    return {
        "items": all_items,
        "total": total,
        "pages_fetched": pages_fetched,
        "truncated": truncated,
    }, None
