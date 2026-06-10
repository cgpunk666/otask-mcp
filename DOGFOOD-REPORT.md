# Dogfood Report v2 — oTask MCP (test_space_2)

**Date:** 2026-06-10
**Project:** OTASK MCP — Подготовка к продаже (id=47796)
**URL:** https://app.otask.ru/ws/dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e/projects/47796

---

## Project Structure

### Task Tree (37 total)
| Phase | Parent | Subtasks | Status |
|---|---|---|---|
| 📊 Phase 1: Market Research & Analytics | 1 | 6 | ⚠️ subtasks not linked |
| 🔧 Phase 2: Product Hardening | 1 | 6 | ⚠️ subtasks not linked |
| ⚖️ Phase 3: Legal & Compliance | 1 | 4 | ⚠️ subtasks not linked |
| 📢 Phase 4: Marketing & Sales | 1 | 5 | ⚠️ subtasks not linked |
| 🚀 Phase 5: Launch Preparation | 1 | 5 | ⚠️ subtasks not linked |
| 📈 Phase 6: Post-Launch & Growth | 1 | 5 | ⚠️ subtasks not linked |

### Domain Coverage
| Domain | Used | Status |
|---|---|---|
| Tasks | ✅ CRUD + batch + subtasks | 37 created, subtask linking broken |
| KB Articles | ✅ 2 articles | Commercial checklist + Pricing strategy |
| CRM | ✅ 1 funnel + 3 deals | 3 potential clients in sales funnel |
| Finance | ✅ 4 payments | Budget tracking + revenue forecast |
| Boards | ❌ feature_unavailable | 404 on test workspace (expected) |
| Comments | ❌ endpoint 404 | Path broken across all alternatives |
| Tags | ❌ endpoint 404 | Feature gated like boards |
| Members | ⚠️ empty | No team members in test_space_2 |
| Reports | ✅ accessible | Funnels list works |

---

## 🔴 New Critical Findings (v2)

### 9. Subtask linking broken — `otask_task_create_subtask` returns ok but children not attached
- **Severity:** CRITICAL
- **What:** 31 subtasks created via `otask_task_create_subtask` — all returned `ok=True`. But the task tree shows 20 parents and 0 children. The `parent_id` relationship was never established.
- **Likely cause:** Response shape standardization changed `otask_task_create_subtask` return format — the internal `parent_linked` field moved to `data.parent_linked`, but subsequent `set_parent` fallback also didn't work.
- **Fix:** Audit `otask_task_create_subtask` + `otask_task_set_parent` implementation after response shape changes.

### 10. Tags endpoint 404 on test_space_2
- **Severity:** MEDIUM
- **What:** `POST /ws/{ws}/tags/create` → 404. Same behavior as boards — likely feature-gated.
- **Fix:** Document in troubleshooting. Add `feature_unavailable` handling for tags like boards.

### 11. Comments endpoint still broken after v1 fix
- **Severity:** HIGH (re-confirmed)
- **What:** All comment endpoints tried — all fail:
  - `POST /tasks/comments/add` → 404
  - `POST /tasks/{slug}/comments` → 404
  - `POST /tasks/comments` → 405
  - `POST /tasks/{slug}/comment/add` → 404
- **Fix:** Find correct endpoint in oTask API docs. This is a fundamental gap.

---

## ✅ What Worked Well (v2)

- **Task CRUD:** 20 delete + 37 create — all individual calls succeeded
- **Batch delete:** 20 individual deletes via `otask_call` proxy (bulk POST → 405, expected)
- **KB Articles:** 2 created with CKEditor HTML content
- **CRM:** 1 funnel created + 3 deals in pipeline
- **Finance:** 4 payments (3 expense + 1 income) — budget + revenue forecast
- **RU→EN search:** continues working
- **Help topics:** on-demand loading verified

---

## Previous Findings (v1 — still relevant)

1. ~~project_create swallows id/slug on board 404~~ (worked around with projects_list)
2. Response nesting inconsistent (projects vs tasks vs members)
3. ~~Comment endpoint 404~~ (re-confirmed in v2)
4. priority_id magic numbers
5. No bulk task create
6. Board 404 log flood
7. Members list empty
8. Tag create model_type positional
