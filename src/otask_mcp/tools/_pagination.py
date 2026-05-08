"""Pagination helper for oTask API list endpoints."""

from __future__ import annotations

from typing import Any


def paginate_all(
    do_request,  # callable: (client, config, method, endpoint, **kwargs) -> (data, error)
    client,  # OtaskClient instance
    config,  # OtaskConfig instance
    method: str,
    endpoint: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    page_size: int = 50,
    max_pages: int = 20,
    data_key: str = "data",
    ws_slug: str | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Fetch all pages from a paginated oTask API endpoint.

    Returns ``(result, error)`` tuple consistent with ``_do_request`` pattern.
    On success *result* is::

        {
            "items": [...],
            "total": int | None,
            "pages_fetched": int,
            "truncated": bool,
        }

    On failure *result* is ``None`` and *error* carries the normalised error dict.
    """
    if params is None:
        params = {}
    else:
        params = dict(params)  # shallow copy so we don't mutate the caller's dict

    params["per_page"] = page_size
    params["page"] = 1

    all_items: list[Any] = []
    pages_fetched = 0
    total: int | None = None
    truncated = False

    request_kwargs: dict[str, Any] = {}
    if ws_slug is not None:
        request_kwargs["ws_slug"] = ws_slug
    if json_body is not None:
        request_kwargs["json"] = json_body

    for page_num in range(1, max_pages + 1):
        params["page"] = page_num
        request_kwargs["params"] = params

        data, error = do_request(client, config, method, endpoint, **request_kwargs)
        if error is not None:
            return None, error

        pages_fetched += 1

        # Extract items from response
        page_items: list[Any]
        if isinstance(data, list):
            page_items = list(data)
        elif isinstance(data, dict):
            raw = data.get(data_key, data.get("items", data.get("records", [])))
            page_items = raw if isinstance(raw, list) else []
        else:
            page_items = []

        all_items.extend(page_items)

        # Extract total and pagination info
        if isinstance(data, dict):
            meta = data.get("meta")
            if isinstance(meta, dict):
                if total is None:
                    total = meta.get("total")
                last_page = meta.get("last_page") or meta.get("total_pages")
                if last_page is not None and page_num >= int(last_page):
                    break
                has_more = meta.get("has_more")
                if has_more is False:
                    break
            # Check pagination object too
            pagination = data.get("pagination")
            if isinstance(pagination, dict):
                if total is None:
                    total = pagination.get("total")
                last_page = pagination.get("last_page") or pagination.get("total_pages")
                if last_page is not None and page_num >= int(last_page):
                    break
            # Check links for next page
            links = data.get("links")
            if isinstance(links, dict) and links.get("next") is None and page_num > 0:
                break

        # Early stop if page returned fewer items than page_size
        if len(page_items) < page_size:
            break
    else:
        # Loop completed without break — we hit max_pages
        truncated = True

    result: dict[str, Any] = {
        "items": all_items,
        "total": total,
        "pages_fetched": pages_fetched,
        "truncated": truncated,
    }
    return result, None
