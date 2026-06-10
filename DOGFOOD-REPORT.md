# Dogfood Report — oTask MCP (test_space_2)

**Date:** 2026-06-10
**Project:** OTASK MCP — Подготовка к продаже (id=47796)
**Tasks created:** 16/16
**URL:** https://app.otask.ru/ws/dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e/projects/47796

---

## 🔴 Critical Bugs Found

### 1. project_create swallows id/slug on board 404
- **Severity:** BLOCKER
- **What:** HTTP 201 returns project, but subsequent board fetch returns 404 (feature_unavailable on test workspaces). The error handling in `_boards_from_project_sources` swallows the project data — caller gets `ok=True` but `id=None, slug=None`.
- **Fix:** Restructure `otask_project_create` to return project data BEFORE calling board resolution. Add board info as `_meta.board={}` when unavailable.

### 2. Response shape inconsistency across list endpoints
- **Severity:** HIGH
- **What:** Different endpoints nest data differently:
  - `projects.list` → `data.projects.data = [...]` (dict wrapper with .data)
  - `tasks.list` → `data.tasks = [...]` (direct list)
  - `members.list` → `data.members = [...]` (direct list, but empty on test_space_2)
- **Fix:** Standardize wrapper across all list tools — always use `data.<collection>.data = [...]` or always direct list.

### 3. Comment endpoint 404
- **Severity:** HIGH
- **What:** `POST /ws/{ws}/tasks/comments/add` → 404. Alternative endpoints also fail (405/404).
- **Fix:** Find correct comment endpoint in API docs. The `otask_endpoints.json` may have wrong path.

---

## 🟠 Non-Optimal Patterns

### 4. priority_id magic numbers
- **What:** Priorities are sent as integers (100=high, 200=medium, 300=normal, 400=low) with no constants/enum.
- **Fix:** Add `OTaskPriority` enum or at minimum document in help topics.

### 5. No bulk task create endpoint
- **What:** 16 tasks required 16 individual API calls. Batch works but still N calls under the hood.
- **Fix:** Document limitation. No API endpoint for bulk create.

### 6. Board 404 logs flood on every project_create
- **What:** Every project_create triggers board fetch which 404s on test workspaces. Already logged as ERROR with `feature_unavailable` code.
- **Fix:** Downgrade `feature_unavailable` from ERROR to WARNING level. Suppress after first occurrence per workspace.

### 7. Members list returns 0 for test_space_2
- **What:** `GET /members` returns empty list despite workspace having owner.
- **Fix:** Investigate — may be permission issue or API bug. Document in troubleshooting.

### 8. Tag create model_type positional arg
- **What:** `otask_tag_create(model_type, name, color?)` — `model_type` is positional, not keyword. Not discoverable from tool_schema.
- **Fix:** Make `model_type` keyword-only with default `"task"`.

---

## ✅ What Worked Well

- **Task CRUD:** Create → Read → Patch → Delete — all 16 tasks created and verified
- **otask_call_batch:** 4 batches of 4, all successful. Saves 12 round-trips.
- **RU→EN Search:** 'создать задачу' → otask_task_create, 'удалить платёж' → otask_payments_delete. Correct results.
- **Help Topics:** getting_started, create-task — both loaded on-demand correctly.
- **Confirm Destructive Opt-In:** delete works without confirmation (default).
- **Input Validation:** bad dates caught locally before API call.

---

## Tasks in Project

| # | Task | Priority |
|---|---|---|
| 1 | [P1] Fix CI/Quality — ruff + mypy green | high |
| 2 | [P1] Cleanup repo — delete .hermes/, scripts, modules | medium |
| 3 | [P1] Agent traces removal | medium |
| 4 | [P1] Research: API vs MCP | normal |
| 5 | [P1] Research: SLA + economics | normal |
| 6 | [P1] Research: competitive analysis | normal |
| 7 | [P2] Tag v1.9.0 | medium |
| 8 | [P2] Compatibility matrix | medium |
| 9 | [P2] Security docs | normal |
| 10 | [P2] Deployment guide | normal |
| 11 | [P3] Commercial proposal КП | normal |
| 12 | [P3] Landing page | low |
| 13 | [P4] Git history rewrite | low |
| 14 | [P4] Unify authors | low |
| 15 | [P4] Final AI traces sweep | low |
| 16 | [P4] .gitignore update | normal |
