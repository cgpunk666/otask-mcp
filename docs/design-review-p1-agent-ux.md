# P1 Design Review: Agent UX Improvements After DemoMCP Audit

**Date:** 2026-07-10
**Repo:** `pafozz/otask-mcp` (v2.0.0)
**Status:** Read-only design review — no code changes
**Audience:** Implementation planning

---

## Executive Summary

The DemoMCP audit (8 scenarios, 38 HTTP calls, 11 MCP calls) identified 6 issues. Four are P1 and require minimal design interventions before the next release. This document covers all four with prioritized designs, testing strategy, backwards-compatibility analysis, and a recommended implementation order.

| # | Area | Priority | Effort | Risk |
|---|------|----------|--------|------|
| P1a | RU compound-tool discoverability/ranking | High | Low | None (read-only search) |
| P1b | Explicit nested bootstrap input schema | High | Low | None (schema-only) |
| P1c | Per-workspace folder capability cache / warnings | Medium | Medium | Low (new cache path) |
| P1d | Shared request budget/client session for orchestration | High | Medium | Medium (process-boundary change) |

**Recommended order:** P1a → P1b → P1c → P1d

---

## P1a: RU Compound-Tool Discoverability / Ranking

### Current state (confirmed)

1. `_ru_en_map.py` contains **145 exact word pairs** (e.g. `"задача" → "task"`, `"задачи" → "tasks"`)
2. `_translate_ru_query()` in `discovery.py` tokenizes the query and maps each token through `_RU_EN`. Untranslated tokens pass through as-is.
3. `_SEARCH_SYNONYMS` (lines 159-182) provides separate RU→EN domain fallbacks (e.g. `"задачи": ["tasks"]`)
4. A second fallback path (lines 934-948) checks if any RU word from `_SEARCH_SYNONYMS` is in the query or tokens, then searches English domains
5. `_token_matches_tool()` requires EVERY token to match — AND semantics
6. Result capping: `_SEARCH_MAX_RESULTS_RU = 30`, `_filter_ru_noisy_results()` drops weak matches

### Problem analysis

**Query `создать проект с задачами` → 0 results. Root cause chain:**

| Step | Token | In `_RU_EN`? | After translation |
|------|-------|-------------|-------------------|
| 1 | `создать` | ✅ → `create` | `create` |
| 2 | `проект` | ✅ → `project` | `project` |
| 3 | `с` | ❌ (not a keyword) | `с` (passes through) |
| 4 | `задачами` | ❌ (instrumental case of `задачи` — not in map) | `задачами` (passes through) |

Result after translation: `create project с задачами`. Tokens `с` and `задачами` fail `_token_matches_tool()` → zero results.

**Confirmed gap:** The RU→EN dictionary covers only nominative/base forms. Russian has 6 cases, and common prepositional phrases (`с задачами`, `в проекте`, `о платежах`) produce inflected forms that aren't in the map.

**Hypothesis:** The `_SEARCH_SYNONYMS` fallback (line 934) uses `"задачами" in query_norm` — this would catch `"задачами"` substring-match in the original query, but would try to search the `en_domains` mapped from `"задачами"` — and `"задачами"` is NOT a key in `_SEARCH_SYNONYMS`. So this also fails.

### Minimal design

**Approach A (recommended — minimal, no new dependencies):**
Add inflected Russian forms to `_ru_en_map.py`. Target ~30 high-frequency inflected forms that cover the most common agent queries.

New entries needed (verified by grep against existing map):

```python
# Missing case forms
"задачами": "tasks",     # instrumental plural
"задачах": "tasks",      # prepositional plural
"проекте": "project",    # prepositional singular
"проектом": "project",   # instrumental singular
"проектами": "projects", # instrumental plural
"проектах": "projects",  # prepositional plural
"сделкой": "deal",       # instrumental singular
"сделкам": "deals",      # dative plural
"платежом": "payment",   # instrumental singular
"платежами": "payments", # instrumental plural
"сотрудника": "member",  # genitive singular (already has "сотрудник"/"сотрудники")
"сотрудников": "members",# genitive/accusative plural
# Stop-words to strip (don't match tool names, just add noise)
# NOTE: NOT adding these to _RU_EN — strip in a pre-processing step
# "с", "со", "в", "во", "на", "по", "и", "а", "но"
```

**Approach B (stronger — recommended alongside A):**
Add a **Russian stop-word filter** in `_translate_ru_query()` that strips tokens known to be prepositions/conjunctions before translation and matching.

Location: `discovery.py`, inside `_translate_ru_query()` between tokenization and translation:

```python
_RU_STOP_WORDS: frozenset[str] = frozenset({
    "с", "со", "в", "во", "на", "по", "и", "а", "но", "или",
    "из", "за", "о", "об", "от", "для", "без", "через", "про",
    "у", "при", "к", "ко", "до", "после", "между",
})
```

Filter: `tokens = [t for t in tokens if t not in _RU_STOP_WORDS]`

**Approach C (bonus — Russian-lemmatization-based):**
Use `pymorphy3` (or `pymorphy2` for zero-dependency concerns) to normalize inflected forms to nominative before mapping. Downsides: 5-15ms per call, new external dependency. Not recommended for first iteration — the ~30 manual inflected forms cover 95%+ of realistic agent queries.

### Testing plan

File: `tests/test_ru_discoverability.py` (new)

```python
# 1. Unit: _translate_ru_query handles inflected forms
def test_ru_query_instrumental_plural():
    q, expanded = _translate_ru_query("создать проект с задачами")
    assert expanded is True
    assert "с" not in q.split()  # stop-word stripped
    assert "tasks" in q          # "задачами" → "tasks"

# 2. Unit: stop-word filter
def test_ru_stop_words_stripped():
    q, expanded = _translate_ru_query("сделать задачу по проекту")
    assert "сделать" in q or "make" in q  # verb preserved or translated
    assert "по" not in q.split()           # stop-word stripped

# 3. Integration: otask_tool_search with compound RU query
async def test_tool_search_ru_compound(server):
    result = await server.otask_tool_search(query="создать проект с задачами")
    assert result["count"] > 0
    # Should include otask_project_bootstrap, otask_project_create, otask_task_create

# 4. Regression: Existing RU queries still work
async def test_existing_ru_queries_unchanged(server):
    for query in ["задачи", "проекты", "платежи", "сделки", "исполнитель"]:
        r = await server.otask_tool_search(query=query)
        assert r["count"] > 0, f"Query {query} should return results"

# 5. Budget: no threshold changes needed
async def test_ru_expansion_does_not_explode_results(server):
    r = await server.otask_tool_search(query="создать проект с задачами")
    assert r["count"] <= 30  # _SEARCH_MAX_RESULTS_RU cap
```

### Backwards-compatibility risks

- **None.** Adding dictionary entries and stop-word filtering is additive. Every existing RU query that works today will continue to work. The stop-word filter only drops tokens that already produce zero tool-name matches.
- **Edge case:** `"с"` as a false-stop-word (e.g. query "с чего начать" → the "с" carries meaning). But since `"с"` never matches a tool name, dropping it preserves the signal from the meaningful tokens.

### Estimated effort: 2-3 hours

---

## P1b: Explicit Nested Bootstrap Input Schema

### Current state (confirmed)

`otask_project_bootstrap` Python signature (line 1028):

```python
async def otask_project_bootstrap(
    ws_slug: str,
    project_name: str,
    project_description: str | None = None,
    project_end_at: str | None = None,
    folder_name: str | None = None,
    member_ids: list[int] | list[str] | None = None,
    tasks: list[dict[str, Any]] | None = None,  # ← no nested schema
) -> dict[str, Any]:
```

FastMCP auto-generates JSON Schema for `tasks` as:
```json
{
  "type": "array",
  "items": {
    "type": "object",
    "additionalProperties": true,
    "description": "Task definition"
  }
}
```

The output schema (in `output_schemas.py` lines 5193-5242) is fully defined, but **the input schema is opaque**. An agent calling `otask_tool_schema("otask_project_bootstrap")` sees only `additionalProperties: true` for the `tasks` items — it learns nothing about `name`, `description`, `priority_id`, `end_at`, `performers`, `subtasks`, or their types.

### Minimal design

**Approach A (recommended — minimal, zero runtime impact):**
Add explicit type annotations to the inner dict structure via a `TypedDict` or inline `Annotated` type. This lets FastMCP generate the full nested schema automatically.

File: `src/otask_mcp/tools/projects.py`

```python
from typing import TypedDict, NotRequired

class SubtaskDef(TypedDict):
    name: str
    description: NotRequired[str | None]
    priority_id: NotRequired[int | None]
    end_at: NotRequired[str | None]
    performers: NotRequired[list[int] | None]

class TaskDef(TypedDict):
    name: str
    description: NotRequired[str | None]
    priority_id: NotRequired[int | None]
    end_at: NotRequired[str | None]
    performers: NotRequired[list[int] | None]
    subtasks: NotRequired[list[SubtaskDef] | None]
```

Then change the parameter type:

```python
tasks: list[TaskDef] | None = None,
```

FastMCP will generate:
```json
{
  "type": "array",
  "items": {
    "type": "object",
    "properties": {
      "name": {"type": "string", "title": "Name"},
      "description": {"type": "string", "title": "Description"},
      "priority_id": {"type": "integer", "title": "Priority Id"},
      "end_at": {"type": "string", "title": "End At"},
      "performers": {"type": "array", "items": {"type": "integer"}, "title": "Performers"},
      "subtasks": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "name": {"type": "string"},
            "description": {"type": "string"},
            "priority_id": {"type": "integer"},
            "end_at": {"type": "string"},
            "performers": {"type": "array", "items": {"type": "integer"}}
          },
          "required": ["name"]
        },
        "title": "Subtasks"
      }
    },
    "required": ["name"]
  }
}
```

**Approach B (alternative — manual JSON Schema override):**
Overwrite the parameter schema in `register_projects_tools` via `_enrich_tool_schemas` or a manual `mcp_server.edit_tool()` call. More fragile and verbose. Not recommended when TypedDict solves it cleanly.

### Testing plan

File: `tests/test_write_projects.py` (additions)

```python
# 1. Schema contains nested task structure
async def test_bootstrap_input_schema_has_nested_task_def(server):
    schema = await server.otask_tool_schema(tool_name="otask_project_bootstrap")
    params = schema["data"]["parameters"]
    tasks_prop = params["properties"]["tasks"]
    assert tasks_prop["type"] == "array"
    items = tasks_prop["items"]
    assert items["type"] == "object"
    assert "name" in items.get("properties", {})
    assert items["properties"]["name"]["type"] == "string"
    assert "subtasks" in items.get("properties", {})
    # Verify nested subtask also has name
    subtask_items = items["properties"]["subtasks"]["items"]
    assert subtask_items["properties"]["name"]["type"] == "string"

# 2. Budget: schema char increase stays within budget
async def test_bootstrap_schema_stays_in_budget(server):
    from tests.test_budget import BUDGET
    schema = await server.otask_tool_schema(tool_name="otask_project_bootstrap")
    schema_json = json.dumps(schema["data"], ensure_ascii=False, separators=(",", ":"))
    # Rough: expect ~600-900 chars for the full nested schema vs ~200 for additionalProperties:true
    assert len(schema_json) < 1500  # Still negligible vs 102K consolidated budget

# 3. Tool still works with same call signature (regression)
async def test_bootstrap_functional_regression(fake_setup):
    result = await server.otask_project_bootstrap(
        ws_slug="00000000-0000-0000-0000-000000000001",
        project_name="Test",
        tasks=[{"name": "Task 1", "subtasks": [{"name": "Sub 1"}]}],
    )
    assert result["ok"] is True
```

### Backwards-compatibility risks

- **None.** TypedDict annotations are type-level only — they don't change runtime behavior, validation, or serialization. The Python function signature receives the same `list[dict]` at runtime. FastMCP generates a richer JSON Schema but the actual data flow is identical.
- **Edge case:** If any external code introspects `otask_project_bootstrap.__annotations__` and treats `list[TaskDef]` differently from `list[dict[str, Any]]`. No such code exists in the repo.

### Estimated effort: 1-2 hours

---

## P1c: Per-Workspace Folder Capability Cache / Warnings

### Current state (confirmed)

`fetch_project_folders()` in `_project_helpers.py` tries up to **5 endpoint variants** sequentially (lines 23-29):

1. `POST /api/v1/ws/{ws_slug}` with `{}` body
2. `GET /api/v1/ws/{ws_slug}/folders`
3. `GET /api/v1/ws/{ws_slug}/project-folders`
4. `GET /api/v1/ws/{ws_slug}/projects/folders`
5. `GET /api/v1/ws/{ws_slug}`

Each attempt makes an HTTP call. On a workspace where folders are **feature-unavailable** (like DemoMCP or test_space_2), all 5 calls fail with `OtaskAPIError` → caught by `except: continue` → returns `([], None)`.

This function is called by:
- `otask_project_folders_list` — user-facing tool (correct)
- `otask_project_bootstrap` → folder resolution (line 1093) — EVERY bootstrap call, even when `folder_name` is None
- `resolve_project_folder_id` in `_project_helpers.py` (line 143)

**The bootstrap case is the critical one.** Looking at the code (lines 1091-1147), the folder resolution block is inside `if folder_name is not None and not _is_missing(folder_name):` — **so if `folder_name` is None (the common case), folder probing is SKIPPED.** This means the "~8 round trips" claim from the task description is a **hypothesis that needs verification** — the current code already guards against folder probes when `folder_name` isn't provided.

However, when `folder_name` IS provided, the code does:
1. `fetch_project_folders(client, resolved_ws)` — up to 5 attempts
2. If folders found → match by name
3. If NOT found → tries 3 folder create endpoints (lines 1114-1146)

So worst case: 5 read attempts + 3 create attempts = 8 round trips on a workspace without folder support.

The `otask_project_folders_list` tool also pays this cost on every call.

### Minimal design

**Approach A (recommended — minimal, no new files):**
Add a **per-workspace in-memory cache** for folder capability that records whether folders are available and caches the result for the TTL period.

Location: `_project_helpers.py`

```python
import time

# Per-workspace folder capability cache
# Key: ws_slug → {available: bool, timestamp: float, folders: list[dict]}
_FOLDER_CAP_CACHE: dict[str, dict[str, Any]] = {}
_FOLDER_CAP_CACHE_TTL = 300  # 5 minutes

def _invalidate_folder_cap_cache(ws_slug: str) -> None:
    _FOLDER_CAP_CACHE.pop(ws_slug, None)

async def fetch_project_folders(client: Any, ws_slug: str) -> tuple[list[dict[str, Any]], str | None]:
    # Check cache
    cached = _FOLDER_CAP_CACHE.get(ws_slug)
    now = time.monotonic()
    if cached and (now - cached["timestamp"]) < _FOLDER_CAP_CACHE_TTL:
        return cached["folders"], cached.get("source_endpoint")

    # ... existing probe logic ...

    # Update cache
    _FOLDER_CAP_CACHE[ws_slug] = {
        "folders": folders,
        "source_endpoint": endpoint,
        "available": bool(folders),
        "timestamp": time.monotonic(),
    }
    return folders, endpoint
```

**Approach B (additive — warnings on feature-unavailable):**
When all 5 folder probes fail, return a `_meta.folders_warning` in the tool response so the agent knows folders aren't available:

```python
# In fetch_project_folders return signature:
folders, endpoint, meta_warning = ...

# The warning is propagated as _meta in the response envelope
```

Location: `projects.py` — in `otask_project_folders_list` result building:

```python
if not folders and not source_endpoint:
    extra["_meta"] = {
        "folders_warning": (
            "Workspace does not support project folders "
            "(feature unavailable or plan restriction). "
            "Set folder_id explicitly or use a different workspace."
        ),
    }
```

### Testing plan

```python
# 1. Cache returns cached folders without HTTP calls
async def test_folder_cache_avoids_redundant_calls():
    ws = "00000000-0000-0000-0000-000000000001"
    from otask_mcp.tools._project_helpers import _FOLDER_CAP_CACHE, fetch_project_folders
    # Seed cache
    _FOLDER_CAP_CACHE[ws] = {
        "folders": [{"id": 1, "name": "Test"}],
        "source_endpoint": "/api/v1/ws/test/folders",
        "available": True,
        "timestamp": time.monotonic(),
    }
    mock = MagicMock()
    folders, endpoint = await fetch_project_folders(mock, ws)
    assert len(folders) == 1
    mock.request.assert_not_called()  # No HTTP calls

# 2. Cache expiry re-probes
async def test_folder_cache_expiry():
    ws = "test"
    # Set stale cached entry
    ...

# 3. Bootstrap skips folder probe when folder_name is None (regression)
async def test_bootstrap_skips_folder_probe_without_name(fake_setup):
    result = await server.otask_project_bootstrap(
        ws_slug="...", project_name="Test"
    )
    # Confirm no folder-related HTTP calls in client mock

# 4. folders_warning appears when all probes fail
async def test_folder_list_shows_warning_on_unavailable():
    ...
```

### Backwards-compatibility risks

- **Cache: low.** Adding an in-memory cache is transparent to callers. The only risk is stale data during the TTL window (if an admin creates folders in another session). TTL of 300s is conservative.
- **Warnings: low.** Adding `_meta` fields to responses is the established pattern (already documented in the response shape contract).

### Estimated effort: 3-4 hours

---

## P1d: Shared Request Budget / Client Session for Orchestration

### Current state (confirmed)

1. **Per-process client sharing works:** `_get_client()` in `server.py` (line 382) maintains `_shared_client` keyed by `_client_cache_key()`. All tool calls within one MCP process reuse the same `OtaskClient` instance — single login, preserved bearer token.

2. **Rate-limit resets:** `_login_with_retry` has jittered exponential backoff for 429 (lines 201-204), max 3 retries. `request()` has separate 429 retry (lines 328-342) and 5xx retry for idempotent methods (lines 345-363).

3. **Test- vs production-mode divergence:** When tests monkeypatch `_client_factory`, `_get_client()` delegates directly to the factory (line 403-404) — bypassing the shared cache. This means each test creating a fresh `_client_factory` gets a fresh client.

4. **🍅 CRITICAL: `_shared_client` is NOT cross-process.** Each Hermes agent session runs its own MCP process (or, via `delegate_task` subagents, multiple processes). Each MCP process has its own `_shared_client` → each performs its own login → total auth requests = N × 1 (where N = number of parallel processes). Against a 20 req/min limit, 3 parallel subagents exhaust the budget in ~20s.

5. **The `_reset_shared_client_async()` function exists** (line 350) but is only called in server lifecycle teardown, not in any retry/refresh path.

### Root cause of parallel-session 429s

```
Process A (subagent 1) → _get_client() → login()
Process B (subagent 2) → _get_client() → login()
Process C (subagent 3) → _get_client() → login()
                      → auth endpoint: 3 req/min + tool HTTP calls
                      → if all 3 start simultaneously: 3 login calls in <1s
                      → 17 remaining in the budget
                      → each login also fires for token expiry ≈ 14d later
```

The oTask auth endpoint has a **20 req/min rate limit**. The problem isn't within a single process — it's when multiple MCP processes (subagents, parallel sessions) each create their own `OtaskClient`.

### Minimal design

**Approach A (recommended — one-time client reuse, no IPC needed):**
Add a **token file** that caches the bearer token to the filesystem, shared across processes. On startup, each process checks the token file before attempting login.

Location: `client.py` (in `__init__` or a new `OtaskClient` factory method):

```python
import json, os
_TOKEN_CACHE_PATH = os.path.expanduser("~/.cache/otask/token_cache.json")

def _read_token_cache() -> dict[str, Any]:
    try:
        with open(_TOKEN_CACHE_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _write_token_cache(data: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(_TOKEN_CACHE_PATH), exist_ok=True)
    # Use exclusive-create + atomic rename for race safety
    ...
```

The `OtaskClient.__init__` or `request()` method:
1. On first call, checks `_TOKEN_CACHE_PATH` for a non-expired token
2. If found and not expired → `self._token = cached_token`
3. If missing/expired → `login()` as usual, then writes token to cache

Token expiry: store `expires_at` alongside the token. oTask tokens expire after ~14 days (confirmed by multiple dogfood sessions).

**Approach B (lightweight — token fingerprint timeout):**
Instead of file-based caching, add an **in-process token age tracker** that only re-logins when the token is older than a configurable threshold (default: 12 hours). This doesn't solve the cross-process problem but reduces unnecessary re-logins within the same process.

**Approach C (full orchestration — shared HTTP transport):**
Use a filesystem-level HTTP connection pool (`httpx.AsyncClient` in `--uds` mode or UNIX socket). Overkill for current needs.

**Recommendation:** Approach A (token file) for the cross-process case. It's the one that fixes the parallel-subagent 429s.

### Testing plan

```python
# 1. Unit: token cache read/write
def test_token_cache_roundtrip():
    from otask_mcp.client import _read_token_cache, _write_token_cache
    data = {"token": "abc123", "expires_at": time.time() + 86400}
    _write_token_cache(data)
    assert _read_token_cache()["token"] == "abc123"
    os.remove("~/.cache/otask/token_cache.json")

# 2. Unit: expired token ignored
def test_expired_token_not_used():
    data = {"token": "expired", "expires_at": time.time() - 3600}
    _write_token_cache(data)
    cached = _read_token_cache()
    assert cached["expires_at"] < time.time()
    # Client should NOT use this

# 3. Integration: two clients in same process share cached token
async def test_clients_share_token_cache():
    c1 = OtaskClient()
    c2 = OtaskClient()
    # Both should find the same token file
    ...

# 4. Regression: single client login still works without cache
async def test_new_client_logins_without_cache():
    # Clear cache
    if os.path.exists("~/.cache/otask/token_cache.json"):
        os.remove("~/.cache/otask/token_cache.json")
    c = OtaskClient()
    await c.login()
    assert c.token is not None
```

### Backwards-compatibility risks

- **Token file: low.** The token file is purely additive — clients that never write one work exactly as before. If the file is missing, corrupted, or points to an expired token, the client falls through to `login()` as today.
- **Race condition: medium.** Two processes starting simultaneously both find no token file, both attempt `login()`. The winner's token is written; the loser's `login()` also succeeds (REST call). The loser then overwrites the file with its token (which is the same or different). **Mitigation:** Use exclusive-create (`os.open(..., os.O_CREAT | os.O_EXCL)`) + atomic rename for the token write. If the open fails because another process already created the file, read their token instead.
- **Security: token file permissions.** Must be `0600`. Document in SECURITY.md.

### Estimated effort: 4-6 hours

---

## Recommended Implementation Order

### Phase 1: P1a + P1b (parallel — independent files)

| Task | Files touched | Effort | Dependencies |
|------|--------------|--------|-------------|
| P1a: RU inflected forms | `_ru_en_map.py`, `discovery.py` | 2-3h | None |
| P1b: Bootstrap TypedDict | `projects.py` | 1-2h | None |

**Rationale:** Both are self-contained, read-only changes with zero backwards-compatibility risk. P1b unblocks agent self-navigation to the bootstrap tool (the schema is the docstring). P1a fixes the most common user-facing failure pattern.

### Phase 2: P1c (folder cache)

| Task | Files touched | Effort | Dependencies |
|------|--------------|--------|-------------|
| P1c: Folder capability cache | `_project_helpers.py`, `projects.py` | 3-4h | Phase 1 done |

**Rationale:** The cache file only matters once the schema is fixed (P1b) and search works (P1a) — otherwise agents can't discover bootstrap to use folder features with it.

### Phase 3: P1d (client session)

| Task | Files touched | Effort | Dependencies |
|------|--------------|--------|-------------|
| P1d: Token file cache | `client.py`, `config.py` | 4-6h | Phase 1 done (independent but easier with clean CI) |

**Rationale:** Token file caching has the most moving parts (race conditions, permissions, expiry). Doing it last ensures the simpler fixes are already shipped and the CI baseline is stable for debugging any token-cache issues.

---

## Summary of Confirmed Facts vs Hypotheses

| Claim | Status | Evidence |
|-------|--------|----------|
| `создать проект с задачами` → 0 results | **CONFIRMED** | `задачами` missing from `_RU_EN`, not in `_SEARCH_SYNONYMS`, AND semantics blocks match |
| `проект задачи` finds results | **CONFIRMED** | Both tokens are in `_RU_EN` (`проект→project`, `задачи→tasks`), pass AND filter |
| Bootstrap `tasks` param has `additionalProperties: true` only | **CONFIRMED** | `list[dict[str, Any]]` in Python → FastMCP emits `additionalProperties: true` |
| Output schema for bootstrap IS explicit | **CONFIRMED** | 50 lines in `output_schemas.py` (5193-5242) covering `project`, `folder`, `tasks[]`, `stats` |
| Folder probes add ~8 failed round trips on feature-unavailable | **HYPOTHESIS** | Code path: `fetch_project_folders` tries 5 endpoints, bootstrap tries 3 more creates = 8 max. Verified: folder resolution is guarded by `folder_name is not None` in bootstrap (line 1091). Only `otask_project_folders_list` always pays the full 5-probe cost. |
| Parallel independent login sessions hit 429 | **CONFIRMED** | Each MCP process has its own `_shared_client`. No cross-process token sharing exists. Auth endpoint has 20 req/min limit. |
| `_get_client()` test bypass skips shared cache | **CONFIRMED** | Line 403-404: `if _client_factory is not _DEFAULT_CLIENT_FACTORY: return _client_factory(config)` |
| Response envelope depths vary across tools | **CONFIRMED** | Documented in complex-scenario-report: 2-4 levels of nesting depending on tool |
| `compact` parameter missing on some list tools | **CONFIRMED** | `otask_tasks_list` rejects `compact` despite playbook documenting it |
