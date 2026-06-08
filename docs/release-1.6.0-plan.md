# oTask MCP v1.6.0 — Release Plan (pre-client)

> **Historical document.** Shipped as v1.6.0; follow-up gap closure shipped as **v1.6.1** — see [CHANGELOG.md](../CHANGELOG.md).

> Goal: a fully working, fully covered, async oTask MCP. Last hardening pass before the client demo.
> Baseline: v1.5.1 — 189 tools (full profile), ~85% API coverage, sync `httpx.Client`, ~685 tests.

This plan is executed by orchestrated Composer 2.5 background workers. Phases are **sequential** because
async migration (Phase 1) and gap closure (Phase 2) both touch the same tool files and would conflict if run
in parallel. Within a phase, a worker may parallelize independent domains internally.

---

## Phase 0 — Review (folded into Phase 1 start)

Verify the gap inventory below against the live `otask_endpoints.json` (242 endpoints) and the registered
tools, then proceed. Produce `docs/coverage-matrix.md` mapping every endpoint → tool (or "intentionally
unmapped" with reason).

---

## Phase 1 — Async migration (WP5) + review  ⟶ worker A (composer-2.5-fast)

Make the entire server async on `httpx.AsyncClient`. This is the foundation so Phase 2 tools are async-native.

### Scope
1. `client.py`: add async client + `async def request(...)` with the SAME retry/login/401 semantics
   (429 backoff, 5xx idempotent retry, transient retry, lazy bearer login, redaction). Use `anyio.sleep`
   (not `time.sleep`). Keep a thin sync shim **only** if needed for non-async internal callers; prefer full async.
2. `context.py` / `server.py`: `get_client` returns an async client; lifespan closes it.
3. All tool modules (`tools/*.py`): convert tool functions to `async def` and `await client.request(...)`.
   FastMCP supports async tools natively.
4. `otask_call` / `otask_call_batch`: await proxied tools; make **`otask_call_batch` run calls concurrently**
   via `asyncio.gather`/`anyio` task group (bounded concurrency, e.g. 5) — this is the headline perf win.
5. Pagination helper (`_pagination.py` `paginate_all`) and any helper that calls `client.request` → async.
6. `_destructive_preview.py` preview lookups → async.

### Tests
- Add `pytest-asyncio` to dev deps; configure `asyncio_mode = "auto"`.
- Convert `tests/conftest_tools.py` `FakeClient.request` → `async def`; update all test call sites to `await`.
- All existing ~685 tests must pass. Add a `test_async_client.py` (retry/login/401/429/5xx still hold) and a
  `test_call_batch_concurrency.py` (batch issues concurrent requests, order preserved in results).

### Acceptance
- `pytest -q` green; `ruff check src tests` clean; `mypy src/otask_mcp` clean.
- No `time.sleep` in request path; batch is concurrent; tool count unchanged (189 + `otask_task_complete`).

---

## Phase 2 — Gap closure (async-native)  ⟶ worker B (composer-2.5-fast, after A)

Close every uncovered endpoint. All new tools async, with tests + cookbook entries. Use `consolidated_*`
action-dispatch style where a domain already has a consolidated tool; otherwise add individual tools.

### CRM — custom fields (highest priority, client-facing)
- `otask_crm_company_custom_fields_list` — `GET /crm/companies/custom-fields`
- `otask_crm_company_custom_field_create` — `POST /crm/companies/custom-fields`
- `otask_crm_company_custom_field_update` / `_delete` — `PATCH/DELETE /crm/companies/custom-fields/{id}`
- Extend `otask_crm_company_create` / `_update` (+ consolidated `otask_crm_company`) with a friendly
  `custom_fields: {"Tier": "A"}` param that resolves names → `_{field_id}` keys automatically.
- `otask_crm_company_get`: map `_{id}` keys back to human field names in a `custom_fields` block.
- Probe and, if present, add contact/deal custom-field equivalents (not in catalog — verify live first).

### CRM — deletes / duplicates / lifecycle
- `otask_crm_company_delete` (bulk `DELETE /crm/companies`), `otask_crm_contact_delete` (`DELETE /crm/contacts`)
- `otask_crm_company_duplicate`, `otask_crm_contact_duplicate`, `otask_crm_deal_duplicate`, `otask_crm_funnel_duplicate`
- `otask_crm_deal_complete` — `PATCH /crm/deals/{deal}/complete`
- `otask_crm_funnel_get` — `GET /crm/funnels/{funnel}`
- `otask_crm_deals_bulk_delete` — `DELETE /crm/deals`
- Consolidated dispatch: add `get`, `delete` actions to `otask_crm_company` / `otask_crm_contact`; `delete` to `otask_crm_deal`.

### CRM — tasks board
- `otask_crm_tasks_list` (`POST /crm/tasks/list`), columns view (`POST /crm/tasks`), get/update/duplicate/delete by `{task}`.

### Tasks — custom fields
- `otask_custom_fields_list` — `GET /tasks/custom-fields`
- `otask_custom_field_change_position` — `POST /tasks/custom-fields/change-position`

### Finance
- `otask_payment_category_get` / `_update` / `_delete` (`/payments/categories/{category}`)
- `otask_payments_import` (`POST /payments/import`) + keep `*_import_example`

### Clients
- `otask_clients_import` (`POST /clients/import`), `otask_clients_delete` (`DELETE /clients/destroy`)

### Roles & comments
- `otask_role_update` / `otask_role_delete`
- `otask_task_comment_update` / `otask_task_comment_delete` (`comments/{comment}/update|destroy`)

### Knowledge base
- `otask_article_duplicate` (`/articles/{article_slug}/duplicate`)

### Ergonomics fixes (from live testing)
- `inn` on company create/update: API rejects → document + route INN into a custom field automatically, or
  drop from the native body and warn.
- `website` ↔ API `url` mapping: ensure it round-trips in list/get responses.

### Acceptance
- `docs/coverage-matrix.md` shows no unmapped endpoint except intentional (auth/login, onboarding analytics,
  account deletion, password/avatar — list them explicitly).
- New tools have tests; `pytest`/`ruff`/`mypy` green; cookbook updated.

---

## Phase 3 — Release prep  ⟶ coordinator + short worker

- Regenerate `docs/tool-inventory.md` (`scripts/generate_tool_inventory.py`), update profile budgets.
- `CHANGELOG.md` → `[1.6.0]`; bump `pyproject.toml` + `__init__.py` to `1.6.0`.
- README coverage %, tool count, async note.
- Full suite green + `otask_health` smoke.
- Do NOT commit/tag unless the user explicitly asks.

---

## Constraints (all workers)
- Workspace rule: oTask test workspace only; `ws_slug` is a UUID, never a name.
- Git identity (if asked to commit): author **Andrey O <hello@cgpunk.xyz>**, committer **benisagent <benis@cgpunk.xyz>**, per-commit env vars, never `git config --global`. Do not commit unless explicitly requested.
- Preserve the v1.5.1 destructive-confirm guardrails and the `otask_raw_request` permanent block.
- Keep the just-added `otask_task_complete` tool + completion guardrail intact.
