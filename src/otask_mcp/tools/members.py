"""Autonomous extraction - members domain tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP


def register_members_tools(mcp_server: FastMCP, *, helpers: dict[str, Any]) -> dict[str, Any]:
    """Register members tools on the provided FastMCP instance."""

    def _compact_params(*args: Any, **kwargs: Any) -> Any:
        return helpers["_compact_params"](*args, **kwargs)

    def _config_factory(*args: Any, **kwargs: Any) -> Any:
        return helpers["_config_factory"](*args, **kwargs)

    def _do_request(*args: Any, **kwargs: Any) -> Any:
        return helpers["_do_request"](*args, **kwargs)

    def _extract_ws_slug_from_endpoint(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_ws_slug_from_endpoint"](*args, **kwargs)

    def _get_client(*args: Any, **kwargs: Any) -> Any:
        return helpers["_get_client"](*args, **kwargs)

    def _missing_ws_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_missing_ws_error"](*args, **kwargs)

    def _normalize_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_error"](*args, **kwargs)

    def _normalize_success(*args: Any, **kwargs: Any) -> Any:
        return helpers["_normalize_success"](*args, **kwargs)

    def _resolve_ws_slug(*args: Any, **kwargs: Any) -> Any:
        return helpers["_resolve_ws_slug"](*args, **kwargs)

    def _validation_error(*args: Any, **kwargs: Any) -> Any:
        return helpers["_validation_error"](*args, **kwargs)

    def _extract_items(*args: Any, **kwargs: Any) -> Any:
        return helpers["_extract_items"](*args, **kwargs)

    OtaskAPIError = helpers["OtaskAPIError"]

    def _compact_member_candidate(member: dict[str, Any]) -> dict[str, Any]:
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

    def _candidate_match_value(candidate: dict[str, Any]) -> str:
        parts = [candidate.get("name"), candidate.get("email"), candidate.get("slug")]
        normalized = [str(part).strip().casefold() for part in parts if part is not None and str(part).strip()]
        return " ".join(normalized)

    def _candidate_exact_values(candidate: dict[str, Any]) -> set[str]:
        values = {
            str(candidate.get("user_id")).strip().casefold() if candidate.get("user_id") is not None else "",
            str(candidate.get("name")).strip().casefold() if candidate.get("name") else "",
            str(candidate.get("email")).strip().casefold() if candidate.get("email") else "",
            str(candidate.get("slug")).strip().casefold() if candidate.get("slug") else "",
        }
        return {value for value in values if value}

    def _score_candidate(candidate: dict[str, Any], needle: str) -> tuple[int, str, str]:
        exact_values = _candidate_exact_values(candidate)
        if needle in exact_values:
            rank = 0
        else:
            text = _candidate_match_value(candidate)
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


    @mcp_server.tool()
    def otask_members_list(
        ws_slug: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        """List workspace members (paginated)."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params({"page": page, "per_page": per_page, "search": search})
        client = _get_client(config)
        data, err = _do_request(
            client,
            config,
            method,
            endpoint,
            params=params,
            ws_slug=_extract_ws_slug_from_endpoint(endpoint),
        )
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_get(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get detailed info for a workspace member."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{member_id}/info"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, member_id=member_id)
        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_invite(
        emails: list[str],
        ws_slug: str | None = None,
        role_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Invite users to a workspace by email."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/invite"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        if not emails:
            return _validation_error(method=method, endpoint=endpoint, error="emails must not be empty")
        body = _compact_params({"emails": emails, "role_id": role_id})

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_change_role(
        member_id: int | str,
        role_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Change a workspace member's role."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/change-role"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json={"member_id": member_id, "role_id": role_id})
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_remove(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Remove a member from a workspace."""

        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{member_id}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, member_id=member_id)

        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_info(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Get detailed info about a workspace member."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/info"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        client = _get_client(config)
        data, err = _do_request(client, config, method, endpoint)
        if err is not None:
            return err
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_update(
        member_id: int | str,
        ws_slug: str | None = None,
        role_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Update a workspace member (e.g. change role)."""

        method = "PUT"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/update"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        body = _compact_params({"role_id": role_id})
        if not body:
            return _validation_error(method=method, endpoint=endpoint, error="Update body must not be empty")

        client = _get_client(config)
        try:
            data = client.request(method, endpoint, json=body)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_destroy(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Remove a member from the workspace."""

        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/destroy"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_cancel_invite(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Cancel a pending workspace invitation."""

        method = "DELETE"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/cancel"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_accept(
        member_id: int | str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Accept a workspace invitation."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/{id}/accept"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws, id=member_id)

        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_members_export(
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Export workspace members list."""

        method = "POST"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members/export"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        client = _get_client(config)
        try:
            data = client.request(method, endpoint)
        except OtaskAPIError as exc:
            return _normalize_error(exc, method=method, endpoint=endpoint)
        return _normalize_success(method=method, endpoint=endpoint, data=data)

    @mcp_server.tool()
    def otask_member_resolve(
        query: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Resolve a workspace member by id/name/email/slug with relevance ordering."""

        method = "GET"
        config = _config_factory()
        resolved_ws = _resolve_ws_slug(config, ws_slug)
        endpoint_template = "/api/v1/ws/{ws_slug}/members"
        if not resolved_ws:
            return _missing_ws_error(method=method, endpoint=endpoint_template)
        endpoint = endpoint_template.format(ws_slug=resolved_ws)

        if not isinstance(query, str) or not query.strip():
            return _validation_error(method=method, endpoint=endpoint, error="query must not be empty", field="query")

        normalized_query = query.strip().casefold()
        params = {"search": query.strip()}

        client = _get_client(config)
        data, err = _do_request(
            client,
            config,
            method,
            endpoint,
            params=params,
            ws_slug=_extract_ws_slug_from_endpoint(endpoint),
        )
        if err is not None:
            return err

        raw_members = _extract_items(data, candidate_keys=("members", "items", "records", "data"))
        candidates = [_compact_member_candidate(member) for member in raw_members]
        ranked_matches = [candidate for candidate in candidates if _score_candidate(candidate, normalized_query)[0] < 3]
        ranked_matches.sort(key=lambda candidate: _score_candidate(candidate, normalized_query))

        resolved = None
        ambiguous = False
        if ranked_matches:
            top_rank = _score_candidate(ranked_matches[0], normalized_query)[0]
            top_matches = [candidate for candidate in ranked_matches if _score_candidate(candidate, normalized_query)[0] == top_rank]
            ambiguous = len(top_matches) > 1
            if not ambiguous:
                winner = top_matches[0]
                resolved = {
                    "user_id": winner.get("user_id"),
                    "name": winner.get("name"),
                    "email": winner.get("email"),
                }

        return _normalize_success(
            method=method,
            endpoint=endpoint,
            data={
                "resolved": resolved,
                "matches": ranked_matches,
                "ambiguous": ambiguous,
            },
        )

    return {"otask_members_list": otask_members_list, "otask_member_get": otask_member_get, "otask_member_invite": otask_member_invite, "otask_member_change_role": otask_member_change_role, "otask_member_remove": otask_member_remove, "otask_member_info": otask_member_info, "otask_member_update": otask_member_update, "otask_member_destroy": otask_member_destroy, "otask_member_cancel_invite": otask_member_cancel_invite, "otask_member_accept": otask_member_accept, "otask_members_export": otask_members_export, "otask_member_resolve": otask_member_resolve}