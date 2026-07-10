# Changelog — oTask API MCP

All notable changes to **oTask API MCP** (`otask-mcp`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] — 2026-07-10

### Added

- **Output schemas** for 217 tools (167 write + 50 top-read). Auto-generated via `scripts/generate_output_schemas.py` from tool registry patterns. Agents get predictable JSON Schema responses instead of guessing. `pip install otask-mcp[tracing]` to enable. Generates `output_schemas.py` with 217 deterministic schemas.
- **MCP Resources** — agents can now read KB articles and storage metadata directly via URI: `otask://articles/{article_slug}` (markdown) and `otask://storage/{media_slug}` (metadata JSON). No tool call needed.
- **Progress reporting** for `otask_call_batch` — batches of 3+ calls get progress notifications (`report_progress`) so agents don't wait blind. Silent fallback for clients without progress support.
- **Agent workflow tools:**
  - `otask_resolve` — unified entity resolver: find members, tasks, projects, workspaces, CRM deals, articles, and clients by name in one call.
  - `otask_preview_delete` — dry-run bulk deletion preview showing what would be removed without executing.
- **OpenTelemetry tracing** — `init_tracing()` wire-up in bootstrap. Every `_do_request` call gets a span (`otask.api.request`) with http.method, route, ws.slug, tool.name, correlation.id. `otask_call_batch` gets a parent span with calls.total / calls.errors. Optional: `pip install otask-mcp[tracing]`; console exporter via `OTEL_TRACES_CONSOLE=1` for dev. Zero overhead when not configured.
- **Job-to-be-done recipes** — 7 concrete workflow recipes in `docs/recipes/`: create project with tasks, find overdue + assign, CRM funnel, import tasks, mass-update statuses, tasks by performer, create workspace. Registered as loadable MCP prompts.
- **Capability error semantics:** 403 with plan-restriction body → `plan_restricted` with plan-specific hint. Generic 403 → `forbidden`. 404 with feature body or known workspace collection route → `feature_unavailable`. Ordinary resource 404 → `not_found`. Project-scoped boards are not misclassified as feature-unavailable.
- **Contract engineering seed:**
  - Risk-priority contract ledger (`docs/contracts/`) — 12 JSON contracts for task children, CRM list/view/update/bulk-delete, comments, members, storage browse/create-folder.
  - Static API catalog snapshot (`docs/contracts/api-catalog-v1.json`) — 242 endpoints, 179 tool-map entries. Deterministic `--check` and `--output` modes for drift detection.
  - Nightly drift workflow (alert-only, non-blocking).
- **Live capability probe** (`scripts/probe_live_capabilities.py`) — read-only GET probe against a configured workspace. Cross-references MCP tool registry with static catalog. Outputs manifest artifact for offline analysis.
- **Route-contract correction** — 8 confirmed ghost aliases removed from endpoint map (account get/update, workspace settings, 4 envelope CRUD, unregistered kanban tags). `otask_health` corrected to `LOCAL`. Probe manifest aligned: 13 → 8 registered + catalog-backed GET tools.

### Changed

- **Version:** 1.9.1 → **2.0.0**.
- **Output schemas** extracted from inline dict in `server.py` to `src/otask_mcp/output_schemas.py` (5193 lines, 217 schemas). `server.py` shrunk by 115 lines.
- **consolidated+short tool count:** 231 → 233 (intentional: `otask_resolve` + `otask_preview_delete`).

### Fixed

- **Registry deduplication:** 10 duplicate MCP decorator registrations removed (inventory stays 291). `otask_crm_tasks_list` → canonical `POST /crm/tasks`; `otask_crm_tasks_list_view` → `POST /crm/tasks/list`; children → `POST /tasks/list/get-children` with `task_slug`. No broadcast `<bulk>` aliases — each write tool gets one `primary` + one legacy route pair.
- **Destructive confirmation docs** updated under ADR-004: mandatory two-step gate, breaking migration for opt-in callers.
- **Quality workflow:** Strict script lint includes snapshot generator. Offline subset explicitly excludes `tests/test_meta_integration.py` (documented, not silent).
- **Storage create-folder test:** Fixed false-negative where post-create GET browse masked the correct POST mutation.
- **Test isolation:** `tests/test_probe_live_capabilities.py` no longer uses `server.mcp._tool_manager._tools` (private). Tool names discovered via static AST analysis — no FastMCP instantiation at import time.

### Why 2.0

- Output schemas change what agents see — from opaque JSON to predictable contracts.
- MCP Resources add a new protocol surface (URI-based reads).
- Contract ledger + snapshot enable deterministic offline verification.
- Capability error semantics fix a fundamental classification bug.
- Progress reporting and OTel tracing add runtime observability.
- 4 Waves of work (0: stabilization, 1: contracts, 1.x: probe + route correction, 3: agent-quality product) — not a minor bump.

## [1.9.1] — 2026-07-09

### Added

- **`otask_call_batch` in meta profile:** Meta allowlist now exposes batch calls alongside `otask_call` (7 discovery tools). Synced `tool_inventory.py` + `test_meta_profile`.

### Changed

- **Agent DX docs:** Checklist add is UI/upstream-only (no `otask_task_checklist_add`); `confirm_destructive` documented as top-level on `otask_call` / `otask_call_batch`, not inside `args`.
- **Version:** 1.9.0 → **1.9.1**.

### Fixed

- Meta profile drift: Cursor descriptors listed `otask_call_batch` while server allowlist omitted it.

## [1.9.0] — 2026-07-09

### Added

- **Calendar module (3 tools):** `otask_calendar_weekly`, `otask_calendar_days_load_more`, `otask_calendar_month_days` — weekly/month calendar views and load-more for day ranges.
- **CRM Tasks module (7 tools):** New `crm_tasks.py` — `otask_crm_tasks_list`, `otask_crm_tasks_list_view`, `otask_crm_task_get` / `update` / `duplicate` / `delete`, `otask_crm_tasks_bulk_delete`.
- **Funnel CRUD (+ status CRUD):** `otask_crm_funnel_get` / `create` / `update` / `delete` / `duplicate`, plus `otask_crm_funnel_status_create` / `update` / `delete`.
- **Workspace CRUD:** `otask_workspace_create` / `update` / `destroy` (alongside existing overview).
- **Member management expansion:** Additional member lifecycle tools (`info`, `update`, `destroy`, invite cancel/accept/cancel, export, resolve, etc.).
- **Task list pagination helpers:** `otask_task_list_get`, `otask_task_list_get_more`, `otask_task_list_get_children`.
- **`otask_task_attach_from_url`:** Attach a file to a task from a remote URL.
- **Wave 5 observability (partial):**
  - Structured JSON logging via `OTASK_LOG_FORMAT=json` (`logging_config.py`; default remains `text`).
  - Health endpoints: MCP `otask_health` + HTTP `/health` and `/ready`.
  - Offline performance benchmark (`scripts/benchmark.py`) wired into CI (`quality.yml`).
- **Audit docs:** `ENDPOINT_ROUTES_AUDIT.md`, updated `GAP_ANALYSIS.md`.

### Changed

- **CRM tool layout:** Overlapping CRM task tools removed from `crm.py`; canonical implementations live in `crm_tasks.py`.
- **Version:** 1.8.2 → **1.9.0** (`pyproject.toml`, `__init__.py`).
- **API coverage:** Large gap closure — commit notes ~+28 tools across funnels, CRM deals/tasks, workspace/members, and task list pagination (plus calendar and attach-from-url).

### Fixed

- **#75 `otask_crm_deal_delete`:** Accept `deal_id` directly (slug often null upstream).
- **#78 `otask_article_delete`:** Fallback to archive when delete returns 404.
- **#79 `otask_comment_update` / task comment update:** Transparent delete-and-recreate when API returns 405.
- **#80 HTML `<em>` tags:** Replace `<em>` with `<i>` before sending content to the API.
- **#81 `otask_storage_create_folder`:** Auto-browse parent to resolve folder slug.
- **#82 `otask_payments_list`:** Client-side `category_id` filtering.
- **15 endpoint-route audit findings:** Critical GET→POST on workspace routes; path mismatches (`global_search`, `member_*`, storage, CRM/article create); method mismatches (comment update, member/role/client update).

### Quality

- **mypy:** Zero errors (cleared remaining issues across typed modules).
- Benchmark step added to GitHub Actions quality workflow.

## [1.8.2] — 2026-06-27

### Added

- **`otask_task_unarchive` tool:** New tool symmetrical to `otask_task_archive` — POST `/tasks/{slug}/unarchive`. (F60-1)
- **`otask_tasks_compact_list(archived=True)` parameter:** New `archived: bool = False` filter — passes `status=archive` to API, revealing hidden archived tasks. (F60-2)
- **`otask_task_comment_add` naming alias:** New tool in tasks domain, delegates to `otask_comment_add` — resolves naming inconsistency (F59-3).
- **`otask_mcp_version` tool:** Exposes version, git SHA, profile info for runtime diagnostics.
- **`otask_agent_playbook` tool:** 10-section interactive playbook for agent workflows.
- **`OTASK_CACHE_TTL` env var:** Override default 120s read cache TTL via environment.

### Changed

- **`otask_teams_list(compact=True)`:** Now returns clean `{"teams": [{id, slug, name}], "compact": true}` — eliminates 89% payload bloat from nested API metadata.
- **`otask_members_list` / `otask_projects_list`:** Added `compact: bool = False` parameter — both supported via `otask_call` proxy (F35-1, F36-1).
- **`otask_project_health`:** Name resolution improved — matches by display name (casefold) in addition to slug/id. Returns structured 404 for nonexistent projects instead of silent null metadata (F53-1, F61-1).
- **`otask_task_comment_update`:** HTTP method corrected from POST to PUT to match oTask API expectations (F59-1).
- **`otask_project_create` / `otask_project_delete`:** Now auto-invalidate the projects list read cache to prevent stale data after mutations (F56-1).
- **`otask_cache_invalidate`:** Fixed two bugs — `tools` parameter clearing now actually clears cache entries, and empty-args call no longer throws coroutine serialization error (F56-2, F56-3).
- **`otask_project_health` project metadata:** Health endpoint now correctly extracts `project.id`, `project.slug`, `project.name`, `project.status` from the upstream nested `.project` envelope (F53-2).
- **Version:** 1.8.1 → **1.8.2**
- **Tool count:** 281 → **285** (full profile)

### Fixed

- **teams_list compact fix port:** Compact fix from flash-agent applied to git-main (was previously only in deploy copy).
- **Read cache TTL resolution:** `_resolve_cache_ttl()` now respects `OTASK_CACHE_TTL` env var with proper fallback to 120s default.

### Quality

- All **923 tests** passing (ruff clean).
- Net: +1 tool (`otask_task_unarchive`), +1 alias (`otask_task_comment_add`), +3 param additions (`compact`, `archived`).

## [1.8.1] — 2026-06-10

### Added

- **Audit June 2026 — Deep research (3 phases):** 62 files changed (+2140/−1641 lines net). 6 P0 bugs fixed, 8 tests fixed, code −36 lines net.
- **Response shape standardization:** `_meta` and `pagination` at top level across ALL tools. Subtask responses now use `data` key.
- **Input validation:** New `_validation.py` module — `validate_email()`, `validate_iso_date()`, `validate_amount()`, `validate_positive_int()`, `validate_non_empty()` called before API calls in members, tasks_mutations, crm, finance, tasks_kanban.
- **Pagination added:** 7 previously unpaginated endpoints gained `page`/`per_page` params — `otask_crm_funnels_list`, `otask_crm_funnel_statuses_list`, `otask_payment_categories_list`, `otask_tags_list` (+auto_paginate), `otask_project_boards_list`, `otask_project_boards_compact_list`, `otask_projects_grouped_by_manager`.
- **CI pipeline:** `.github/workflows/ci.yml` (ruff + mypy + pytest). Two jobs: `lint` and `test`.
- **`OTASK_REQUIRE_CONFIRM_DESTRUCTIVE=1` env var:** opt-in destructive confirmation gate. When set, `otask_call` returns `confirmation_required` with entity preview — re-issue with `confirm_destructive=True` to proceed.
- **Token bloat reduction:** discovery.py 1844→1323 lines (−28%). RU→EN dictionary extracted to `_ru_en_map.py` (lazy-imported). HELP_TOPICS split into 21 on-demand files under `tools/help_topics/`. Three overlapping dicts consolidated into `_QUERY_CONFIG`.

### Changed

- **Kanban N+1 fix:** `enrich_tasks_kanban_columns` now uses module-level `_board_placement_cache` + `asyncio.gather` parallelism — 2N sequential calls → parallel. Wall-clock drops from sum-of-latencies to max-of-latencies.
- **HTTP method mismatches (8 fixes):** Corrected routes in `endpoint_routes.py` — `otask_task_set_parent` (/set-parent→/parent), `otask_task_archive` (/archive→/in-archive), `otask_kanban_tasks_list` (GET→POST), `otask_crm_deal_delete` (/{deal_slug}/destroy→/{deal_slug}), `otask_article_delete` (/destroy→/delete), `otask_storage_create_folder` (/storages/create-folder→/storages/media/create-folder), `otask_storage_upload` (/storages/upload-file→/storages/media/upload), `otask_storage_delete` (/storages/delete→/storages/media/destroy).
- **Silent error swallowing eliminated:** CRM custom fields, board resolution, payment fetch errors now propagated in `_meta` with `error_code`.
- **Version:** 1.8.0 → **1.8.1** (`pyproject.toml`, `__init__.py`)
- **Tool count:** 274 → **281** (full profile); exposed in meta profile: 7 (was 5).

### Fixed

- **6 P0 bugs from audit:**
  - `_classify_search_category` mapped CRM deals to "finance" category — fixed to "crm".
  - Dead duplicate `return` after real return in `finance.py:466` and `articles.py:263` — removed.
  - mojibake UTF-8 in `pyproject.toml:8` — re-encoded.
  - `payment_type_id` crashed on Unicode superscript (`¹`) — added `unicodedata.normalize('NFKC', ...)`.
  - Flaky pagination clamp truncated multi-page results — added `pages_to_fetch <= 1` guard.
  - `otask_task_create_subtask` response shape used wrong key — fixed to `data`.

### Quality

- All **762 tests** passing (ruff + mypy clean).
- Code net: **−36 lines** (2140 added, 1641 removed — heavy refactoring + new modules offset by token bloat cuts).

## [1.8.0] — 2026-06-10

### Added

- **Hidden tool JSON Schema (#002):** `otask_tool_schema` and `otask_schema_summary` for hidden tools now return `properties`, `required`, and `_meta.schema_source: "full_registry_readonly"` from `_FULL_TOOL_REGISTRY`.
- **CRM deal create aliases (#006, #007):** `funnel` → `funnel_id` and `status` → `status_id` aliases; `_meta.auto_selected_funnel` when funnel/status are auto-resolved.
- **Comment alias (#009):** `otask_task_comment_create` wrapper for `otask_comment_add` with `text` → `comment` mapping.
- **Workspace name alias (#010):** `_resolve_ws_slug` accepts human-readable workspace names (e.g. `"test workspace"` → UUID) via `_WORKSPACE_NAME_ALIASES`; `_check_ws_slug_alias()` helper.
- **Help topic `related_topics` (#B6):** Each of the 20 help topics now includes `related_topics` cross-links; new `all-topics` index topic.
- **Payment slug normalization (#017):** `extract_entity_slug()` in `_envelopes.py` handles nested paths (`data.data.row.slug`, `data.slug`); `_meta.entity_slug` on create responses for payments and tasks.
- **Documentation (#C1):** README and SECURITY.md updated to 1.8.0; new `docs/agent-playbook.md` — agent workflow guide for Cursor (tool routing, common pitfalls, destructive ops, workspace reference).
- **Read cache (#C2):** `src/otask_mcp/utils/read_cache.py` — TTL-based in-memory cache (120s, 200 entries, LRU eviction) with `get_read_cache()` singleton; designed for projects_list, members_list, funnels_list, teams_list caching.
- **`outputSchema` for top-20 tools (#C3):** `_OUTPUT_SCHEMAS` dict in `server.py` provides JSON Schema for 20 frequently-used tools; `_enrich_tool_schemas()` adds `outputSchema` and `ws_slug` examples at registration.
- **Parameter examples + RU multi-word tests (#C4):** `ws_slug` examples added to 15 tool input schemas; RU multi-word search tests (создать задачу, удалить платёж, посмотреть задачи, добавить исполнителя).

### Changed

- **Unified error handling (#B5):** All tool files (crm, projects, members, tasks_mutations, accounts, articles, tasks_kanban, tasks_list, misc, consolidated_crm) converted from `client.request` + try/except `OtaskAPIError` to `_do_request` for consistent structured logging and timeout/connect-error handling. Excludes helper functions in `_envelopes.py`, `_tasks_helpers.py`, `_project_helpers.py` that lack `config` access.
- **`pyproject.toml` (#016):** Removed `--ignore=tests/test_meta_integration.py` so meta integration tests run in CI.

### Fixed

- **Help topic test (#B6):** Updated `test_all_help_topics_present` to include `all-topics` topic.
- **WS slug validation test (#010):** Updated to use non-aliased name for negative test.
- **Descriptor drift `otask_call` (#022):** Fixed `otask_call` descriptor (docstring + JSON) to accurately state that ALL hidden tools (not just non-destructive) resolve via `_FULL_TOOL_REGISTRY`. Destructive tools additionally require `confirm_destructive=True`.

## [1.7.0] — 2026-06-09

### Added

- **Kanban list enrichment (WIP completion):** `_project_helpers.py`, board-column overlay for `otask_tasks_list` via project board fetch; `column_value` / `column_ids` post-filters; `_meta.kanban_enriched` on enriched lists
- **Create envelopes:** `_meta.board` (and `project_slug`/`project_id` on project create) extracted from create responses
- **`otask_help` topic index:** calling without `topic` returns available topics + summaries (use `topic='all'` for full guides)
- **Plan-gated tool tagging:** `[restricted/plan-gated]` in `domain_tag` / `otask_tool_search` for clients, workspace statistics, board list tools
- **Hidden-tool discovery:** `otask_tool_search` adds `schema_via` / `hidden_hint`; `otask_tool_schema` / `otask_schema_summary` add `invoke_via` + `schema_hint` when `exposed=false`
- **Tests:** `tests/test_milestone_backlog.py`, `tests/test_kanban_list_enrichment.py`, `tests/test_audit_0609_fixes.py`

### Changed

- **`otask_project_update_tags`:** structured `endpoint_not_found` + deprecation hint on upstream 404 (route unavailable on many workspaces)
- **`otask_help` topic `boards`:** documents plan-gate asymmetry; board_id/slug via create `_meta.board`
- **`otask_task_create` 422:** structured hint + `alternative_tool: otask_project_create` when project is required
- **`otask_task_set_reminder`:** `_meta.ui_only_until_upstream_fix` + clearer UI-only hint on upstream 422
- **`otask_tool_search` RU:** filters weak `desc_contains`/`weak` hits after translation before cap-30; single-token queries (e.g. «задача» → `task`) promote core task tools (`task_create`/`tasks_list`/`task_get`) to top-3 (#audit-0609)
- **404 hints:** distinguish invalid ws_slug vs workspace vs project vs task not found (`server_core._not_found_hint_and_alternative`)
- **`/boards` endpoints:** classified as plan-gated feature_unavailable where applicable
- **`otask_task_column_create` (#030):** applies default `color` `#579DF8` when omitted (API requires it despite optional schema) with `_meta.default_color_applied`; structured hint on upstream 422 about color
- **`otask_storage_delete` (#031):** numeric `media_ids` auto-resolved to slugs via storage browse preflight (`_meta.resolved_media_ids`); unresolvable numeric ids return validation error pointing to `otask_storage_browse` slug field instead of upstream 404; 404 responses include slug hint
- **`otask_crm_deal_delete` preview (#032):** destructive preview unwraps nested GET payloads so `entities` include deal `id`, `title` (name), and `slug` — parity with payments preview; `deal_id` added to preview fallback keys

### Added (prior unreleased)

- **KB article markup enforcement:** CKEditor HTML required; `_meta.content_*_warning` for Markdown, bad internal links (`api.otask.ru`, `/articles/`), and unicode checkboxes; help topic `articles` with todo-list examples
- **Task description markup enforcement:** same HTML rules as KB; `_meta.description_*_warning` on `otask_task_create` / `otask_task_patch`; help topics `task-description` and `kb-links`
- **MCP markup prompts:** native prompts `kb-markup`, `task-description-markup`, `kb-links` (shared bodies in `prompts_markup.py`)
- **`otask_list_prompts`:** discovery tool to list or fetch markup prompt text when the client has no prompts UI; included in **meta** profile
- **Server instructions:** global hints for KB HTML, task description links, and prompt/help workflow

### Changed (prior unreleased)

- **Docs:** README KB/markup section, cookbook recipes, guardrails template, troubleshooting for format warnings
- **`otask_help`:** cross-references to `otask_list_prompts` in `articles`, `task-description`, and `kb-links` topics

### Fixed

- **#033 `_meta.board` on create:** `extract_board_identity_from_payload` now traverses `data.data.task.board` nesting in task_create responses; project_create performs a best-effort `GET /projects/{slug}/boards` follow-up fetch and attaches the first board to `_meta`

## [1.6.1] - 2026-06-03

Post-1.6.0 gap closure, CRM delete hardening, live E2E, full doc sync. Full profile **274** tools; catalog endpoint mapping **230/242 (95%)**.

### Added

- **Post-1.6.0 gap closure (~50 tools)**: project manager views/import, media download/upload/rename, notes reorder/pin/PDF, applications widget CRUD, bulk project task/payment ops, task per-field custom-field attach/set/detach, interval CRUD, calendar load-more, task import/temp upload, team invite inbox, workspace lifecycle admin, KB article children, payments member picker, storage bulk download — see `docs/coverage-matrix.md`
- **`otask_crm_tasks_bulk_delete`**: bulk CRM board task removal (`DELETE /crm/tasks`)
- **CRM bulk delete verification** (`_crm_bulk_delete.py`): slug-aware company/contact delete with post-delete presence check; `company_slugs` / `contact_slugs` on consolidated CRM tools
- **`scripts/comprehensive_live_test_space_2.py`**: extended live battery (63 steps) for workspace `test_space_2`
- **`scripts/live_smoke_test_space_2.py`**: async live smoke for `test_space_2`
- **`docs/PRE-CLIENT-AUDIT.md`**, **`docs/LIVE-E2E-test_space_2-2026-06-03.{md,json}`**: pre-demo audit and E2E report
- **`tests/test_coverage_matrix_generator.py`**, **`tests/test_crm_bulk_delete.py`**: regression coverage for scanner aliases and CRM delete helpers
- **Coverage matrix scanner v2** (`scripts/generate_coverage_matrix.py`): path-param canonicalization, method/endpoint aliases, `_simple()` scan, `MANUAL_MAPPINGS` — **230/242 mapped**, **0 Phase 2 gaps**, **12 intentional**
- **Help topic `crm-delete`**: playbook for slug/ID bulk company/contact removal

### Changed

- **Members**: `otask_members_list` falls back to `GET …/members/list`; `otask_member_cancel_invite` tries `DELETE …/invite` after `…/cancel` 404
- CI token budget `consolidated+short`: **222** tools / **100k** schema chars (was 170 / 85k)
- **`docs/tool-inventory.md`**, **`docs/coverage-matrix.md`**: regenerated; inventory generator budgets aligned with `tests/test_budget.py`
- **Docs sync**: README, CONTRIBUTING, SECURITY, cookbook, client-config, troubleshooting, guardrails, enterprise-roadmap, ci-audit, PRE-CLIENT-AUDIT — metrics updated to v1.6.1 / 274 tools / 95% coverage / 747 tests
- Версия: 1.6.0 → **1.6.1** (`pyproject.toml`, `__init__.py`)

### Quality

- **747** tests passing (`pytest -q`); `ruff check src tests` and `mypy src/otask_mcp` clean

## [1.6.0] - 2026-06-03

Pre-client release: **async core (WP5)**, Phase 2 gap closure, completion guardrails. Full profile **224** tools; catalog endpoint mapping **169/242 (~70%)**.

### Added

- **WP5 async server**: `httpx.AsyncClient`, all tools `async def`, `pytest-asyncio` (`asyncio_mode=auto`); `anyio.sleep` in retry path
- **`otask_call_batch` concurrency**: up to 5 parallel proxied calls via `asyncio.gather` (order preserved in results)
- **Phase 2 gap closure (~34 tools)**: CRM company custom fields (list/create/update/delete) with friendly `custom_fields` name→`_{id}` encoding; CRM bulk delete/duplicate, deal complete, funnel get, CRM tasks board; task custom fields list + change-position; payment category get/update/delete + payments import; clients import/delete; role update/delete; task comment update/delete; article duplicate
- **CRM ergonomics**: `inn` routed into INN/ИНН custom field; `website`↔`url` round-trip on company list/get
- **`otask_task_complete`**: mark tasks done via kanban `board_column_id` (default `status='done'`), with `completion_warning` when column cannot be resolved
- **`otask_help(topic='complete-task')`**: agent playbook — status change vs description/KB text
- **Guardrail**: `otask_task_patch` rejects description-only «done» markers (suggests `otask_task_complete`)
- **MCP server `instructions`**: global hint for clients that support server instructions
- **Docs**: `docs/coverage-matrix.md` honesty pass (deferred vs false-positive gaps); regenerated `docs/tool-inventory.md`

### Changed

- Версия: 1.5.1 → **1.6.0** (`pyproject.toml`, `__init__.py`)
- Tool count: 189 → **224** (full profile); consolidated+short CI budget **170** tools (actual ~164)
- `otask_tool_search`: RU tokens «выполнено», «готово», «закрыть» → `otask_task_complete` priority
- `otask_task_patch` docstring: prefer status/`otask_task_complete` over description checkmarks
- Inventory generator: counts `async def` tools (AST fix)

### Quality

- **730** tests passing (`pytest -q`); `ruff check src tests` and `mypy src/otask_mcp` clean

### Notes

- **Deferred post-1.6.0**: alternate list views (`/all`, `/list`), bulk import (projects/tasks), project applications widget, media bulk-download, workspace lifecycle admin — see `docs/coverage-matrix.md`
- **Not changed**: destructive-confirm guardrails, `otask_raw_request` block, meta profile default

## [1.5.1] - 2026-05-31

Destructive confirmation for `otask_call` / `otask_call_batch` — meta-safe deletes with entity preview. **WP5 async httpx is not included.**

### Added

- **`confirm_destructive` flag** on `otask_call` and `otask_call_batch`: destructive tools, `action=delete`, and `destructiveHint=True` return `confirmation_required` until explicitly confirmed
- **`_destructive_preview.py`**: read-only entity preview (delete→get, consolidated delete→get/list/browse) with `entities`, `impact`, and `retry` payload
- **Meta-safe deletes**: hidden destructive tools callable via `_FULL_TOOL_REGISTRY` after confirmation (works in **meta** profile)
- **Tests**: `tests/test_otask_call_destructive_confirm.py` — preview, confirm gate, batch, raw_request block (**684** tests total, excluding meta integration)
- **Docs**: `docs/mcp-roles-and-guardrails.md` — two-step delete workflow for `otask_call` / batch

### Changed

- Версия: 1.5.0 → **1.5.1** (`pyproject.toml`, `__init__.py`)
- README: meta deletes via two-step confirm; link to guardrails doc

### Notes

- **`otask_raw_request`**: permanently blocked — no `confirm_destructive` override
- **Not in 1.5.1**: WP5 async `httpx` / event-loop migration

## [1.5.0] - 2026-05-30

EXEC-0530 architecture and quality release (PR #77). **WP5 async httpx is not included** — deferred to a future release.

### Added

- **`server_core.py`**: shared HTTP/error/pagination helpers extracted from `server.py`
- **`ToolContext`**: typed runtime context for tool registration (replaces `helpers=globals()` pattern)
- **`OTASK_API_TOKEN`**: bearer auth without login round-trip (WP9)
- **UUID `ws_slug` validation** before workspace-scoped HTTP calls (WP4/ws-slug)
- **Docs**: `docs/anti-patterns-helpers.md`, `docs/error-middleware.md`, `docs/mcp-roles-and-guardrails.md`, `docs/LICENSES.md`, `docs/ci-audit.md`; cookbook `raw_request` section; CONTRIBUTING notes for ToolContext
- **CI**: `pytest` in quality pipeline; `docs/ci-audit.md` import checks
- **Tests (WP3)**: domain-split `test_tools_*` / `test_write_*` modules; **679** tests (excluding meta integration)
- **Tasks domain split (WP4)**: `tasks.py` → `tasks_list`, `tasks_mutations`, `tasks_kanban`, `tasks_columns`, `tasks_timers_files`, `tasks_workspace`, `_tasks_helpers`
- **Coverage (WP8)**: additional mocks and `raw_request` documentation tests

### Changed

- Версия: 1.4.0 → **1.5.0** (`pyproject.toml`, `__init__.py`)
- README: **189** tools (regenerated `docs/tool-inventory.md` / `.json`), **679** tests, EXEC-0530 highlights
- Позиционирование: единый термин **oTask API MCP**; onboarding через `git clone` (не zip Releases)
- Auth: `OTASK_USER`/`OTASK_PASSWORD` **или** `OTASK_API_TOKEN`; `OTASK_DEFAULT_WS_SLUG` documented as workspace UUID
- Consolidated and domain tools migrated to `ToolContext` registrations
- Ruff/mypy config tightened (WP6); silent-fail audit on server paths

### Fixed

- Stale version drift (`__init__.py` was 1.3.1 while package was 1.4.0)
- Import and `server_core` wiring after modularization; remaining UUID slug test migrations (WP3)

### Notes

- **Not in 1.5.0**: WP5 async `httpx` / event-loop migration
- Tool count single source of truth: `python scripts/generate_tool_inventory.py` → **189** (full profile)

## [1.4.0] - 2026-05-23

### Added
- Production readiness documentation and baseline
- Enterprise roadmap

### Changed
- Версия: 1.3.1 → 1.4.0
- README: актуальные метрики (189 инструментов, 572 теста)
- Конфиги: `hermes-mcp-example.yaml` → `mcp-example.yaml`

### Fixed
- CI: green pipeline (ruff + mypy)

### Security
- Репозиторий вычищен от внутренних инструментов разработки
- AI-следы удалены из кодовой базы

## [1.3.1] - 2026-05-22

### Added
- `otask_tags_list`, `otask_task_tag_add`, `otask_task_tag_remove`, `otask_task_tags_list`: workspace tag catalog and task tag attach/detach/list
- `otask_crm_company_get`, `otask_crm_contact_get`: fetch single CRM company/contact by id or slug
- `otask_project_board_columns_list`: list board columns for status/column resolution
- `otask_help`: `getting_started` and `ws_slug` onboarding topics

### Fixed
- `otask_tasks_list`: pass `search` via shared `build_tasks_list_params`; client-side `post_filter_tasks` fallback; forward `limit` to API `per_page`
- `otask_payment_create`: `type` required in schema and validated (`expense`/`income` or `100`/`200`); name validation
- `otask_task_create` / `otask_task_create_subtask`: resolve UUID `project_slug` / `project_id` to integer id before POST (fixes 500 on UUID project_id)
- `otask_task_patch`: preserve existing tags on merge updates
- CRM contact↔company link: pass `companies: [id]` (not nested object) when linking contact to company
- `otask_payment_update`: accept `payment_id` (int) as alias for `payment_slug`
- List tools: consistent `limit`/`page` pagination params across all list endpoints (`resolve_page_and_limit`)
- Destructive guard: block `delete`/`destroy`/`remove`/`archive` actions consistently in `otask_call` and direct tool paths

### Changed
- `otask_help`: compact list hints in onboarding/performance topics (~89% token savings vs raw list tools)
- `otask_tool_search`: case-insensitive Russian search; expanded RU dictionary and `category` filter

### Notes
- Task watchers: not available — no upstream oTask API for watcher management

### Quality
- **658 tests** passing
- Regression tests in `tests/test_v131_fixes.py`, `tests/test_v131_crm_finance_fixes.py`, `tests/test_task_tags.py`
- `ruff check` + `mypy` clean

## [1.3.0] - 2026-05-21

### Added
- `otask_crm_company_update`: new tool for updating company fields
- `otask_workspace_cleanup`: bulk delete by name prefix (dry_run + confirm modes)
- `otask_tool_search`: Russian→English synonym expansion (20 terms), `auto_expanded` boolean
- `otask_help`: added `ws_slug` to all examples, documented `otask_task_create_subtask`, board_column_id workflow
- `otask_article_update`: support `parent_id` and `parent_slug`
- `otask_tasks_list`: add `search` parameter (maps to API `query`/`search`)
- `tests/test_wave4_fixes.py`: Wave 4 regression tests (reminder body, calendar fallback, status resolution, completed-column type resolution)

### Fixed
- `otask_task_set_reminder`: normalize `remind_at` → JSON `date` + `HH:MM` `time` (API expects `10:00`, not seconds); retry with form-encoded body on date validation 422
- `otask_task_calendar`: change HTTP method from POST to GET (fixes 405); fall back to `GET /tasks/month-calendar` when weekly route returns 404
- `otask_task_patch` / `otask_task_tree`: accept `task_id` (int) as alias for `task_slug`; resolve numeric `task_id` to UUID slug via paginated `GET /tasks`
- `otask_task_patch`: accept `status` shorthand ("done"/"in_progress"/"review"/"todo"); resolve via board column `type` (`completed`, `in_progress`, `new`, `review`) before fuzzy name matching; fall back to month-calendar `options.statuses` when board endpoints are empty/unavailable; fuzzy RU/EN status shorthand matching; project-board fallback when workspace boards are empty; validate updatable fields before creating client for `task_id` lookup
- `otask_crm_deal_update` / `get` / `delete`: accept `deal_id` (int) as alias for `deal_slug`
- `otask_crm_company_create` / `update`: map MCP `website` → API field `url`
- `otask_payment_create`: `date` now required in schema with validation
- `otask_storage_create_folder`: `parent_slug` optional (defaults to workspace root)
- `otask_call`: sync docstring with destructive-tool block policy
- `otask_schema_summary` / `otask_tool_schema`: resolve hidden tools from full registry (not just exposed)
- `OtaskClient.request`: support `data=` for form-encoded POST bodies

### Quality
- 624 tests passing across regression waves 1–5
- `ruff check` + `mypy` clean

## [1.2.0] - 2026-05-19

### Added — 4x optimization wave

- **Batch `otask_call_batch`**: single MCP round-trip for N tool calls. Accepts `[{tool_name, args}, ...]`, returns `[{tool_name, ok, result}, ...]`. Saves N−1 round-trips — biggest speed win.
- **Response compaction** in `otask_call`: new `compact=True` (default) strips verbose oTask metadata — `columns`, `filters`, `deal_ids`, `automations`, `sorts`, `groupings`, `permissions` — and compacts nested objects (`status`, `project`, `performer`, etc.) to `{id, name}`. SDK-independent, works across all tools transparently. 5-10Ã— response token savings.
- **Schema caching**: in-process cache for `otask_tool_schema` and `otask_schema_summary` (200-entry limit). Repeated schema queries hit cache — 0 API calls. Cache lives for server process lifetime, auto-clears on restart.
- **Search auto-expand** in `otask_tool_search`: when 0 results found, auto-retries with domain synonyms (e.g. `tasks` → `projects`/`boards`) and Russian→English fallbacks (`задачи` → `tasks`, `сделки` → `crm`). Returns `auto_expanded` field describing which synonym was used.

### Fixed

- `otask_tool_schema` / `otask_schema_summary`: unknown/hidden tools now return `ok: False` instead of `ok: True, exposed: False` (consistency with error contract).
- `otask_call` blocks destructive tools with clear `(blocked)` suffix in error message.
- Ruff: removed unused imports (`json` in discovery.py, `OtaskAPIError` in scenarios.py) and unused local variables in test_meta_profile.
- Mypy: suppressed `assignment` type error in compact_output.py unreachable branch.

### Changed

- Tool count: 169 → 174 (includes `otask_call_batch`, `compact_api_response`, schema cache helpers).
- `otask_call` metadata now includes `_called_via` and `_called_tool` for transparent proxy tracking.

### Quality

- 74 discovery/compact tests passing (including 2 previously-failing unknown-tool tests now fixed).
- `ruff check` + `mypy` clean on 36 source files.
- CI green: build + enterprise-checks.

## [1.1.1] - 2026-05-16

### Changed

- `OTASK_TOOL_PROFILE` default changed to `meta` to reduce default tool-noise in client sessions.
- README fully rewritten for concise v1.1.1 quickstart flow and clearer profile/security guidance.

### Added

- Integration coverage for default `meta` profile behavior (`tests/test_meta_integration.py`).
- Phase 4 compact live verification artifacts/tests:
  - `tests/test_phase4_compact_live.py`
  - `tests/phase4_compact_results.json`

### Notes

- Release keeps backward compatibility; `full`/`consolidated`/scoped profiles remain available via `OTASK_TOOL_PROFILE`.

## [1.0.0] - 2026-05-14

**Milestone release.** From v0.1.0 (27 Apr) to v1.0.0 (14 May) — 17 days, 11 minor/patch releases, 57 issues closed, 0 breaking changes.

### Added

- **169 tools** across 7 tool profiles (`full`, `consolidated`, `core`, `tasks-only`, `crm-only`, `projects-only`, `ops`).
- **Consolidated CRUD**: 54 individual tools → 9 action-based consolidated tools (38% manifest reduction).
- **Client-first scenario tools**: `otask_tasks_compact_list`, `otask_tasks_for_member`, `otask_tasks_digest`, `otask_task_tree`, `otask_board_snapshot` — bounded, deterministic payloads designed for LLM tool-use.
- **Retry logic**: exponential backoff + jitter for 5xx / network errors; configurable `OTASK_MAX_RETRIES`.
- **Pagination**: `auto_paginate` on list tools with `max_pages` safety cap.
- **Structured errors**: `error_code` taxonomy (`feature_unavailable`, `upstream_error`, etc.) with actionable hints (403→role, 404→workspace slug, 422→merge mode).
- **Workspace / member resolve**: `otask_workspace_overview` with `reference_data`, `otask_member_resolve` with ranked matching.
- **CRM**: funnels, deals, contacts, companies — full CRUD + compact listings.
- **Finance**: payments, categories, analytics, summary with category breakdown and burn rate.
- **Storage**: browse, upload, download, folders, rename, delete.
- **Knowledge base**: articles CRUD.
- **Clients**: legacy client list/create/update with `feature_unavailable` fallback.
- **Tool discovery**: `otask_help` with 12 topics, domain tags on all tool descriptions.
- **Token optimization**: `OTASK_TOOL_DOMAINS`, `OTASK_SHORT_DESCRIPTIONS`, consolidated profile — up to 67% token savings.
- **Domain modules**: `tools/` architecture with 10 domain modules + 3 consolidated + 3 helpers.

### Changed

- Modular architecture: `server.py` → domain modules under `tools/`.
- Tool count: 20 (v0.1.0) → 149 (v0.6.0) → 169 (v0.10.0) — all backward-compatible.
- Profile system: `full` default, `consolidated` for token-sensitive clients, scoped profiles for focused clients.
- `otask_task_create`: auto-discovers `board_column_id` from board columns.
- `otask_task_patch`: merge-mode update preventing accidental field resets.
- `otask_payments_summary`: aggregated financial overview replacing manual multi-call aggregation.

### Fixed

- **57 issues closed** (#1–#54 + misc): data integrity (P0), finance envelope parsing, task/project field mapping, CRM field mapping, storage body keys, member resolve scoring, user field names, upstream error classification.
- CI green: `ruff check`, `mypy`, `pip wheel`, import verification — all passing.
- Feature-gated endpoints return `feature_unavailable` instead of hard-fail.
- Kanban 404 responses properly classified.
- Duplicate tool definitions removed.

### Quality

- **32 source files**, **~14K LOC** under `src/otask_mcp/`.
- **21 test suites**, **~6.5K test LOC**, **580+ tests** passing.
- `ruff check` + `mypy` clean.
- Shared test helpers: `tools/_envelopes.py` (55 envelope tests), `tools/_member_resolver.py` (centralized resolution).
- Backward compatibility preserved across all 11 releases — zero breaking changes.

## [0.10.1] - 2026-05-12

### Fixed — test workspace MCP regression suite (#1–#36)

- **P0 data integrity:** `otask_task_patch` merge preserves `priority_id` (#26); partial `otask_task_update` and `otask_payment_update` merge from GET (#4, #11, #16).
- **Finance:** nested payment envelope parsing (#2, #19); summary totals via `type_id` (#6, #21); type aliases (#10); category names (#20); member filter (#24); export format validation (#25).
- **Tasks/projects:** subtask parent link (#1); get_children route (#3); compact_list filters/search (#7, #27); boards projection (#8, #28); pinned `value` (#13); interval fields (#15); default tag color (#18); task_move handling (#29).
- **CRM/storage/clients:** deal/contact field mapping (#31–#33, #36); storage folder body keys (#12); clients `feature_unavailable` (#9); upstream error classification (#14, #30).
- **Members/users:** member resolve scoring (#5); members list search (#34); user `name` → `first_name` (#35).

### Added

- Shared helpers module `tools/_envelopes.py` and pytest suite (55 tests).

Verified: `[MCP-TEST 2026-05-21-r11]` in test workspace (`866076a5-0711-4045-8b42-00d5b1e6f70c`).

## [0.10.0] - 2026-05-11

### Added — CRUD Consolidation
- **Consolidated tool profile** (`OTASK_TOOL_PROFILE=consolidated`): 9 action-based tools replace 52 individual CRUD tools.
- New consolidated tools:
  - `otask_article` (5 actions: list, get, create, update, delete) — replaces `otask_articles_list`, `otask_article_get`, `otask_article_create`, `otask_article_update`, `otask_article_delete`
  - `otask_storage` (6 actions: browse, create_folder, upload, download, rename, delete) — replaces `otask_storage_browse`, `otask_storage_create_folder`, `otask_storage_upload`, `otask_storage_download`, `otask_storage_rename`, `otask_storage_delete`
  - `otask_tag` (4 actions: create, update, delete, change_position) — replaces `otask_tag_create`, `otask_tag_update`, `otask_tag_delete`, `otask_tag_change_position`
  - `otask_payment` (9 actions: list, create, update, delete, analytics, export, summary, categories_list, category_create) — replaces 9 individual finance tools
  - `otask_member` (12 actions: list, get, info, resolve, invite, cancel_invite, accept, change_role, update, remove, destroy, export) — replaces 12 individual member tools
  - `otask_crm_company` (2 actions: list, create) — replaces `otask_crm_companies_list`, `otask_crm_company_create`
  - `otask_crm_contact` (3 actions: list, create, update) — replaces `otask_crm_contacts_list`, `otask_crm_contact_create`, `otask_crm_contact_update`
  - `otask_crm_deal` (5 actions: list, list_compact, get, create, update) — replaces `otask_crm_deals_list`, `otask_crm_deals_compact_list`, `otask_crm_deal_get`, `otask_crm_deal_create`, `otask_crm_deal_update`
  - `otask_crm_funnel` (8 actions: list, create, update, delete, status_list, status_create, status_update, status_delete) — replaces 8 individual CRM funnel tools
- New source files: `tools/consolidated_simple.py`, `tools/consolidated_finance_members.py`, `tools/consolidated_crm.py`
- Full profile: 169 tools (backward compatible)
- Consolidated profile: 115 tools (up to 60% token savings when combined with domains + short descriptions)

### Changed
- Tool count updated from 160 → 169 (full profile includes both legacy + consolidated)
- Profile `consolidated` now available alongside existing profiles

## [0.9.0] - 2026-05-10

### Added
- `OTASK_TOOL_DOMAINS` env var: load only specific domains (tasks,crm,finance,projects,members,storage,articles,clients). System tools always included.
- `OTASK_SHORT_DESCRIPTIONS` env var: truncate tool descriptions to first sentence for reduced token footprint.
- Domain expansion map in `tool_inventory.py` (DOMAIN_TOOL_MAP, expand_domains, SYSTEM_DOMAINS).

### Changed
- `apply_tool_profile()` now supports domain-based filtering alongside existing profile system.
- Domain tags preserved in short description mode.

### Token savings
- `OTASK_SHORT_DESCRIPTIONS=1`: ~20% reduction (~21K → ~17K tokens)
- `OTASK_TOOL_DOMAINS=tasks,crm`: ~40% reduction
- Combined: up to 67% reduction for typical client sessions

## [0.8.3] - 2026-05-08

### Added — Production hardening
- 5xx retry with exponential backoff + jitter: GET/HEAD requests retry on server errors (500/502/503/504) up to OTASK_MAX_RETRIES times (default 3), backoff capped at 30s.
- Network error retry: ConnectError, ReadTimeout, ConnectTimeout retried for all HTTP methods.
- `OTASK_MAX_RETRIES` env var to configure retry count (default 3).
- Pagination helper module (`_pagination.py`) with `paginate_all()` utility.
- `auto_paginate` parameter on `otask_tasks_compact_list`, `otask_crm_deals_compact_list`, `otask_payments_list` — opt-in auto-pagination with max_pages=20 safety limit.

### Fixed
- `quality.yml` CI workflow fixed: removed references to deleted tests/ and scripts/ directories.

### Quality
- ruff + mypy clean on 26 source files.
- Both CI workflows (CI + Quality) green.

## [0.8.2] - 2026-05-07

### Added — P2 workflow improvements
- `otask_payments_summary`: aggregated financial summary with total_income/expense, net, category breakdown, and burn_rate (daily avg). One call replaces 2+ manual aggregation steps.
- `otask_payments_list` enriched with `include_category_name` (resolves category_id→name) and `max_items` (caps result list).
- `otask_task_create_subtask`: one-shot subtask creator. Creates task + links to parent in single call. Auto-inherits project_id from parent if not specified. Returns partial success if create succeeds but link fails.
- `otask_workspace_resolve`: resolve workspace UUID slug by human-readable name. Ranked matching (exact > prefix > contains). Eliminates need to know UUID slugs.

### Quality
- 566 tests passing (+13 from v0.8.1).
- `ruff check`, `mypy` clean on 25 source files.

## [0.8.1] - 2026-05-06

### Added — Tool Discovery
- `otask_help(topic)`: one-shot workflow guide for users. 12 topics (assign-performer, create-subtask, update-task, create-project, manage-priorities, payments, articles, crm-deal, boards, members, tasks-overview, workspace-setup) + "all" listing. Returns summary, relevant tools, example call, and tips. Fuzzy matching on topic name.
- Domain tags `[domain/read|write]` prefixed to all tool descriptions (e.g. `[tasks/write] Create a task...`). Users see category + operation type at a glance.
- `core` tool profile: curated set of ~28 everyday tools (task CRUD, comments, projects, members, overview, search, help). Set `OTASK_TOOL_PROFILE=core` for lightweight client setups.

### Quality
- 553 tests passing (+31 from v0.8.0).
- `ruff check`, `mypy` clean on 25 source files.
- New test files: `tests/test_tool_inventory.py` (domain tags), expanded `tests/test_tool_profiles.py` (core profile).

## [0.8.0] - 2026-05-05

### Fixed — P0 blockers
- `otask_task_set_parent`: now accepts `parent_slug` OR `parent_id`; resolves slug to numeric id automatically via GET. Previously sent `parent_slug` which API rejected as 404.
- `otask_article_create` and `otask_article_update`: parameter `name` now maps to API field `title`. Articles no longer created with empty titles.

### Added — P0 blockers
- `otask_task_patch`: new typed merge-update tool. Accepts explicit parameters (`name`, `description`, `priority_id`, `performers`, `end_at`, `board_column_id`) with auto-merge mode (`merge=True` default) that reads current task, merges changed fields, and sends complete body — preventing accidental resets. Returns `_meta` with `changed_fields` and `previous_values`.
- `reference_data` section in `otask_workspace_overview`: includes `task_priorities` (1–4), `project_priorities` (100/200/300), and `payment_types` (100/200) — eliminates 10+ discovery steps per session.
- `performers` parameter in `otask_task_create`: array of user_id integers, documented with priority_id enum in description.

### Added — P1 friction reduction
- Structured error hints in `_normalize_error`: 403 → hint about role + `otask_workspace_overview` alternative; 404 with workspace → hint about UUID slug; 422 → hint about `otask_task_patch` with merge mode.

### Changed
- Refactored member resolution into `tools/_member_resolver.py`: 4 duplicated helpers + `resolve_member()` centralized, `-199` lines of duplication (from v0.7.1 post-release).

### Quality
- 522 tests passing (+26 from v0.7.0).
- `ruff check`, `mypy` clean on 25 source files.
- New test file `tests/test_error_hints.py` (10 tests for structured errors).

## [0.7.0] - 2026-05-04

### Added — Wave 1: Client-first contract hardening
- `otask_member_resolve`: единый резолв исполнителя по name/email/slug/id с ranked matching (exact > prefix > contains) и deterministic payload (`resolved`, `matches`, `ambiguous`).
- `otask_tasks_compact_list`: стабильный `pagination` блок (`page`, `per_page`, `total`, `last_page`, `has_more`, `fetched_pages`) с нормализацией variant API meta shapes.
- Compact-ответ обогащён flat BC-полями `column_name` / `status_name` (nullable).
- Usage guidance: raw-list tool descriptions помечены debug/advanced, рекомендация compact/scenario-first пути.
- README секция "For integrators" с routing: member resolve → scoped compact list → targeted task_get.

### Added — Wave 2: Core scenario tools
- `otask_tasks_for_member` (R1): один инструмент для "задачи исполнителя X" с `strict_performer`, `max_items`, `open_only`, project/board scoping, lightweight aggregates (`by_project`, `by_column`).
- `otask_board_snapshot` (R2): one-call срез доски проекта с `group_by_column`, performer filtering, bounded payload, `total_before_limit`/`truncated`.
- `otask_task_tree` (R3): компактное дерево задачи/эпика с `depth` control (1–6), `include_done`, summary counters (`total/open/done`).

### Added — Wave 3: Digest, overview, profiles, gates
- `otask_tasks_digest` (R4): bounded digest по секциям `overdue`/`no_performer`/`in_review`/`stale` с `limit_per_section` и `truncated`.
- `otask_workspace_overview` (R5): сводка workspace (members/projects/tasks counts + optional compact samples).
- `ops` tool profile для scenario-first R1–R6/W1–W3.
- Contract fixtures scaffold (`tests/fixtures/scenario_contracts/`) для golden JSON shape validation.
- `test_scenario_contracts.py`: shape invariants, payload budget gates, call-budget guidance (R1 ≤ 3 calls).
- Release checklist обновлён scenario contract/perf checks.

### Changed
- `otask_tasks_compact_list`: параметры `strict_performer` и `max_pages` с early-stop и bounded auto-pagination.
- `otask_project_board_tasks_list`: optional compact/filter режим без ломки default raw-контракта.
- Улучшена compact-нормализация: fallback для `status`/`column` из альтернативных полей + `_coerce_compact_ref`.
- `otask_task_create`: in-memory cache auto-discovery `board_column_id`.
- `_build_digest_section` теперь всегда возвращает `truncated: bool` для предсказуемого контракта.
- Cookbook: scenario-first best-practice pipeline, debug/raw routing notes.
- Release governance docs синхронизированы с v0.7 profile.

### Quality
- Новые тесты для: member resolve (exact/ambiguous/not-found/validation), tasks_for_member (performer/scoping/max_items), board_snapshot (baseline/grouped/strict performer), task_tree (depth/done/counters), digest (sections/bounded/validation), overview (shape/counts), contract fixtures (shape invariants/payload budget).
- Quality gates green: `pytest`, `ruff`, `mypy`.
- Backward compatibility сохранена: все legacy tool-контракты без breaking changes.

## [0.6.2] - 2026-05-01

### Changed
- Завершена модульная декомпозиция server-монолита: `src/otask_mcp/server.py` теперь orchestration-layer, доменные инструменты разнесены по `src/otask_mcp/tools/*.py` (`tasks`, `crm`, `projects`, `clients`, `members`, `finance`, `storage`, `articles`, `accounts`, `misc`).
- Сохранена обратная совместимость и стабильный публичный tool-контракт: `Total tools = 149`.
- Актуализирована документация по архитектуре и статусу модульной декомпозиции (`README.md`, `docs/server-modularization-plan.md`).

### Quality
- Проверено quality gates после декомпозиции: `pytest`, `ruff`, `mypy` — green.
- Выполнен release dry-run (`python -m build`, `python -m twine check dist/*`) без публикации.

## [0.6.1] - 2026-04-30

### Added
- v0.6.1 hardening track started.
- Live contract smoke script: `scripts/live_contract_smoke.py` with expected feature-gated 404 classification.

### Changed
- Unified error taxonomy via `error_code` in normalized tool errors.

### Fixed
- Kanban 404 responses are now mapped to `feature_unavailable` for clearer operator feedback.

## [0.6.0] - 2026-04-29

### Added
- **44 new tools** — total now 149.
- Kanban/board/task extensions, member updates, project media/notes/payment ops, import/export helpers.
- New tools include: `otask_kanban_tags`, `otask_kanban_tasks`, `otask_task_column_create|update|delete`, `otask_member_update|accept|cancel_invite|info`, `otask_project_media*`, `otask_project_note_*`, `otask_tasks_export`, `otask_projects_export`, and others.

### Changed
- `otask_tag_create` now supports and validates `model_type` (required by oTask API).
- Added 429 retry/backoff in `OtaskClient` (`Retry-After` or default delay).

### Fixed
- Removed duplicate tool definitions introduced during bulk patch.
- Restored stable kanban list tool path (`otask_kanban_list`) and tests.
- Test suite updated for tag model_type requirement.
- Quality gates passing: pytest (417), ruff, mypy.

## [0.5.0] - 2026-04-28

### Added
- **34 new tools** — total now 105.
- Projects CRUD: `project_create`, `project_update`, `project_close`, `project_delete`, `project_statistics`, `project_tasks`, `project_summary`, `project_update_tags` (8).
- Boards CRUD: `board_create`, `board_update`, `board_delete`, `board_tasks` (4).
- CRM Funnels CRUD: `crm_funnel_create`, `crm_funnel_update`, `crm_funnel_delete` (3).
- CRM Funnel Statuses CRUD: `crm_funnel_status_create`, `crm_funnel_status_update`, `crm_funnel_status_delete` (3).
- Custom Fields: `custom_fields_create`, `custom_field_update`, `custom_field_delete` (3).
- Custom Field Options: `custom_field_option_create`, `custom_field_option_delete` (2).
- Tags CRUD: `tag_create`, `tag_update`, `tag_delete` (3).
- Task Meta: `task_duplicate`, `task_move`, `task_archive`, `task_set_parent`, `task_set_reminder`, `task_remove_reminder`, `task_month_calendar`, `task_columns_list` (8).
- 416 tests (was 296). ruff clean, mypy clean.
- Live smoke verified: project_create, crm_funnel_create, task_month_calendar.

## [0.4.0] - 2026-04-28

### Added
- **24 new tools** — Reports (4), Knowledge Base (4), Team/Members/Roles (8), Task Timers/Intervals/Files/Calendar/Tags (8).
- `report_tasks`, `report_projects`, `report_members`, `report_subtasks`.
- `articles_list`, `article_get`, `article_create`, `article_update`, `article_delete`.
- `members_list`, `member_get`, `member_invite`, `member_remove`, `member_change_role`, `roles_list`, `role_create`.
- `task_timer_start`, `task_timer_stop`, `task_intervals`, `task_interval_add`, `task_files_list`, `task_file_upload`, `task_calendar`, `task_tags_list`.
- 296 tests. ruff clean, mypy clean.

## [0.3.0] - 2026-04-28

### Added
- **23 new tools** — Finance (7), Storage (6), CRM write (6), Clients (3), Workspace statistics (1).
- `payment_create`, `payment_update`, `payments_delete`, `payments_list`, `payment_categories_list`, `payment_category_create`, `payment_analytics`.
- `storage_browse`, `storage_upload`, `storage_download`, `storage_create_folder`, `storage_rename`, `storage_delete`.
- `crm_contact_create`, `crm_contact_update`, `crm_company_create`, `crm_deal_create`, `crm_deal_get`, `crm_deal_update`.
- `client_create`, `client_update`, `clients_list`.
- `workspace_statistics`.

## [0.2.0] - 2026-04-28

### Added
- CRM tools: `crm_funnels_list`, `crm_funnel_statuses_list`, `crm_deals_list`, `crm_deals_compact_list`, `crm_contacts_list`, `crm_companies_list`.
- Compact task listing: `tasks_compact_list`.
- Project boards: `project_boards_list`, `project_boards_compact_list`, `project_board_tasks_list`.

## [0.1.0] - 2026-04-27

### Added
- Initial `otask-mcp` release with core MCP server and typed oTask wrappers.
- Guarded `otask_raw_request` endpoint disabled by default.
- Local endpoint-catalog search.
- Basic test suite and smoke script.
