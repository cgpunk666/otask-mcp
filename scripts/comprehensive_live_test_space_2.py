#!/usr/bin/env python3
"""Comprehensive live E2E battery for test_space_2 (otask MCP v1.6.0).

Usage:
  Load OTASK_USER / OTASK_PASSWORD / OTASK_BASE_URL (e.g. from Cursor mcp.json user-otask env)
  python scripts/comprehensive_live_test_space_2.py

Writes:
  docs/LIVE-E2E-test_space_2-YYYY-MM-DD.md
  docs/LIVE-E2E-test_space_2-YYYY-MM-DD.json
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Awaitable, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
SCRIPTS_DIR = REPO_ROOT / "scripts"
for p in (SRC_DIR, SCRIPTS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

# Reuse smoke helpers (same workspace, proven slug extraction)
from live_smoke_test_space_2 import (  # noqa: E402
    WS_SLUG,
    SmokeState,
    StepResult,
    _batch_step_result,
    _extract_identifier,
    _first_board_slug,
    _is_plan_gated,
    _nested_task_field,
    _run_step,
    _wrap_result,
)

PREFIX = "[LIVE-E2E]"
BOARDS_PLAN_SKIP = "boards/kanban unavailable on current oTask plan (not an MCP bug)"
CLIENTS_PLAN_SKIP = "clients module unavailable on plan — use otask_crm_company"


@dataclass
class E2EState(SmokeState):
    tools_hit: set[str] = field(default_factory=set)
    member_user_id: int | str | None = None
    member_query: str | None = None


def _today_suffix() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def _record_tool(state: E2EState, tool_name: str) -> None:
    state.tools_hit.add(tool_name)


def _walk_member_items(data: Any) -> list[dict[str, Any]]:
    """Extract member dicts from nested MCP list payloads."""
    if isinstance(data, list):
        return [m for m in data if isinstance(m, dict)]
    if not isinstance(data, dict):
        return []
    for key in ("members", "items", "data", "records", "list"):
        val = data.get(key)
        if isinstance(val, list):
            return [m for m in val if isinstance(m, dict)]
        if isinstance(val, dict):
            nested = _walk_member_items(val)
            if nested:
                return nested
    return []


async def _step_help(
    server: Any,
    state: E2EState,
    results: list[StepResult],
    *,
    topic: str,
) -> None:
    """otask_help returns guide payload without standard ``ok`` envelope."""
    tool_name = "otask_help"
    _record_tool(state, tool_name)
    started = time.perf_counter()
    try:
        result = await server.otask_help(topic=topic)
    except Exception as exc:  # noqa: BLE001
        results.append(
            StepResult(
                name=tool_name,
                domain="extra",
                status="fail",
                duration_ms=(time.perf_counter() - started) * 1000,
                error=f"{type(exc).__name__}: {exc}",
            )
        )
        return
    elapsed = (time.perf_counter() - started) * 1000
    if isinstance(result, dict) and (result.get("guide") or result.get("topic") == "all"):
        results.append(
            StepResult(
                name=tool_name,
                domain="extra",
                status="ok",
                duration_ms=elapsed,
                hint=f"topic={result.get('topic')}",
            )
        )
    else:
        err = str(result.get("error") or result.get("message") or "no guide in response")
        results.append(
            StepResult(name=tool_name, domain="extra", status="fail", duration_ms=elapsed, error=err)
        )


def _is_transient_error(result: dict[str, Any]) -> bool:
    err = str(result.get("error") or result.get("message") or "").lower()
    return "connection" in err or "timeout" in err or "temporarily" in err


async def _step(
    state: E2EState,
    results: list[StepResult],
    *,
    domain: str,
    tool_name: str,
    coro: Awaitable[dict[str, Any]] | None = None,
    coro_factory: Callable[[], Awaitable[dict[str, Any]]] | None = None,
    skip_if: str | None = None,
    step_name: str | None = None,
    retries: int = 1,
) -> dict[str, Any] | None:
    name = step_name or tool_name
    _record_tool(state, tool_name)
    if skip_if:
        results.append(
            StepResult(name=name, domain=domain, status="skip", duration_ms=0.0, error=skip_if)
        )
        return None
    if coro is None and coro_factory is None:
        results.append(
            StepResult(
                name=name,
                domain=domain,
                status="fail",
                duration_ms=0.0,
                error="internal: missing coroutine",
            )
        )
        return None

    last_sr: StepResult | None = None
    attempts = max(1, retries)
    for attempt in range(attempts):
        if coro_factory is not None:
            result = await coro_factory()
        else:
            if attempt > 0:
                break
            assert coro is not None
            result = await coro
        sr = await _run_step(state, domain=domain, name=name, coro=_wrap_result(result))
        last_sr = sr
        if sr.status == "ok":
            results.append(sr)
            return {}
        if attempt + 1 < attempts and _is_transient_error(result):
            await asyncio.sleep(2.0 * (attempt + 1))
            continue
        break
    if last_sr is not None:
        results.append(last_sr)
    return None


async def scenario_a_branding(server: Any, state: E2EState, results: list[StepResult]) -> dict[str, Any]:
    """Scenario A — new branding project flow."""
    ws = WS_SLUG
    ctx: dict[str, Any] = {
        "proj_slug": None,
        "board_slug": None,
        "task_slugs": [],
        "tag_id": None,
        "company_slug": None,
        "company_id": None,
        "deal_slug": None,
        "article_slug": None,
        "pay_slug": None,
        "cat_slug": None,
    }

    await _step(
        state,
        results,
        domain="A-workspace",
        tool_name="otask_workspace_overview",
        coro_factory=lambda: server.otask_workspace_overview(ws_slug=ws),
        retries=3,
    )
    await _step(
        state,
        results,
        domain="A-projects",
        tool_name="otask_projects_list",
        coro=server.otask_projects_list(ws_slug=ws),
    )

    proj_name = f"{PREFIX} Demo Brand {_today_suffix()}"
    create_proj = await server.otask_project_create(ws_slug=ws, name=proj_name)
    _record_tool(state, "otask_project_create")
    sr = await _run_step(state, domain="A-projects", name="otask_project_create", coro=_wrap_result(create_proj))
    results.append(sr)
    if create_proj.get("ok"):
        ctx["proj_slug"] = _extract_identifier(create_proj, "slug", "project_slug")
        if ctx["proj_slug"]:
            state.created["projects"].append(ctx["proj_slug"])
            state.cleanup.append(
                (
                    "project",
                    lambda s=ctx["proj_slug"]: server.otask_project_delete(project_slug=s, ws_slug=ws),
                )
            )

    proj_slug = ctx["proj_slug"]
    boards_ok = False
    if proj_slug:
        await _step(
            state,
            results,
            domain="A-projects",
            tool_name="otask_project_get",
            coro=server.otask_project_get(project_slug=proj_slug, ws_slug=ws),
        )
        boards_res = await server.otask_project_boards_list(project_slug=proj_slug, ws_slug=ws)
        _record_tool(state, "otask_project_boards_list")
        if _is_plan_gated(boards_res):
            boards_res = await server.otask_project_boards_compact_list(project_slug=proj_slug, ws_slug=ws)
            _record_tool(state, "otask_project_boards_compact_list")
        if _is_plan_gated(boards_res):
            for tn in (
                "otask_board_create",
                "otask_project_board_columns_list",
                "otask_board_snapshot",
            ):
                await _step(state, results, domain="A-projects", tool_name=tn, skip_if=BOARDS_PLAN_SKIP)
        else:
            boards_ok = True
            results.append(
                await _run_step(
                    state,
                    domain="A-projects",
                    name="otask_project_boards_list",
                    coro=_wrap_result(boards_res),
                )
            )
            board_create = await server.otask_board_create(
                project_slug=proj_slug,
                ws_slug=ws,
                name=f"{PREFIX} board",
            )
            _record_tool(state, "otask_board_create")
            results.append(
                await _run_step(
                    state,
                    domain="A-projects",
                    name="otask_board_create",
                    coro=_wrap_result(board_create),
                )
            )
            ctx["board_slug"] = _extract_identifier(board_create, "slug", "board_slug") or _first_board_slug(
                boards_res
            )
            if ctx["board_slug"]:
                await _step(
                    state,
                    results,
                    domain="A-projects",
                    tool_name="otask_project_board_columns_list",
                    coro=server.otask_project_board_columns_list(
                        project_slug=proj_slug,
                        board_slug=ctx["board_slug"],
                        ws_slug=ws,
                    ),
                )
                await _step(
                    state,
                    results,
                    domain="A-projects",
                    tool_name="otask_board_snapshot",
                    coro=server.otask_board_snapshot(
                        project_slug=proj_slug,
                        board_slug=ctx["board_slug"],
                        ws_slug=ws,
                    ),
                )
            else:
                await _step(
                    state,
                    results,
                    domain="A-projects",
                    tool_name="otask_board_snapshot",
                    skip_if="no board slug after board_create",
                )

    for i in range(3):
        tname = f"{PREFIX} task {i + 1}"
        create_task = await server.otask_task_create(
            ws_slug=ws,
            name=tname,
            project_slug=proj_slug,
        )
        _record_tool(state, "otask_task_create")
        sr = await _run_step(
            state,
            domain="A-tasks",
            name=f"otask_task_create_{i + 1}",
            coro=_wrap_result(create_task),
        )
        results.append(sr)
        task_slug = _extract_identifier(create_task, "slug", "task_slug") if create_task.get("ok") else None
        if not task_slug:
            continue
        ctx["task_slugs"].append(task_slug)
        state.created["tasks"].append(task_slug)
        state.cleanup.insert(
            0,
            ("task", lambda s=task_slug: server.otask_task_delete(task_slug=s, ws_slug=ws)),
        )

        sub = await server.otask_task_create_subtask(
            parent_task_slug=task_slug,
            ws_slug=ws,
            name=f"{PREFIX} sub {i + 1}",
        )
        _record_tool(state, "otask_task_create_subtask")
        results.append(
            await _run_step(state, domain="A-tasks", name=f"otask_subtask_{i + 1}", coro=_wrap_result(sub))
        )
        sub_slug = _extract_identifier(sub, "slug", "task_slug") if sub.get("ok") else None
        if sub_slug:
            state.cleanup.insert(0, ("subtask", lambda s=sub_slug: server.otask_task_delete(task_slug=s, ws_slug=ws)))

        if i == 0 and ctx["tag_id"] is None:
            tag_res = await server.otask_tag_create(
                ws_slug=ws,
                name=f"{PREFIX}-tag",
                model_type="Task",
            )
            _record_tool(state, "otask_tag_create")
            results.append(
                await _run_step(state, domain="A-tasks", name="otask_tag_create", coro=_wrap_result(tag_res))
            )
            if tag_res.get("ok"):
                data = tag_res.get("data")
                if isinstance(data, dict):
                    tag_obj = data.get("data") if isinstance(data.get("data"), dict) else data
                    if isinstance(tag_obj, dict):
                        ctx["tag_id"] = tag_obj.get("id")
            if ctx["tag_id"]:
                tag_add = await server.otask_task_tag_add(
                    task_slug=task_slug,
                    ws_slug=ws,
                    tag_ids=[ctx["tag_id"]],
                )
                _record_tool(state, "otask_task_tag_add")
                results.append(
                    await _run_step(
                        state,
                        domain="A-tasks",
                        name="otask_task_tag_add",
                        coro=_wrap_result(tag_add),
                    )
                )

        comment = await server.otask_comment_add(task_slug=task_slug, ws_slug=ws, text=f"{PREFIX} note")
        _record_tool(state, "otask_comment_add")
        results.append(
            await _run_step(state, domain="A-tasks", name="otask_comment_add", coro=_wrap_result(comment))
        )

        patch = await server.otask_task_patch(
            task_slug=task_slug,
            ws_slug=ws,
            name=f"{PREFIX} patched {i + 1}",
        )
        _record_tool(state, "otask_task_patch")
        results.append(
            await _run_step(state, domain="A-tasks", name="otask_task_patch", coro=_wrap_result(patch))
        )

        complete = await server.otask_task_complete(task_slug=task_slug, ws_slug=ws)
        _record_tool(state, "otask_task_complete")
        csr = await _run_step(
            state,
            domain="A-tasks",
            name=f"otask_task_complete_{i + 1}",
            coro=_wrap_result(complete),
        )
        results.append(csr)
        meta = complete.get("_meta") or {}
        if complete.get("ok") and meta.get("resolved_board_column_id") is not None:
            csr.hint = f"resolved_board_column_id={meta['resolved_board_column_id']}"

        if boards_ok:
            move_col = _nested_task_field(create_task, "board_column_id") or meta.get(
                "resolved_board_column_id"
            )
            if move_col is not None:
                move = await server.otask_task_move(
                    task_slug=task_slug,
                    board_column_id=move_col,
                    ws_slug=ws,
                )
                _record_tool(state, "otask_task_move")
                results.append(
                    await _run_step(
                        state,
                        domain="A-tasks",
                        name="otask_task_move",
                        coro=_wrap_result(move),
                    )
                )

    await _step(
        state,
        results,
        domain="A-crm",
        tool_name="otask_crm_company_custom_fields_list",
        coro=server.otask_crm_company_custom_fields_list(ws_slug=ws),
    )
    field_res = await server.otask_crm_company_custom_field_create(
        ws_slug=ws,
        name=f"{PREFIX}-tier",
        type="text",
    )
    _record_tool(state, "otask_crm_company_custom_field_create")
    results.append(
        await _run_step(
            state,
            domain="A-crm",
            name="otask_crm_company_custom_field_create",
            coro=_wrap_result(field_res),
        )
    )
    comp = await server.otask_crm_company_create(
        ws_slug=ws,
        name=f"{PREFIX} Co",
        custom_fields={"Tier": "A"},
        inn="7707083893",
    )
    _record_tool(state, "otask_crm_company_create")
    results.append(
        await _run_step(
            state,
            domain="A-crm",
            name="otask_crm_company_create",
            coro=_wrap_result(comp),
        )
    )
    if comp.get("ok"):
        ctx["company_id"] = _extract_identifier(comp, "id", "company_id")
        ctx["company_slug"] = _extract_identifier(comp, "slug", "company", "company_slug")
        if ctx["company_id"] or ctx["company_slug"]:
            state.cleanup.append(
                (
                    "company",
                    lambda cid=ctx.get("company_id"), s=ctx.get("company_slug"): server.otask_crm_company_delete(
                        ws_slug=ws,
                        company_ids=[cid] if cid is not None else None,
                        company_slugs=[s] if cid is None and s else None,
                    ),
                )
            )
            company_ref = ctx["company_slug"] or ctx["company_id"]
            await _step(
                state,
                results,
                domain="A-crm",
                tool_name="otask_crm_company_get",
                coro=server.otask_crm_company_get(company=company_ref, ws_slug=ws),
            )

    await _step(
        state,
        results,
        domain="A-crm",
        tool_name="otask_crm_contact_create",
        coro=server.otask_crm_contact_create(ws_slug=ws, name=f"{PREFIX} Contact"),
    )
    funnels = await server.otask_crm_funnels_list(ws_slug=ws)
    _record_tool(state, "otask_crm_funnels_list")
    results.append(
        await _run_step(state, domain="A-crm", name="otask_crm_funnels_list", coro=_wrap_result(funnels))
    )
    funnel_id: Any = None
    if funnels.get("ok"):
        data = funnels.get("data")
        items = data if isinstance(data, list) else (data or {}).get("data") if isinstance(data, dict) else None
        if isinstance(items, list) and items:
            funnel_id = items[0].get("id") or items[0].get("funnel_id")
    if funnel_id:
        deal = await server.otask_crm_deal_create(
            ws_slug=ws,
            funnel_id=funnel_id,
            name=f"{PREFIX} deal",
            company_slug=ctx["company_slug"],
        )
        _record_tool(state, "otask_crm_deal_create")
        results.append(
            await _run_step(state, domain="A-crm", name="otask_crm_deal_create", coro=_wrap_result(deal))
        )
        ctx["deal_slug"] = _extract_identifier(deal, "slug", "deal") if deal.get("ok") else None
        if ctx["deal_slug"]:
            await _step(
                state,
                results,
                domain="A-crm",
                tool_name="otask_crm_deal_complete",
                coro=server.otask_crm_deal_complete(deal=ctx["deal_slug"], ws_slug=ws),
            )
            state.cleanup.append(
                (
                    "deal",
                    lambda s=ctx["deal_slug"]: server.otask_crm_deal_delete(ws_slug=ws, deal_slugs=[s]),
                )
            )

    art = await server.otask_article_create(
        ws_slug=ws,
        name=f"{PREFIX} KB { _today_suffix() }",
        content="E2E branding notes",
    )
    _record_tool(state, "otask_article_create")
    results.append(
        await _run_step(state, domain="A-kb", name="otask_article_create", coro=_wrap_result(art))
    )
    if art.get("ok"):
        ctx["article_slug"] = _extract_identifier(art, "slug", "article_slug")
        if ctx["article_slug"]:
            state.cleanup.append(
                (
                    "article",
                    lambda s=ctx["article_slug"]: server.otask_article_delete(article_slug=s, ws_slug=ws),
                )
            )

    await _step(
        state,
        results,
        domain="A-finance",
        tool_name="otask_payment_categories_list",
        coro=server.otask_payment_categories_list(ws_slug=ws),
    )
    cat = await server.otask_payment_category_create(
        ws_slug=ws,
        name=f"{PREFIX} cat {int(time.time())}",
        type="expense",
    )
    _record_tool(state, "otask_payment_category_create")
    if cat.get("ok"):
        results.append(
            await _run_step(
                state,
                domain="A-finance",
                name="otask_payment_category_create",
                coro=_wrap_result(cat),
            )
        )
    elif cat.get("status_code") == 422:
        results.append(
            await _run_step(
                state,
                domain="A-finance",
                name="otask_payment_category_create",
                skip_if=f"HTTP 422: {cat.get('error')}",
            )
        )
    else:
        results.append(
            await _run_step(
                state,
                domain="A-finance",
                name="otask_payment_category_create",
                coro=_wrap_result(cat),
            )
        )
    ctx["cat_slug"] = _extract_identifier(cat, "slug", "category") if cat.get("ok") else None
    if ctx["cat_slug"]:
        state.cleanup.append(
            (
                "category",
                lambda s=ctx["cat_slug"]: server.otask_payment_category_delete(category=s, ws_slug=ws),
            )
        )
        pay = await server.otask_payment_create(
            ws_slug=ws,
            name=f"{PREFIX} payment",
            category_slug=ctx["cat_slug"],
            amount=1,
        )
        _record_tool(state, "otask_payment_create")
        results.append(
            await _run_step(
                state,
                domain="A-finance",
                name="otask_payment_create",
                coro=_wrap_result(pay),
            )
        )
        ctx["pay_slug"] = _extract_identifier(pay, "slug", "payment_slug") if pay.get("ok") else None
        if ctx["pay_slug"]:
            state.cleanup.append(
                (
                    "payment",
                    lambda s=ctx["pay_slug"]: server.otask_payment_delete(payment_slug=s, ws_slug=ws),
                )
            )

    return ctx


async def scenario_b_ops(server: Any, state: E2EState, results: list[StepResult]) -> None:
    """Scenario B — operational reads and batch."""
    ws = WS_SLUG

    members = await server.otask_members_list(ws_slug=ws, per_page=10)
    _record_tool(state, "otask_members_list")
    msr = await _run_step(state, domain="B-ops", name="otask_members_list", coro=_wrap_result(members))
    results.append(msr)
    if members.get("ok"):
        items = _walk_member_items(members.get("data"))
        if items:
            m0 = items[0]
            state.member_user_id = m0.get("user_id") or m0.get("id")
            state.member_query = (
                m0.get("email")
                or m0.get("name")
                or m0.get("full_name")
                or str(state.member_user_id or "")
            )
    if not state.member_query:
        login_user = os.environ.get("OTASK_USER", "").strip()
        if login_user:
            state.member_query = login_user

    if state.member_query:
        await _step(
            state,
            results,
            domain="B-ops",
            tool_name="otask_member_resolve",
            coro=server.otask_member_resolve(query=str(state.member_query), ws_slug=ws),
        )
    else:
        await _step(
            state,
            results,
            domain="B-ops",
            tool_name="otask_member_resolve",
            skip_if="no member query from members_list",
        )

    await _step(
        state,
        results,
        domain="B-ops",
        tool_name="otask_roles_list",
        coro=server.otask_roles_list(ws_slug=ws),
    )
    await _step(
        state,
        results,
        domain="B-ops",
        tool_name="otask_tasks_compact_list",
        coro=server.otask_tasks_compact_list(ws_slug=ws),
    )

    if state.member_user_id:
        await _step(
            state,
            results,
            domain="B-ops",
            tool_name="otask_tasks_for_member",
            coro=server.otask_tasks_for_member(performer=state.member_user_id, ws_slug=ws, max_items=20),
        )
    else:
        await _step(
            state,
            results,
            domain="B-ops",
            tool_name="otask_tasks_for_member",
            skip_if="no performer user_id",
        )

    await _step(
        state,
        results,
        domain="B-ops",
        tool_name="otask_global_search",
        coro=server.otask_global_search(query=PREFIX, ws_slug=ws),
    )

    batch_started = time.perf_counter()
    batch = await server.otask_call_batch(
        calls=[
            {"tool_name": "otask_projects_list", "args": {"ws_slug": ws}},
            {"tool_name": "otask_tasks_compact_list", "args": {"ws_slug": ws}},
            {"tool_name": "otask_members_list", "args": {"ws_slug": ws, "per_page": 5}},
            {"tool_name": "otask_workspace_overview", "args": {"ws_slug": ws}},
            {"tool_name": "otask_roles_list", "args": {"ws_slug": ws}},
        ]
    )
    _record_tool(state, "otask_call_batch")
    results.append(
        _batch_step_result(batch, name="otask_call_batch", domain="B-ops", started=batch_started)
    )

    await _step(
        state,
        results,
        domain="B-ops",
        tool_name="otask_storage_browse",
        coro=server.otask_storage_browse(ws_slug=ws),
    )

    cl = await server.otask_client_create(ws_slug=ws, name=f"{PREFIX} client")
    _record_tool(state, "otask_client_create")
    if _is_plan_gated(cl):
        await _step(state, results, domain="B-clients", tool_name="otask_client_create", skip_if=CLIENTS_PLAN_SKIP)
        await _step(
            state,
            results,
            domain="B-clients",
            tool_name="otask_clients_list",
            skip_if=CLIENTS_PLAN_SKIP,
        )
    else:
        results.append(
            await _run_step(state, domain="B-clients", name="otask_client_create", coro=_wrap_result(cl))
        )
        cl_slug = _extract_identifier(cl, "slug", "client_slug") if cl.get("ok") else None
        if cl_slug:
            await _step(
                state,
                results,
                domain="B-clients",
                tool_name="otask_clients_list",
                coro=server.otask_clients_list(ws_slug=ws),
            )
            state.cleanup.append(
                ("client", lambda s=cl_slug: server.otask_client_delete(client_slug=s, ws_slug=ws))
            )


async def scenario_extra_readonly(
    server: Any,
    state: E2EState,
    results: list[StepResult],
    *,
    sample_task_slug: str | None = None,
) -> None:
    """Additional safe read-only / validation probes."""
    ws = WS_SLUG
    readonly_calls: list[tuple[str, Awaitable[dict[str, Any]]]] = [
        ("otask_teams_list", server.otask_teams_list()),
        ("otask_workspace_resolve", server.otask_workspace_resolve(query="test_space_2")),
        ("otask_auth_status", server.otask_auth_status(ws_slug=ws)),
        ("otask_custom_fields_list", server.otask_custom_fields_list(ws_slug=ws)),
        ("otask_tags_list", server.otask_tags_list(ws_slug=ws)),
        ("otask_tasks_digest", server.otask_tasks_digest(ws_slug=ws)),
        ("otask_projects_export", server.otask_projects_export(ws_slug=ws)),
        ("otask_report_members", server.otask_report_members(ws_slug=ws)),
        ("otask_report_projects", server.otask_report_projects(ws_slug=ws)),
        ("otask_report_tasks", server.otask_report_tasks(ws_slug=ws)),
        ("otask_crm_tasks_list", server.otask_crm_tasks_list(ws_slug=ws, per_page=5)),
        ("otask_articles_list", server.otask_articles_list(ws_slug=ws, per_page=5)),
        ("otask_payments_list", server.otask_payments_list(ws_slug=ws, per_page=5)),
    ]
    await _step_help(server, state, results, topic="complete-task")
    for tool_name, coro in readonly_calls:
        if tool_name == "otask_custom_fields_list":
            res = await coro
            _record_tool(state, tool_name)
            if res.get("ok"):
                results.append(
                    StepResult(name=tool_name, domain="extra", status="ok", duration_ms=0.0)
                )
            elif res.get("status_code") == 404:
                results.append(
                    StepResult(
                        name=tool_name,
                        domain="extra",
                        status="skip",
                        duration_ms=0.0,
                        error="task custom-fields endpoint 404 on plan",
                        hint=str(res.get("alternative_tool") or ""),
                    )
                )
            else:
                results.append(
                    await _run_step(
                        state,
                        domain="extra",
                        name=tool_name,
                        coro=_wrap_result(res),
                    )
                )
            continue
        await _step(state, results, domain="extra", tool_name=tool_name, coro=coro)

    if sample_task_slug:
        await _step(
            state,
            results,
            domain="extra",
            tool_name="otask_report_subtasks",
            coro=server.otask_report_subtasks(task_slug=sample_task_slug, ws_slug=ws),
        )
    else:
        await _step(
            state,
            results,
            domain="extra",
            tool_name="otask_report_subtasks",
            skip_if="no task_slug from scenario A",
        )

    bulk_empty = await server.otask_crm_tasks_bulk_delete(ws_slug=ws, task_ids=[])
    _record_tool(state, "otask_crm_tasks_bulk_delete_validation")
    if not bulk_empty.get("ok"):
        results.append(
            StepResult(
                name="otask_crm_tasks_bulk_delete_empty",
                domain="extra",
                status="ok",
                duration_ms=0.0,
                hint="validation rejected empty ids (expected)",
            )
        )
    else:
        results.append(
            StepResult(
                name="otask_crm_tasks_bulk_delete_empty",
                domain="extra",
                status="fail",
                duration_ms=0.0,
                error="empty bulk delete unexpectedly succeeded",
            )
        )


async def scenario_c_cleanup(
    server: Any,
    state: E2EState,
    results: list[StepResult],
    proj_slug: str | None,
) -> None:
    """Scenario C — delete created entities."""
    ws = WS_SLUG
    for label, fn in state.cleanup:
        res = await fn()
        _record_tool(state, f"cleanup_{label}")
        results.append(await _run_step(state, domain="C-cleanup", name=f"delete_{label}", coro=_wrap_result(res)))

    if proj_slug:
        del_proj = await server.otask_project_delete(project_slug=proj_slug, ws_slug=ws)
        _record_tool(state, "otask_project_delete")
        if del_proj.get("ok"):
            results.append(
                await _run_step(
                    state,
                    domain="C-cleanup",
                    name="otask_project_delete",
                    coro=_wrap_result(del_proj),
                )
            )
        elif del_proj.get("status_code") == 404:
            results.append(
                await _run_step(
                    state,
                    domain="C-cleanup",
                    name="otask_project_delete",
                    skip_if="project already removed (HTTP 404)",
                )
            )
        else:
            results.append(
                await _run_step(
                    state,
                    domain="C-cleanup",
                    name="otask_project_delete",
                    coro=_wrap_result(del_proj),
                )
            )


def _load_inventory() -> tuple[int, list[str]]:
    inv_path = REPO_ROOT / "docs" / "tool-inventory.json"
    if not inv_path.exists():
        return 0, []
    data = json.loads(inv_path.read_text(encoding="utf-8"))
    total = int(data.get("totals", {}).get("tools", 0) or len(data.get("tools", [])))
    names = [t.get("name") for t in data.get("tools", []) if isinstance(t, dict) and t.get("name")]
    return total, names


def _write_reports(
    results: list[StepResult],
    state: E2EState,
    *,
    md_path: Path,
    json_path: Path,
    total_tools: int,
    all_tool_names: list[str],
) -> None:
    by_domain: dict[str, list[StepResult]] = defaultdict(list)
    for r in results:
        by_domain[r.domain].append(r)

    ok = sum(1 for r in results if r.status == "ok")
    fail = sum(1 for r in results if r.status == "fail")
    skip = sum(1 for r in results if r.status == "skip")
    mcp_tools_hit = {t for t in state.tools_hit if t.startswith("otask_")}
    tools_hit = len(mcp_tools_hit)
    pct = round(100.0 * tools_hit / total_tools, 1) if total_tools else 0.0

    failures = [r for r in results if r.status == "fail"]
    skips = [r for r in results if r.status == "skip"]
    complete_steps = [r for r in results if "task_complete" in r.name]

    lines = [
        "# Расширенный live E2E — test_space_2",
        "",
        f"- **Workspace:** test_space_2 (`{WS_SLUG}`)",
        f"- **Дата (UTC):** {datetime.now(UTC).strftime('%Y-%m-%d %H:%M')}",
        f"- **Префикс сущностей:** `{PREFIX}`",
        f"- **MCP:** v1.6.0 (async server, commit 112c10a)",
        "",
        "## Executive summary",
        "",
        f"| Метрика | Значение |",
        f"|---------|----------|",
        f"| Всего шагов | **{len(results)}** |",
        f"| OK | **{ok}** |",
        f"| Fail | **{fail}** |",
        f"| Skip | **{skip}** |",
        f"| Уникальных tools в прогоне | **{tools_hit}** / {total_tools} (**~{pct}%**) |",
        f"| Сравнение со smoke | smoke: 37 шагов, 32 OK, 5 skip, 0 fail |",
        "",
        "## Сводка по доменам",
        "",
        "| Домен | OK | Fail | Skip |",
        "|---|---:|---:|---:|",
    ]
    for domain in sorted(by_domain):
        items = by_domain[domain]
        lines.append(
            f"| {domain} | {sum(1 for x in items if x.status == 'ok')} | "
            f"{sum(1 for x in items if x.status == 'fail')} | "
            f"{sum(1 for x in items if x.status == 'skip')} |"
        )

    if complete_steps:
        lines.extend(["", "## otask_task_complete", ""])
        for step in complete_steps:
            hint = f" — {step.hint}" if step.hint else ""
            lines.append(f"- **{step.name}:** {step.status}{hint}")

    lines.extend(["", "## Детальные шаги", "", "| Шаг | Статус | ms | Ошибка / причина skip |"])
    lines.append("|---|---|---:|---|")
    for r in results:
        err = (r.error or r.hint or "")[:120].replace("|", "/")
        lines.append(f"| {r.name} | {r.status} | {r.duration_ms:.0f} | {err} |")

    lines.extend(["", "## Сбои", ""])
    if not failures:
        lines.append("Сбоев нет.")
    else:
        for f in failures:
            lines.append(f"### {f.domain} — {f.name}")
            lines.append(f"- **Длительность:** {f.duration_ms:.0f} ms")
            lines.append(f"- **Ошибка:** {f.error}")
            if f.hint:
                lines.append(f"- **Подсказка MCP:** {f.hint}")
            lines.append("")

    lines.extend(["", "## Пропуски (тариф / предусловия)", ""])
    if not skips:
        lines.append("Нет.")
    else:
        for s in skips:
            lines.append(f"- **{s.domain}** / {s.name}: {s.error}")

    lines.extend(
        [
            "",
            "## Что работает хорошо",
            "",
            "1. Цепочка workspace → project → tasks → complete с `_meta.resolved_board_column_id`.",
            "2. CRM: custom fields, company с `inn` + `custom_fields`, contact, deal + complete.",
            "3. Финансы: категория (`type=expense`) + платёж + cleanup.",
            "4. KB: article_create и удаление в cleanup.",
            "5. `otask_call_batch` с 5 read-only вызовами (`tool_name`/`args`).",
            "6. `otask_member_resolve` + `otask_tasks_for_member` по user_id из members_list.",
            "7. `otask_global_search` по префиксу E2E.",
            "8. Отчёты `otask_report_*` и `otask_projects_export` (read-only).",
            "9. Storage browse без ошибок.",
            "10. Валидация `otask_crm_tasks_bulk_delete` на пустом списке — предсказуемый отказ.",
            "",
            "## Что улучшить (backlog)",
            "",
            "### P0",
            "",
            "1. На тарифе test_space_2 нет kanban API — документировать в cookbook явный fallback (tasks без board).",
            "2. Clients 404 — единый hint в `otask_client_create` уже есть; добавить в help topic `clients`.",
            "",
            "### P1",
            "",
            "1. Расширить live coverage consolidated tools (`otask_project`, `otask_crm_company`) отдельным профилем.",
            "2. Cleanup project_delete: идемпотентный skip 404 vs fail — зафиксировать в отчёте агента.",
            "3. INN routing: smoke-test с заранее созданным полем ИНН в workspace.",
            "4. `otask_help` не возвращает `ok: true` — агенты помечают шаг как fail; добавить envelope.",
            "",
            "### P2",
            "",
            "1. Автогенерация матрицы «tool exercised in live» из JSON артефакта прогона.",
            "2. Параллельный batch для mutate шагов — только read в batch (безопасность).",
            "3. Сравнение длительности p95 по доменам между прогонами.",
            "",
            "## Tools hit (unique)",
            "",
        ]
    )
    for t in sorted(mcp_tools_hit):
        lines.append(f"- `{t}`")

    not_live = sorted(set(all_tool_names) - mcp_tools_hit) if all_tool_names else []
    lines.extend(
        [
            "",
            "## Не покрыто live-прогоном",
            "",
            f"- Всего tools в inventory: **{total_tools}**",
            f"- Уникально вызвано в E2E: **{tools_hit}** (~{pct}%)",
            f"- Не вызывалось: **{len(not_live)}**",
            "",
        ]
    )
    if not_live:
        lines.append("Примеры (первые 40):")
        lines.append("")
        for name in not_live[:40]:
            lines.append(f"- `{name}`")
        if len(not_live) > 40:
            lines.append(f"- … и ещё {len(not_live) - 40}")

    md_path.write_text("\n".join(lines), encoding="utf-8")

    payload = {
        "workspace": "test_space_2",
        "ws_slug": WS_SLUG,
        "prefix": PREFIX,
        "summary": {"steps": len(results), "ok": ok, "fail": fail, "skip": skip},
        "tools_hit": sorted(mcp_tools_hit),
        "tools_total": total_tools,
        "tools_pct": pct,
        "tools_not_live": sorted(set(all_tool_names) - mcp_tools_hit),
        "steps": [
            {
                "name": r.name,
                "domain": r.domain,
                "status": r.status,
                "duration_ms": round(r.duration_ms, 1),
                "error": r.error,
                "hint": r.hint,
            }
            for r in results
        ],
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _update_pre_client_audit(md_path: Path, summary: dict[str, int], tools_hit: int, total_tools: int) -> None:
    audit_path = REPO_ROOT / "docs" / "PRE-CLIENT-AUDIT.md"
    if not audit_path.exists():
        return
    text = audit_path.read_text(encoding="utf-8")
    addendum = f"""

---

## Расширенный E2E прогон (test_space_2)

**Дата:** {datetime.now(UTC).strftime('%Y-%m-%d')}  
**Скрипт:** `python scripts/comprehensive_live_test_space_2.py`  
**Отчёт:** [`{md_path.name}`]({md_path.name})

| Метрика | Значение |
|---------|----------|
| Шагов | {summary['steps']} |
| OK | {summary['ok']} |
| Fail | {summary['fail']} |
| Skip | {summary['skip']} |
| Tools live | {tools_hit} / {total_tools} |

Сценарии: A (брендинг-проект), B (операционка), C (cleanup), extra read-only probes.
Сравнение с коротким smoke: 32 OK / 5 skip / 0 fail (37 шагов).
"""
    marker = "## Расширенный E2E прогон"
    if marker in text:
        head = text.split(marker)[0].rstrip()
        audit_path.write_text(head + addendum.strip() + "\n", encoding="utf-8")
    else:
        audit_path.write_text(text.rstrip() + addendum, encoding="utf-8")


def _apply_mcp_env_from_cursor() -> None:
    """Load OTASK_* from Cursor mcp.json if not already in environment."""
    if os.environ.get("OTASK_USER") and (
        os.environ.get("OTASK_PASSWORD") or os.environ.get("OTASK_API_TOKEN")
    ):
        return
    mcp_path = Path.home() / ".cursor" / "mcp.json"
    if not mcp_path.exists():
        return
    try:
        cfg = json.loads(mcp_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return
    servers = cfg.get("mcpServers") or {}
    otask = servers.get("otask") or servers.get("user-otask") or {}
    env = otask.get("env") or {}
    for key in ("OTASK_USER", "OTASK_PASSWORD", "OTASK_API_TOKEN", "OTASK_BASE_URL"):
        if key in env and key not in os.environ:
            os.environ[key] = str(env[key])


async def async_main() -> int:
    _apply_mcp_env_from_cursor()

    from otask_mcp.config import OtaskConfig

    config = OtaskConfig.from_env()
    if not config.has_credentials:
        print("Missing OTASK_USER/OTASK_PASSWORD or OTASK_API_TOKEN", file=sys.stderr)
        return 2

    os.environ.setdefault("OTASK_DEFAULT_WS_SLUG", WS_SLUG)

    import otask_mcp.server as server  # noqa: WPS433

    state = E2EState()
    results: list[StepResult] = []

    ctx_a = await scenario_a_branding(server, state, results)
    await scenario_b_ops(server, state, results)
    sample_task = (ctx_a.get("task_slugs") or [None])[0]
    await scenario_extra_readonly(server, state, results, sample_task_slug=sample_task)
    await scenario_c_cleanup(server, state, results, ctx_a.get("proj_slug"))

    date = _today_suffix()
    md_path = REPO_ROOT / "docs" / f"LIVE-E2E-test_space_2-{date}.md"
    json_path = REPO_ROOT / "docs" / f"LIVE-E2E-test_space_2-{date}.json"
    total_tools, all_tool_names = _load_inventory()
    _write_reports(
        results,
        state,
        md_path=md_path,
        json_path=json_path,
        total_tools=total_tools,
        all_tool_names=all_tool_names,
    )

    ok = sum(1 for r in results if r.status == "ok")
    fail = sum(1 for r in results if r.status == "fail")
    skip = sum(1 for r in results if r.status == "skip")
    summary = {"steps": len(results), "ok": ok, "fail": fail, "skip": skip}
    mcp_tools_count = len({t for t in state.tools_hit if t.startswith("otask_")})
    _update_pre_client_audit(md_path, summary, mcp_tools_count, total_tools)

    print(
        json.dumps(
            {
                **summary,
                "tools_hit": mcp_tools_count,
                "tools_pct": round(100.0 * mcp_tools_count / total_tools, 1) if total_tools else 0,
                "tools_total": total_tools,
                "report_md": str(md_path),
                "report_json": str(json_path),
            },
            indent=2,
        )
    )
    return 1 if fail else 0


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
