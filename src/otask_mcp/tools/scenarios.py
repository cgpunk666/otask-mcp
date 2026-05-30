"""Scenario facade tools for oTask MCP — agent-first high-level operations.

These tools compose multiple lower-level API calls into structured,
intent-driven responses that an LLM agent can consume directly.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations as _TA


def register_scenarios_tools(mcp_server: FastMCP) -> dict[str, Any]:
    """Register scenario facades on the provided FastMCP instance."""

    def _ann(
        ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True
    ) -> _TA:
        return _TA(
            readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow
        )

    # ── internal helpers ────────────────────────────────────────────────────

    def _parse_dt(value: Any) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

    def _tokenize_query(value: str) -> list[str]:
        return [t for t in re.findall(r"\w+", (value or "").casefold()) if t]

    def _extract_members(data: Any) -> list[dict[str, Any]]:
        """Best-effort member extraction across known envelope variants."""
        if isinstance(data, list):
            return [m for m in data if isinstance(m, dict)]
        if not isinstance(data, dict):
            return []

        # direct arrays
        for key in ("members", "items", "records", "list"):
            val = data.get(key)
            if isinstance(val, list):
                return [m for m in val if isinstance(m, dict)]

        # nested under common containers
        for key in ("data", "result", "payload"):
            inner = data.get(key)
            if isinstance(inner, list):
                return [m for m in inner if isinstance(m, dict)]
            if isinstance(inner, dict):
                for inner_key in ("members", "items", "records", "list", "data"):
                    val = inner.get(inner_key)
                    if isinstance(val, list):
                        return [m for m in val if isinstance(m, dict)]
                    if isinstance(val, dict):
                        deep_list = val.get("list")
                        if isinstance(deep_list, list):
                            return [m for m in deep_list if isinstance(m, dict)]

        return []

    def _ws_check(
        config: Any, ws_slug: str | None, method: str, endpoint_template: str
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Resolve workspace slug and return (slug, error) tuple."""
        from ..server_core import _missing_ws_error, _resolve_ws_slug

        resolved = _resolve_ws_slug(config, ws_slug)
        if not resolved:
            return None, _missing_ws_error(method=method, endpoint=endpoint_template)
        return resolved, None

    # ── Tool 1: otask_task_resolve ──────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_task_resolve(
        query: str,
        project: str | None = None,
        performer: str | int | None = None,
        max_candidates: int = 10,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Find tasks by query string, project, and/or performer.

        Searches via compact_list, ranks by title relevance, and returns
        a shortlist of candidate tasks the agent can act on directly.
        Returns 3-10 ranked matches with compact task fields.
        """
        from ..server import _config_factory, _get_client
        from ..server_core import (
            _compact_params,
            _compact_task,
            _do_request,
            _extract_compact_pagination,
            _extract_task_items,
            _normalize_success,
            _validation_error,
        )

        method = "GET"
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        config = _config_factory()
        resolved_ws, err = _ws_check(config, ws_slug, method, endpoint_template)
        if err is not None:
            return err

        if not query or not query.strip():
            return _validation_error(
                method=method,
                endpoint=endpoint_template,
                error="query is required",
                field="query",
            )

        max_candidates = max(max_candidates, 3)
        max_candidates = min(max_candidates, 10)

        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        params = _compact_params(
            {
                "search": query.strip(),
                "project": project,
                "performer": performer,
                "per_page": 50,
            }
        )
        client = _get_client(config)
        data, err = _do_request(
            client, config, method, endpoint, params=params, ws_slug=resolved_ws
        )
        if err is not None:
            return err

        from ..tools._envelopes import (
            _soft_text_contains,
            post_filter_tasks,
            strip_task_search_params,
        )

        tasks = _extract_task_items(data)
        if not tasks:
            fallback_params = strip_task_search_params(params)
            fallback_data, fallback_err = _do_request(
                client, config, method, endpoint, params=fallback_params, ws_slug=resolved_ws
            )
            if fallback_err is None:
                fallback_tasks = _extract_task_items(fallback_data)
                tasks, _ = post_filter_tasks(
                    [task for task in fallback_tasks if isinstance(task, dict)],
                    project=project,
                    search=query.strip(),
                )
        pagination = _extract_compact_pagination(data)

        # Rank and filter by tokenized relevance to avoid non-matching candidates
        q = query.strip().casefold()
        q_tokens = _tokenize_query(q)

        def _relevance_score(task: dict[str, Any]) -> tuple[int, str]:
            title = (task.get("name") or task.get("title") or "").casefold()
            desc = (task.get("description") or "").casefold()
            slug = str(task.get("slug") or "").casefold()
            title_tokens = set(_tokenize_query(title))
            desc_tokens = set(_tokenize_query(desc))
            slug_tokens = set(_tokenize_query(slug))

            if title == q:
                return (1000, title)
            if title.startswith(q):
                return (900, title)
            if q and _soft_text_contains(title, q):
                return (850, title)
            if q and q in slug:
                return (840, title)

            # Token relevance with substring support inside tokens.
            # This preserves useful matches for generic queries while
            # still filtering out completely unrelated tasks.
            if q_tokens:
                title_hits = sum(1 for tok in q_tokens if tok in title or tok in " ".join(title_tokens))
                slug_hits = sum(1 for tok in q_tokens if tok in slug or tok in " ".join(slug_tokens))
                desc_hits = sum(1 for tok in q_tokens if tok in desc or tok in " ".join(desc_tokens))
                if title_hits == len(q_tokens):
                    return (800, title)
                if slug_hits == len(q_tokens):
                    return (780, title)
                if title_hits > 0:
                    return (700 + min(title_hits, 5), title)
                if slug_hits > 0:
                    return (680 + min(slug_hits, 5), title)
                if desc_hits == len(q_tokens):
                    return (500, title)
                if desc_hits > 0:
                    return (400 + min(desc_hits, 5), title)

            return (0, title)

        scored: list[tuple[int, str, dict[str, Any]]] = []
        for task in tasks:
            score, sort_title = _relevance_score(task)
            if score > 0:
                scored.append((score, sort_title, task))

        if not scored and query.strip():
            fallback_params = strip_task_search_params(params)
            fallback_data, fallback_err = _do_request(
                client, config, method, endpoint, params=fallback_params, ws_slug=resolved_ws
            )
            if fallback_err is None:
                fallback_tasks = _extract_task_items(fallback_data)
                filtered_tasks, _ = post_filter_tasks(
                    [task for task in fallback_tasks if isinstance(task, dict)],
                    project=project,
                    search=query.strip(),
                )
                for task in filtered_tasks:
                    score, sort_title = _relevance_score(task)
                    if score > 0:
                        scored.append((score, sort_title, task))
                if scored:
                    pagination = _extract_compact_pagination(fallback_data)

        scored.sort(key=lambda item: (-item[0], item[1]))
        candidates = [item[2] for item in scored[:max_candidates]]
        compact = [_compact_task(t) for t in candidates]

        payload = {
            "query": query,
            "filters": _compact_params({"project": project, "performer": performer}),
            "total_matches": pagination.get("total") or len(tasks),
            "candidates": compact,
            "count": len(compact),
        }
        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    # ── Tool 2: otask_project_health ────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_project_health(
        project: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Return a compact project health snapshot.

        Includes deadline summary, overdue/blocked/review/stale task counts,
        budget vs expenses indicator, and member load overview.
        Produces a structured summary — not raw API payload.
        """
        from ..server import _config_factory, _get_client
        from ..server_core import (
            _compact_params,
            _compact_task,
            _do_request,
            _extract_task_items,
            _normalize_success,
            _validation_error,
        )

        method = "GET"
        endpoint_template = "/api/v1/ws/{ws_slug}"
        config = _config_factory()
        resolved_ws, err = _ws_check(config, ws_slug, method, endpoint_template)
        if err is not None:
            return err

        if not project or not str(project).strip():
            return _validation_error(
                method=method,
                endpoint=endpoint_template,
                error="project is required",
                field="project",
            )

        client = _get_client(config)

        # Fetch tasks for the project (up to 200)
        tasks_endpoint = f"/api/v1/ws/{resolved_ws}/tasks"
        tasks_data, tasks_err = _do_request(
            client,
            config,
            method,
            tasks_endpoint,
            params=_compact_params({"project": project, "per_page": 200, "separate_subtasks": True}),
            ws_slug=resolved_ws,
        )
        if tasks_err is not None:
            return tasks_err
        tasks = _extract_task_items(tasks_data)

        # Fetch project info
        project_endpoint = f"/api/v1/ws/{resolved_ws}/panel/projects"
        proj_data, proj_err = _do_request(
            client,
            config,
            method,
            project_endpoint,
            params=_compact_params({"per_page": 50}),
            ws_slug=resolved_ws,
        )
        if proj_err is not None:
            return proj_err

        # Find the matching project
        proj_items_raw: list[dict[str, Any]] = []
        if isinstance(proj_data, dict):
            for key in ("projects", "items", "records"):
                v = proj_data.get(key)
                if isinstance(v, list):
                    proj_items_raw = [p for p in v if isinstance(p, dict)]
                    break
            if not proj_items_raw:
                inner = proj_data.get("data")
                if isinstance(inner, dict):
                    for key in ("projects", "items", "records"):
                        v = inner.get(key)
                        if isinstance(v, list):
                            proj_items_raw = [p for p in v if isinstance(p, dict)]
                            break
                elif isinstance(inner, list):
                    proj_items_raw = [p for p in inner if isinstance(p, dict)]

        project_info: dict[str, Any] = {}
        target = str(project).strip()
        for p in proj_items_raw:
                if isinstance(p, dict) and (
                    str(p.get("id") or "") == target
                    or str(p.get("slug") or "") == target
                ):
                    project_info = p
                    break

        now_utc = datetime.now(UTC)
        compact_tasks = [_compact_task(t) for t in tasks if isinstance(t, dict)]

        # Deadline analysis
        tasks_with_deadlines = [
            t
            for t in compact_tasks
            if t.get("end_at") or t.get("localtz_end_at")
        ]
        overdue: list[dict[str, Any]] = []
        due_soon: list[dict[str, Any]] = []
        soon_cutoff = now_utc + timedelta(days=3)

        for t in tasks_with_deadlines:
            dt = _parse_dt(t.get("end_at") or t.get("localtz_end_at"))
            if dt is None:
                continue
            if dt < now_utc:
                overdue.append(t)
            elif dt <= soon_cutoff:
                due_soon.append(t)

        # Blocked / review / stale
        blocked_count = sum(
            1
            for t in compact_tasks
            if any(
                token in (t.get("column_name") or t.get("status_name") or "").casefold()
                for token in ("block", "заблок", "hold", "стоп")
            )
        )
        review_count = sum(
            1
            for t in compact_tasks
            if any(
                token in (t.get("column_name") or t.get("status_name") or "").casefold()
                for token in ("review", "qa", "verify", "провер", "ревью", "тест")
            )
        )
        stale_before = now_utc - timedelta(days=14)
        stale_count = 0
        for raw in tasks:
            if not isinstance(raw, dict):
                continue
            for key in (
                "updated_at",
                "localtz_updated_at",
                "created_at",
                "localtz_created_at",
            ):
                dt = _parse_dt(raw.get(key))
                if dt is not None and dt <= stale_before:
                    stale_count += 1
                    break

        unassigned = sum(
            1
            for t in compact_tasks
            if not isinstance(t.get("performers"), list)
            or len(t.get("performers") or []) == 0
        )

        # Member load
        member_load: dict[str, int] = {}
        for t in compact_tasks:
            performers = t.get("performers")
            if isinstance(performers, list):
                for p in performers:
                    if isinstance(p, dict) and p.get("name"):
                        name = p["name"]
                        member_load[name] = member_load.get(name, 0) + 1

        payload = {
            "project": {
                "id": project_info.get("id"),
                "slug": project_info.get("slug"),
                "name": project_info.get("name") or project_info.get("title"),
                "status": (
                    project_info.get("status")
                    if isinstance(project_info.get("status"), (str, dict))
                    else None
                ),
            },
            "tasks": {
                "total": len(compact_tasks),
                "overdue": len(overdue),
                "due_soon": len(due_soon),
                "blocked": blocked_count,
                "in_review": review_count,
                "stale_14d": stale_count,
                "unassigned": unassigned,
            },
            "deadlines": {
                "upcoming": [
                    {
                        "slug": t.get("slug"),
                        "title": t.get("title"),
                        "end_at": t.get("end_at") or t.get("localtz_end_at"),
                    }
                    for t in due_soon[:5]
                ],
                "overdue_items": [
                    {
                        "slug": t.get("slug"),
                        "title": t.get("title"),
                        "end_at": t.get("end_at") or t.get("localtz_end_at"),
                    }
                    for t in overdue[:5]
                ],
            },
            "member_load": {
                name: count
                for name, count in sorted(
                    member_load.items(), key=lambda x: -x[1]
                )[:10]
            },
        }
        return _normalize_success(
            method=method, endpoint=endpoint_template.format(ws_slug=resolved_ws), data=payload
        )

    # ── Tool 3: otask_workload ──────────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_workload(
        member_or_team: str,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Show workload snapshot for a member or team across all projects.

        Returns active task count, overdue count, timers running indicators,
        and recent activity summary. Accepts a member name, email, or ID.
        """
        from ..server import _config_factory, _get_client
        from ..server_core import (
            _compact_params,
            _compact_task,
            _do_request,
            _extract_task_items,
            _make_error,
            _normalize_success,
        )

        method = "GET"
        endpoint_template = "/api/v1/ws/{ws_slug}"
        config = _config_factory()
        resolved_ws, err = _ws_check(config, ws_slug, method, endpoint_template)
        if err is not None:
            return err

        client = _get_client(config)

        # Resolve member
        members_endpoint = f"/api/v1/ws/{resolved_ws}/members"
        members_data, members_err = _do_request(
            client, config, method, members_endpoint, ws_slug=resolved_ws, params={"per_page": 100}
        )
        if members_err is not None:
            return members_err

        members_raw = _extract_members(members_data)

        query = member_or_team.strip().casefold()
        member: dict[str, Any] | None = None
        for m in members_raw:
            uid = str(m.get("user_id") or m.get("id") or "")
            name = (m.get("name") or m.get("full_name") or "").casefold()
            email = (m.get("email") or "").casefold()
            slug = (m.get("slug") or "").casefold()
            if query == uid or query == slug or query in name or query in email:
                member = m
                break

        if member is None:
            return _make_error(
                f"Member not found: {query}",
                status_code=404,
                detail={"method": method, "endpoint": members_endpoint},
                method=method,
                endpoint=members_endpoint,
                error_code="not_found",
            )

        member_id = member.get("user_id") or member.get("id")
        member_name = member.get("name") or member.get("full_name") or str(member_id)

        # Fetch tasks for this member
        tasks_endpoint = f"/api/v1/ws/{resolved_ws}/tasks"
        tasks_data, tasks_err = _do_request(
            client,
            config,
            method,
            tasks_endpoint,
            params=_compact_params(
                {"performer": member_id, "per_page": 200, "separate_subtasks": True}
            ),
            ws_slug=resolved_ws,
        )
        if tasks_err is not None:
            return tasks_err

        tasks = _extract_task_items(tasks_data)
        compact = [_compact_task(t) for t in tasks if isinstance(t, dict)]

        now_utc = datetime.now(UTC)
        overdue_count = 0
        active_count = 0
        for t in compact:
            dt = _parse_dt(t.get("end_at") or t.get("localtz_end_at"))
            if dt is not None and dt < now_utc:
                overdue_count += 1
            # Active = not done and recent activity
            col_name = (t.get("column_name") or t.get("status_name") or "").casefold()
            if not col_name or ("done" not in col_name and "заверш" not in col_name):
                active_count += 1

        # Per-project breakdown
        by_project: dict[str, int] = {}
        for t in compact:
            proj = t.get("project")
            if isinstance(proj, dict) and proj.get("name"):
                pname = str(proj["name"])
            elif proj and not isinstance(proj, dict):
                pname = str(proj)
            else:
                pname = "unknown"
            by_project[pname] = by_project.get(pname, 0) + 1

        # Recent activity (tasks updated in last 7 days)
        cutoff = now_utc - timedelta(days=7)
        recent: list[dict[str, Any]] = []
        for raw in tasks:
            if not isinstance(raw, dict):
                continue
            for key in ("updated_at", "localtz_updated_at"):
                dt = _parse_dt(raw.get(key))
                if dt is not None and dt > cutoff:
                    ct = _compact_task(raw)
                    recent.append(
                        {
                            "slug": ct.get("slug"),
                            "title": ct.get("title"),
                            "updated_at": raw.get(key),
                        }
                    )
                    break

        payload = {
            "member": {
                "id": member_id,
                "name": member_name,
                "email": member.get("email"),
            },
            "summary": {
                "active_tasks": active_count,
                "total_tasks": len(compact),
                "overdue": overdue_count,
                "recent_activity_7d": len(recent),
            },
            "by_project": {
                name: count
                for name, count in sorted(by_project.items(), key=lambda x: -x[1])
            },
            "recent_items": recent[:5],
        }
        return _normalize_success(
            method=method,
            endpoint=endpoint_template.format(ws_slug=resolved_ws),
            data=payload,
        )

    # ── Tool 4: otask_changes_since ─────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_changes_since(
        since: str,
        project: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """Show which tasks were created, updated, or completed since a timestamp.

        ``since`` accepts ISO-8601 strings or human phrases like '2h', '1d', '3d',
        '1w'. Returns a compact changelog grouped by change type.
        """
        from ..server import _config_factory, _get_client
        from ..server_core import (
            _compact_params,
            _compact_task,
            _do_request,
            _extract_task_items,
            _normalize_success,
            _validation_error,
        )

        method = "GET"
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        config = _config_factory()
        resolved_ws, err = _ws_check(config, ws_slug, method, endpoint_template)
        if err is not None:
            return err

        # Parse since
        since_dt = _parse_human_since(since)
        if since_dt is None:
            return _validation_error(
                method=method,
                endpoint=endpoint_template,
                error=f"Invalid since value: {since!r}. Use ISO-8601 or shorthand like '2h', '1d', '7d', '2w'.",
                field="since",
            )

        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = _get_client(config)
        params = _compact_params(
            {"project": project, "per_page": 200, "separate_subtasks": False}
        )
        data, err = _do_request(
            client, config, method, endpoint, params=params, ws_slug=resolved_ws
        )
        if err is not None:
            return err

        tasks = _extract_task_items(data)
        created: list[dict[str, Any]] = []
        updated: list[dict[str, Any]] = []
        completed: list[dict[str, Any]] = []

        for raw in tasks:
            if not isinstance(raw, dict):
                continue
            ct = _compact_task(raw)
            # Created
            created_dt = _parse_dt(raw.get("created_at") or raw.get("localtz_created_at"))
            if created_dt is not None and created_dt > since_dt:
                created.append(ct)
                continue

            # Updated (but not created)
            updated_dt = _parse_dt(
                raw.get("updated_at") or raw.get("localtz_updated_at")
            )
            if updated_dt is not None and updated_dt > since_dt:
                updated.append(ct)

            # Completed check
            if raw.get("is_done") or raw.get("done") or raw.get("completed"):
                done_dt = _parse_dt(
                    raw.get("completed_at")
                    or raw.get("localtz_completed_at")
                    or raw.get("done_at")
                )
                if done_dt is not None and done_dt > since_dt:
                    completed.append(ct)

        payload = {
            "since": since_dt.isoformat(),
            "filters": _compact_params({"project": project}),
            "summary": {
                "created": len(created),
                "updated": len(updated),
                "completed": len(completed),
                "total_scanned": len(tasks),
            },
            "created": created[:20],
            "updated": updated[:20],
            "completed": completed[:20],
        }
        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    # ── Tool 5: otask_review_queue ──────────────────────────────────────────

    @mcp_server.tool(annotations=_ann(ro=True, idi=True))
    def otask_review_queue(
        project: str | None = None,
        ws_slug: str | None = None,
    ) -> dict[str, Any]:
        """List tasks that need attention: stale assignments, overdue, unassigned,
        and blocked tasks across the workspace (or scoped to one project).

        Returns grouped summary so agents can triage work immediately.
        """
        from ..server import _config_factory, _get_client
        from ..server_core import (
            _compact_params,
            _compact_task,
            _do_request,
            _extract_task_items,
            _normalize_success,
        )

        method = "GET"
        endpoint_template = "/api/v1/ws/{ws_slug}/tasks"
        config = _config_factory()
        resolved_ws, err = _ws_check(config, ws_slug, method, endpoint_template)
        if err is not None:
            return err

        endpoint = endpoint_template.format(ws_slug=resolved_ws)
        client = _get_client(config)
        params = _compact_params(
            {"project": project, "per_page": 200, "separate_subtasks": True}
        )
        data, err = _do_request(
            client, config, method, endpoint, params=params, ws_slug=resolved_ws
        )
        if err is not None:
            return err

        tasks = _extract_task_items(data)
        now_utc = datetime.now(UTC)

        overdue: list[dict[str, Any]] = []
        unassigned: list[dict[str, Any]] = []
        blocked: list[dict[str, Any]] = []
        stale: list[dict[str, Any]] = []
        in_review: list[dict[str, Any]] = []

        for raw in tasks:
            if not isinstance(raw, dict):
                continue
            ct = _compact_task(raw)

            # Overdue
            dt = _parse_dt(ct.get("end_at") or ct.get("localtz_end_at"))
            if dt is not None and dt < now_utc:
                overdue.append(ct)

            # Unassigned
            if not isinstance(ct.get("performers"), list) or len(ct.get("performers") or []) == 0:
                unassigned.append(ct)

            # Blocked
            col_name = (ct.get("column_name") or ct.get("status_name") or "").casefold()
            if any(
                token in col_name
                for token in ("block", "заблок", "hold", "стоп")
            ):
                blocked.append(ct)

            # In review
            if any(
                token in col_name
                for token in ("review", "qa", "verify", "провер", "ревью", "тест")
            ):
                in_review.append(ct)

            # Stale
            for key in ("updated_at", "localtz_updated_at", "created_at", "localtz_created_at"):
                stale_dt = _parse_dt(raw.get(key))
                if stale_dt is not None and stale_dt <= now_utc - timedelta(days=14):
                    stale.append(ct)
                    break

        payload = {
            "scope": _compact_params({"project": project}),
            "total_scanned": len(tasks),
            "overdue": {
                "count": len(overdue),
                "items": overdue[:10],
            },
            "unassigned": {
                "count": len(unassigned),
                "items": unassigned[:10],
            },
            "blocked": {
                "count": len(blocked),
                "items": blocked[:10],
            },
            "in_review": {
                "count": len(in_review),
                "items": in_review[:10],
            },
            "stale_14d": {
                "count": len(stale),
                "items": stale[:10],
            },
        }
        return _normalize_success(method=method, endpoint=endpoint, data=payload)

    # ── Collect exports ─────────────────────────────────────────────────────

    exported = {
        name: obj
        for name, obj in locals().items()
        if callable(obj) and name.startswith("otask_")
    }
    return exported


# ── standalone helper ────────────────────────────────────────────────────


def _parse_iso_since(text: str) -> datetime | None:
    """Parse ISO-8601 timestamp; return None when the string is not ISO."""
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_human_since(raw: str) -> datetime | None:
    """Parse since as ISO-8601 or shorthand like '2h', '1d', '7d', '2w'."""
    if not raw or not raw.strip():
        return None

    text = raw.strip()
    iso_dt = _parse_iso_since(text)
    if iso_dt is not None:
        return iso_dt

    # Shorthand
    suffixes = {
        "h": "hours",
        "d": "days",
        "w": "weeks",
        "m": "days",  # treat 'm' as 30 days
    }
    text_lower = text.casefold()
    for suffix, unit in suffixes.items():
        if text_lower.endswith(suffix):
            num_str = text_lower[:-1]
            try:
                num = float(num_str)
            except ValueError:
                return None
            if unit == "days" and suffix == "m":
                num *= 30
            elif unit == "weeks":
                num *= 7
                unit = "days"
            kw = {unit: num}
            return datetime.now(UTC) - timedelta(**kw)
    return None
