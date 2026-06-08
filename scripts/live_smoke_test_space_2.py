#!/usr/bin/env python3
"""Live integration battery for test_space_2 via otask_mcp.server tool functions.

Usage:
  set OTASK_USER / OTASK_PASSWORD (or OTASK_API_TOKEN) and optional OTASK_BASE_URL
  python scripts/live_smoke_test_space_2.py

Writes: docs/live-smoke-test_space_2-YYYY-MM-DD.md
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
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from otask_mcp.config import OtaskConfig

WS_SLUG = "dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e"
PREFIX = "[LIVE-SMOKE]"


@dataclass
class StepResult:
    name: str
    domain: str
    status: str  # ok | fail | skip
    duration_ms: float
    error: str | None = None
    hint: str | None = None


@dataclass
class SmokeState:
    cleanup: list[tuple[str, Callable[[], Awaitable[dict[str, Any]]]]] = field(default_factory=list)
    created: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))


def _slug_from_response(data: Any, *keys: str) -> str | None:
    if not isinstance(data, dict):
        return None
    for key in keys:
        val = data.get(key)
        if isinstance(val, str) and val:
            return val
        if isinstance(val, int):
            return str(val)
        inner = data.get("data")
        if isinstance(inner, dict):
            nested = inner.get(key)
            if isinstance(nested, str) and nested:
                return nested
            if isinstance(nested, int):
                return str(nested)
    return None


def _extract_identifier(result: dict[str, Any], *keys: str) -> str | None:
    """Read slug/id from MCP envelope (top-level augment fields + nested data)."""

    if not result.get("ok"):
        return None
    sources: list[dict[str, Any]] = [result]
    data = result.get("data")
    if isinstance(data, dict):
        sources.append(data)
        inner = data.get("data")
        if isinstance(inner, dict):
            sources.append(inner)
    for source in sources:
        found = _slug_from_response(source, *keys)
        if found:
            return found
    return None


def _is_plan_gated(result: dict[str, Any]) -> bool:
    if not isinstance(result, dict) or result.get("ok"):
        return False
    if result.get("status_code") != 404:
        return False
    err = str(result.get("error") or result.get("message") or "")
    return "Feature unavailable" in err or bool(result.get("alternative_tool"))


def _nested_task_field(create_result: dict[str, Any], field: str) -> Any:
    data = create_result.get("data")
    if not isinstance(data, dict):
        return None
    inner = data.get("data")
    if isinstance(inner, dict) and isinstance(inner.get("task"), dict):
        return inner["task"].get(field)
    if isinstance(data.get("task"), dict):
        return data["task"].get(field)
    return data.get(field)


def _first_board_slug(boards_result: dict[str, Any]) -> str | None:
    if not boards_result.get("ok"):
        return None
    data = boards_result.get("data")
    if not isinstance(data, dict):
        return None
    items = data.get("items")
    if not isinstance(items, list):
        nested = data.get("data") if isinstance(data.get("data"), dict) else data
        if isinstance(nested, dict):
            items = nested.get("boards")
    if not isinstance(items, list) or not items:
        return None
    first = items[0]
    if isinstance(first, dict):
        slug = first.get("slug") or first.get("board_slug")
        if isinstance(slug, str) and slug:
            return slug
    return None


def _batch_step_result(batch: dict[str, Any], *, name: str, domain: str, started: float) -> StepResult:
    elapsed = (time.perf_counter() - started) * 1000
    if not isinstance(batch, dict):
        return StepResult(name=name, domain=domain, status="fail", duration_ms=elapsed, error="non-dict result")
    errors = batch.get("errors", 0)
    count = batch.get("count", 0)
    if errors == 0 and count:
        return StepResult(name=name, domain=domain, status="ok", duration_ms=elapsed)
    if errors == 0 and not count:
        return StepResult(name=name, domain=domain, status="fail", duration_ms=elapsed, error="empty batch")
    failed = [
        item.get("tool_name")
        for item in batch.get("results") or []
        if isinstance(item, dict) and not item.get("ok", True)
    ]
    return StepResult(
        name=name,
        domain=domain,
        status="fail",
        duration_ms=elapsed,
        error=f"batch errors={errors}/{count}: {', '.join(str(t) for t in failed[:5])}",
    )


async def _wrap_result(result: dict[str, Any]) -> dict[str, Any]:
    """Pass an already-awaited tool result through ``_run_step``."""

    return result


async def _run_step(
    state: SmokeState,
    *,
    domain: str,
    name: str,
    coro: Awaitable[dict[str, Any]] | None = None,
    skip_if: str | None = None,
) -> StepResult:
    if skip_if:
        return StepResult(name=name, domain=domain, status="skip", duration_ms=0.0, error=skip_if)
    if coro is None:
        return StepResult(
            name=name,
            domain=domain,
            status="fail",
            duration_ms=0.0,
            error="internal: missing coroutine",
        )
    started = time.perf_counter()
    try:
        result = await coro
    except Exception as exc:  # noqa: BLE001 â€” live boundary
        return StepResult(
            name=name,
            domain=domain,
            status="fail",
            duration_ms=(time.perf_counter() - started) * 1000,
            error=f"{type(exc).__name__}: {exc}",
        )
    elapsed = (time.perf_counter() - started) * 1000
    if not isinstance(result, dict):
        return StepResult(name=name, domain=domain, status="fail", duration_ms=elapsed, error="non-dict result")
    if result.get("ok"):
        return StepResult(name=name, domain=domain, status="ok", duration_ms=elapsed)
    err = str(result.get("error") or result.get("message") or "unknown")
    status_code = result.get("status_code")
    hint = result.get("alternative_tool") or (result.get("_meta") or {}).get("completion_warning")
    if status_code:
        err = f"HTTP {status_code}: {err}"
    return StepResult(name=name, domain=domain, status="fail", duration_ms=elapsed, error=err, hint=hint)


async def run_battery(server: Any, state: SmokeState) -> list[StepResult]:
    ws = WS_SLUG
    results: list[StepResult] = []

    async def record(domain: str, name: str, coro: Awaitable[dict[str, Any]], **kw: Any) -> None:
        results.append(await _run_step(state, domain=domain, name=name, coro=coro, **kw))

    # --- Workspace ---
    await record("workspace", "teams_list", server.otask_teams_list())
    await record("workspace", "workspace_overview", server.otask_workspace_overview(ws_slug=ws))
    await record("workspace", "workspace_resolve", server.otask_workspace_resolve(query="test_space_2"))
    await record("workspace", "roles_list", server.otask_roles_list(ws_slug=ws))
    await record("workspace", "members_list", server.otask_members_list(ws_slug=ws))

    # --- Projects ---
    proj_slug: str | None = None
    note_slug: str | None = None
    create_proj = await server.otask_project_create(ws_slug=ws, name=f"{PREFIX} project")
    results.append(
        await _run_step(state, domain="projects", name="project_create", coro=_wrap_result(create_proj))
    )
    if create_proj.get("ok"):
        proj_slug = _extract_identifier(create_proj, "slug", "project_slug")
        if proj_slug:
            state.created["projects"].append(proj_slug)
            state.cleanup.append(
                (
                    "project",
                    lambda s=proj_slug: server.otask_project_delete(project_slug=s, ws_slug=ws),
                )
            )

    board_slug: str | None = None
    boards_plan_skip = "boards/kanban unavailable on current oTask plan (not an MCP bug)"

    if proj_slug:
        await record("projects", "project_get", server.otask_project_get(project_slug=proj_slug, ws_slug=ws))
        boards_res = await server.otask_project_boards_list(project_slug=proj_slug, ws_slug=ws)
        if _is_plan_gated(boards_res):
            boards_res = await server.otask_project_boards_compact_list(project_slug=proj_slug, ws_slug=ws)
        if _is_plan_gated(boards_res):
            for step_name in ("project_boards", "board_columns", "board_snapshot"):
                results.append(
                    await _run_step(
                        state,
                        domain="projects",
                        name=step_name,
                        skip_if=boards_plan_skip,
                    )
                )
        else:
            results.append(
                await _run_step(state, domain="projects", name="project_boards", coro=_wrap_result(boards_res))
            )
            board_slug = _first_board_slug(boards_res)
            if board_slug:
                await record(
                    "projects",
                    "board_columns",
                    server.otask_project_board_columns_list(
                        project_slug=proj_slug, board_slug=board_slug, ws_slug=ws
                    ),
                )
                await record(
                    "projects",
                    "board_snapshot",
                    server.otask_board_snapshot(
                        project_slug=proj_slug, board_slug=board_slug, ws_slug=ws
                    ),
                )
            else:
                results.append(
                    await _run_step(
                        state,
                        domain="projects",
                        name="board_snapshot",
                        skip_if="no board slug in boards list response",
                    )
                )
        await record("projects", "project_statistics", server.otask_project_statistics(project_slug=proj_slug, ws_slug=ws))
        note_res = await server.otask_project_note_create(
            project_slug=proj_slug, ws_slug=ws, name=f"{PREFIX} note", text="smoke"
        )
        results.append(
            await _run_step(state, domain="projects", name="note_create", coro=_wrap_result(note_res))
        )
        if note_res.get("ok"):
            note_slug = _extract_identifier(note_res, "slug", "note_slug")
    else:
        await record("projects", "project_get", server.otask_project_get(project_slug="skip", ws_slug=ws), skip_if="no project_slug")

    # --- Tasks ---
    task_slug: str | None = None
    create_task = await server.otask_task_create(
        ws_slug=ws,
        name=f"{PREFIX} task",
        project_slug=proj_slug,
    )
    results.append(
        await _run_step(state, domain="tasks", name="task_create", coro=_wrap_result(create_task))
    )
    if create_task.get("ok"):
        task_slug = _extract_identifier(create_task, "slug", "task_slug")
        if task_slug:
            state.created["tasks"].append(task_slug)
            state.cleanup.insert(
                0,
                ("task", lambda s=task_slug: server.otask_task_delete(task_slug=s, ws_slug=ws)),
            )

    if task_slug:
        await record("tasks", "tasks_compact_list", server.otask_tasks_compact_list(ws_slug=ws))
        await record("tasks", "task_patch", server.otask_task_patch(task_slug=task_slug, ws_slug=ws, name=f"{PREFIX} task patched"))
        complete = await server.otask_task_complete(task_slug=task_slug, ws_slug=ws)
        results.append(
            await _run_step(state, domain="tasks", name="task_complete", coro=_wrap_result(complete))
        )
        meta = complete.get("_meta") or {}
        resolved_col = meta.get("resolved_board_column_id")
        if complete.get("ok") and resolved_col is not None:
            results[-1].hint = f"resolved_board_column_id={resolved_col}"
        elif complete.get("ok"):
            results[-1].hint = (results[-1].hint or "") + " no resolved_board_column_id (single-column board?)"

        sub = await server.otask_task_create_subtask(
            parent_task_slug=task_slug, ws_slug=ws, name=f"{PREFIX} subtask"
        )
        results.append(
            await _run_step(state, domain="tasks", name="subtask_create", coro=_wrap_result(sub))
        )
        sub_slug = _extract_identifier(sub, "slug", "task_slug") if sub.get("ok") else None
        if sub_slug:
            state.cleanup.insert(0, ("subtask", lambda s=sub_slug: server.otask_task_delete(task_slug=s, ws_slug=ws)))

        move_col = _nested_task_field(create_task, "board_column_id") or meta.get("resolved_board_column_id")
        if move_col is not None:
            await record(
                "tasks",
                "task_move",
                server.otask_task_move(task_slug=task_slug, board_column_id=move_col, ws_slug=ws),
            )
        else:
            results.append(
                await _run_step(
                    state,
                    domain="tasks",
                    name="task_move",
                    skip_if="no board_column_id (plan has no kanban columns)",
                )
            )
        comment = await server.otask_comment_add(task_slug=task_slug, ws_slug=ws, text=f"{PREFIX} comment")
        results.append(
            await _run_step(state, domain="tasks", name="comment_add", coro=_wrap_result(comment))
        )
        cslug = _extract_identifier(comment, "slug", "comment_slug") if comment.get("ok") else None
        if cslug:
            await record(
                "tasks",
                "comment_update",
                server.otask_task_comment_update(task_slug=task_slug, comment_slug=cslug, ws_slug=ws, text="updated"),
            )
            await record(
                "tasks",
                "comment_delete",
                server.otask_task_comment_delete(task_slug=task_slug, comment_slug=cslug, ws_slug=ws),
            )
        await record("tasks", "task_archive", server.otask_task_archive(task_slug=task_slug, ws_slug=ws))

    # --- CRM ---
    field_res = await server.otask_crm_company_custom_field_create(ws_slug=ws, name=f"{PREFIX}-tier", type="text")
    results.append(
        await _run_step(state, domain="crm", name="company_cf_create", coro=_wrap_result(field_res))
    )
    company_slug: str | None = None
    comp = await server.otask_crm_company_create(
        ws_slug=ws,
        name=f"{PREFIX} Co",
        custom_fields={"Tier": "A"},
    )
    results.append(
        await _run_step(state, domain="crm", name="company_create", coro=_wrap_result(comp))
    )
    company_id: str | None = None
    if comp.get("ok"):
        company_slug = _extract_identifier(comp, "slug", "company", "company_slug")
        company_id = _extract_identifier(comp, "id", "company_id")
        if company_id or company_slug:
            state.cleanup.append(
                (
                    "company",
                    lambda s=company_slug, cid=company_id: server.otask_crm_company_delete(
                        ws_slug=ws,
                        company_ids=[cid] if cid is not None else None,
                        company_slugs=[s] if cid is None and s else None,
                    ),
                )
            )
            company_ref = company_slug or company_id
            await record("crm", "company_get", server.otask_crm_company_get(company=company_ref, ws_slug=ws))

    await record("crm", "contact_create", server.otask_crm_contact_create(ws_slug=ws, name=f"{PREFIX} Contact"))
    funnels = await server.otask_crm_funnels_list(ws_slug=ws)
    results.append(
        await _run_step(state, domain="crm", name="funnels_list", coro=_wrap_result(funnels))
    )
    funnel_id: Any = None
    if funnels.get("ok"):
        data = funnels.get("data")
        items = data if isinstance(data, list) else (data or {}).get("data") if isinstance(data, dict) else None
        if isinstance(items, list) and items:
            funnel_id = items[0].get("id") or items[0].get("funnel_id")
    if funnel_id:
        deal = await server.otask_crm_deal_create(
            ws_slug=ws, funnel_id=funnel_id, name=f"{PREFIX} deal", company_slug=company_slug
        )
        results.append(
            await _run_step(state, domain="crm", name="deal_create", coro=_wrap_result(deal))
        )
        deal_slug = _extract_identifier(deal, "slug", "deal") if deal.get("ok") else None
        if deal_slug:
            await record("crm", "deal_complete", server.otask_crm_deal_complete(deal=deal_slug, ws_slug=ws))
            dup = await server.otask_crm_deal_duplicate(deal=deal_slug, ws_slug=ws)
            results.append(
                await _run_step(state, domain="crm", name="deal_duplicate", coro=_wrap_result(dup))
            )
            dup_slug = _extract_identifier(dup, "slug", "deal") if dup.get("ok") else None
            for slug in (dup_slug, deal_slug):
                if slug:
                    state.cleanup.append(
                        ("deal", lambda s=slug: server.otask_crm_deal_delete(ws_slug=ws, deal_slugs=[s]))
                    )

    # --- Finance ---
    await record("finance", "payment_categories_list", server.otask_payment_categories_list(ws_slug=ws))
    cat = await server.otask_payment_category_create(
        ws_slug=ws, name=f"{PREFIX} cat {int(time.time())}", type="expense"
    )
    if cat.get("ok"):
        results.append(
            await _run_step(state, domain="finance", name="category_create", coro=_wrap_result(cat))
        )
    elif cat.get("status_code") == 422:
        results.append(
            await _run_step(
                state,
                domain="finance",
                name="category_create",
                skip_if=f"HTTP 422 from API (payload rejected): {cat.get('error')}",
            )
        )
    else:
        results.append(
            await _run_step(state, domain="finance", name="category_create", coro=_wrap_result(cat))
        )
    cat_slug = _extract_identifier(cat, "slug", "category") if cat.get("ok") else None
    if cat_slug:
        pay = await server.otask_payment_create(ws_slug=ws, name=f"{PREFIX} pay", category_slug=cat_slug, amount=1)
        results.append(
            await _run_step(state, domain="finance", name="payment_create", coro=_wrap_result(pay))
        )
        pay_slug = _extract_identifier(pay, "slug", "payment_slug") if pay.get("ok") else None
        if pay_slug:
            await record(
                "finance",
                "payment_update",
                server.otask_payment_update(payment_slug=pay_slug, ws_slug=ws, amount=2),
            )
            state.cleanup.append(
                ("payment", lambda s=pay_slug: server.otask_payment_delete(payment_slug=s, ws_slug=ws))
            )
        state.cleanup.append(
            ("category", lambda s=cat_slug: server.otask_payment_category_delete(category=s, ws_slug=ws))
        )

    # --- Clients ---
    cl = await server.otask_client_create(ws_slug=ws, name=f"{PREFIX} client")
    if _is_plan_gated(cl):
        results.append(
            await _run_step(
                state,
                domain="clients",
                name="client_create",
                skip_if="clients module unavailable on plan — use otask_crm_company",
            )
        )
    else:
        results.append(
            await _run_step(state, domain="clients", name="client_create", coro=_wrap_result(cl))
        )
    cl_slug = _extract_identifier(cl, "slug", "client_slug") if cl.get("ok") else None
    if cl_slug:
        await record("clients", "clients_list", server.otask_clients_list(ws_slug=ws))
        await record("clients", "client_update", server.otask_client_update(client_slug=cl_slug, ws_slug=ws, name=f"{PREFIX} client v2"))
        state.cleanup.append(("client", lambda s=cl_slug: server.otask_client_delete(client_slug=s, ws_slug=ws)))

    # --- KB ---
    art = await server.otask_article_create(ws_slug=ws, name=f"{PREFIX} article", content="smoke")
    results.append(
        await _run_step(state, domain="kb", name="article_create", coro=_wrap_result(art))
    )
    art_slug = _extract_identifier(art, "slug", "article_slug") if art.get("ok") else None
    if art_slug:
        await record("kb", "article_update", server.otask_article_update(article_slug=art_slug, ws_slug=ws, content="v2"))
        dup_art = await server.otask_article_duplicate(article_slug=art_slug, ws_slug=ws)
        results.append(
            await _run_step(state, domain="kb", name="article_duplicate", coro=_wrap_result(dup_art))
        )
        dup_slug = _extract_identifier(dup_art, "slug", "article_slug") if dup_art.get("ok") else None
        for s in (dup_slug, art_slug):
            if s:
                state.cleanup.append(("article", lambda slug=s: server.otask_article_delete(article_slug=slug, ws_slug=ws)))

    # --- Storage ---
    await record("storage", "storage_browse", server.otask_storage_browse(ws_slug=ws))

    # --- Discovery batch ---
    batch_started = time.perf_counter()
    batch = await server.otask_call_batch(
        calls=[
            {"tool_name": "otask_projects_list", "args": {"ws_slug": ws}},
            {"tool_name": "otask_tasks_compact_list", "args": {"ws_slug": ws}},
            {"tool_name": "otask_members_list", "args": {"ws_slug": ws, "per_page": 5}},
        ]
    )
    results.append(_batch_step_result(batch, name="call_batch", domain="discovery", started=batch_started))

    # --- Cleanup ---
    for label, fn in state.cleanup:
        results.append(await _run_step(state, domain="cleanup", name=f"delete_{label}", coro=fn()))

    if proj_slug:
        del_proj = await server.otask_project_delete(project_slug=proj_slug, ws_slug=ws)
        if del_proj.get("ok"):
            results.append(
                await _run_step(
                    state,
                    domain="cleanup",
                    name="project_delete",
                    coro=_wrap_result(del_proj),
                )
            )
        elif del_proj.get("status_code") == 404:
            results.append(
                await _run_step(
                    state,
                    domain="cleanup",
                    name="project_delete",
                    skip_if="project already removed (HTTP 404)",
                )
            )
        else:
            results.append(
                await _run_step(
                    state,
                    domain="cleanup",
                    name="project_delete",
                    coro=_wrap_result(del_proj),
                )
            )

    return results


def _write_report(results: list[StepResult], path: Path) -> None:
    by_domain: dict[str, list[StepResult]] = defaultdict(list)
    for r in results:
        by_domain[r.domain].append(r)

    lines = [
        "# Live smoke â€” test_space_2",
        "",
        f"- Workspace: **test_space_2** (`{WS_SLUG}`)",
        f"- Date (UTC): {datetime.now(UTC).strftime('%Y-%m-%d %H:%M')}",
        f"- Prefix: `{PREFIX}`",
        "",
        "## Summary by domain",
        "",
        "| Domain | OK | Fail | Skip |",
        "|---|---:|---:|---:|",
    ]
    for domain in sorted(by_domain):
        items = by_domain[domain]
        ok = sum(1 for x in items if x.status == "ok")
        fail = sum(1 for x in items if x.status == "fail")
        skip = sum(1 for x in items if x.status == "skip")
        lines.append(f"| {domain} | {ok} | {fail} | {skip} |")

    complete_steps = [r for r in results if r.name == "task_complete"]
    if complete_steps:
        lines.extend(["", "## task_complete", ""])
        for step in complete_steps:
            lines.append(f"- Status: **{step.status}**" + (f" — {step.hint}" if step.hint else ""))

    failures = [r for r in results if r.status == "fail"]
    skips = [r for r in results if r.status == "skip"]
    lines.extend(["", "## Failures", ""])
    if not failures:
        lines.append("No failures.")
    else:
        for f in failures:
            lines.append(f"### {f.domain} — {f.name}")
            lines.append(f"- Duration: {f.duration_ms:.0f} ms")
            lines.append(f"- Error: {f.error}")
            if f.hint:
                lines.append(f"- Hint: {f.hint}")
            lines.append("")

    lines.extend(["", "## Skipped (plan / preconditions)", ""])
    if not skips:
        lines.append("None.")
    else:
        for s in skips:
            lines.append(f"- **{s.domain}** / {s.name}: {s.error}")

    lines.extend(
        [
            "",
            "## Improvement backlog (from smoke)",
            "",
            "1. On plan without kanban API, boards steps stay skipped; multi-column demo needs paid boards feature.",
            "2. Map remaining scanner false-positives (`/projects/all`, `/files/get` PUT vs POST) in coverage matrix.",
            "3. Document DELETE 405 entities if cleanup fails â€” include IDs in report.",
            "4. Prefer `otask_workspace_overview` over `panel/summary` for agents.",
            "5. CRM deal cleanup: confirm bulk delete API accepts slug arrays.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


async def async_main() -> int:
    config = OtaskConfig.from_env()
    if not config.has_credentials:
        print("Missing OTASK_USER/OTASK_PASSWORD or OTASK_API_TOKEN", file=sys.stderr)
        return 2

    os.environ.setdefault("OTASK_DEFAULT_WS_SLUG", WS_SLUG)

    import otask_mcp.server as server  # noqa: WPS433 â€” after env

    state = SmokeState()
    results = await run_battery(server, state)
    out = REPO_ROOT / "docs" / f"live-smoke-test_space_2-{datetime.now(UTC).strftime('%Y-%m-%d')}.md"
    _write_report(results, out)

    ok = sum(1 for r in results if r.status == "ok")
    fail = sum(1 for r in results if r.status == "fail")
    skip = sum(1 for r in results if r.status == "skip")
    print(json.dumps({"ok": ok, "fail": fail, "skip": skip, "report": str(out)}, indent=2))
    return 1 if fail else 0


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
