# otask-mcp Performance Tuning Guide

Practical advice for reducing token usage and latency when working with the
otask MCP server.

## 1. Profile selection

Choose the smallest profile that covers your agent's domain. The token budget
is the estimated context cost of loading all tool schemas into the LLM.

| Profile | Tools | Token budget | Use when |
|---|---|---|---|
| `meta` | 7 | ~2k | Discovery-first agents; `otask_call` proxies everything |
| `core` | ~32 | ~8k | Task-centric workflows (create, list, patch, complete, tree) |
| `consolidated` | ~30 | ~100k | Full-domain access with action-dispatched tools; replaces 46 granular tools |
| `tasks-only` | ~45 | ~30k | Task-heavy workflows including kanban, comments, tags |
| `crm-only` | ~20 | ~15k | CRM-only agents |
| `projects-only` | ~12 | ~8k | Project/board setup agents |
| `ops` | ~50 | ~35k | Operations: tasks + projects + members + reports |
| `full` | 274 | ~250k+ | Server administrators; rarely needed for agent workflows |

**Recommendation:** Start with `meta` for discovery, then switch to `core` or
`consolidated` based on the domain. Set via environment variable:

```bash
OTASK_TOOL_PROFILE=core
```

Further tune with `OTASK_TOOL_INCLUDE` (add specific tools) and
`OTASK_TOOL_EXCLUDE` (remove noise):

```bash
OTASK_TOOL_PROFILE=core
OTASK_TOOL_INCLUDE=otask_crm_deal_get,otask_crm_companies_list
OTASK_TOOL_EXCLUDE=otask_task_calendar,otask_task_month_calendar
```

Use `OTASK_SHORT_DESCRIPTIONS=1` to truncate tool descriptions to the first
sentence, saving additional tokens in large profiles.

## 2. Read cache

The in-memory read cache automatically caches these list endpoints:

- `otask_projects_list`
- `otask_members_list`
- `otask_crm_funnels_list`
- `otask_teams_list`

**Cache behavior:**

- **TTL:** 120 seconds — data is at most 2 minutes old
- **Max entries:** 200 — LRU eviction prevents memory growth
- **Cache key:** `tool_name:ws_slug:sha256(sorted_params)[:16]`
- **Hit indicator:** Response includes `_meta.cached: true` and
  `_meta.cache_age_seconds`

**Invalidation is automatic on writes:**

- Creating/deleting a project → clears `otask_projects_list` cache
- Adding/removing a member → clears `otask_members_list` cache
- Creating/deleting a funnel → clears `otask_crm_funnels_list` cache
- Switching workspace → no automatic invalidation; wait for TTL expiry

**Expected hit rate:** 60–80% during multi-step agent workflows (overview →
list tasks → create → list again).

**Manual invalidation:** Restart the server to clear all cache entries.
There is no in-band cache-clear tool.

## 3. Batch calls

**When to use `otask_call_batch`:** Parallel reads — fetching multiple
independent lists in one round-trip.

```json
{
  "calls": [
    {"tool_name": "otask_projects_list", "args": {"ws_slug": "<ws>"}},
    {"tool_name": "otask_members_list", "args": {"ws_slug": "<ws>"}},
    {"tool_name": "otask_crm_funnels_list", "args": {"ws_slug": "<ws>"}}
  ]
}
```

- **Concurrency:** Up to 5 calls in parallel (bounded by `asyncio.Semaphore`)
- **Ordering:** Results preserve input order
- **Error isolation:** One failed call doesn't block others
- **Safety:** The same `confirm_destructive` gate applies to batch members

**When NOT to use batch:** Dependent chains. If call B needs data from call A,
use sequential `otask_call` calls instead:

```python
# DON'T batch — create depends on project_id from first call
# DO sequential:
project = otask_call("otask_project_create", {"name": "New"})
task = otask_call("otask_task_create", {"project_id": project["data"]["id"]})
```

## 4. Response compaction

### Compact vs full mode

`otask_call(compact=True)` (default) strips verbose envelope metadata from
successful responses:

- Removes `method`, `endpoint`, `_meta` fields
- Keeps `ok`, `data`, `error`
- Does NOT shrink payload contents (raw list data stays)

### Format modes (via `format` parameter on select tools)

Some list tools support `format` parameter for output compaction:

| Format | Token impact | Description |
|---|---|---|
| `json` | 100% (baseline) | Standard JSON with keys per item |
| `compact` | ~50% | Keys as header row + values as arrays |
| `summary` | ~10% | Server-side aggregation (counts by status/project) |

### `OTASK_SHORT_DESCRIPTIONS`

When set, truncates ALL tool descriptions to the first sentence. Saves ~40–60%
of tool description tokens. Useful in `full` or `consolidated` profiles.

```bash
OTASK_SHORT_DESCRIPTIONS=1
```

### Pagination limits

Use `limit`/`per_page` parameters to cap response size. The default is typically
50 items. For quick overviews, use `limit=10` or even `limit=5`.

## 5. Compact list tools

The project provides compact variants of key list endpoints that project fields
to only what agents typically need.

| Tool | Replaces | Token savings | When to use |
|---|---|---|---|
| `otask_tasks_compact_list` | `otask_tasks_list` | ~89% | Task triage — returns id, slug, title, status, performers, project |
| `otask_crm_deals_compact_list` | `otask_crm_deals_list` | ~70% | Deal pipeline overview |

**Example:** `otask_tasks_list` returns full task objects (~2KB each).
`otask_tasks_compact_list` returns projected objects (~200 bytes each). For 50
tasks, that's 100KB → 11KB, saving ~89% tokens.

The compact projection includes:
- `id`, `slug`, `title`, `end_at`
- `status` (with name), `column`, `board_column_id`
- `performers` (id + name), `project` (id + name)
- `priority`, `url`

Use the full version only when you need `description`, `custom_fields`,
`checklists`, or other rich fields.

## 6. Connection reuse

The server uses a process-shared `OtaskClient` singleton (`_get_client` in
`server.py`), which provides:

- **Single TCP connection pool:** One `httpx.AsyncClient` for all calls
- **Token caching:** Bearer token from login stored in memory; no repeated
  `POST /auth/login` calls
- **Lifespan cleanup:** Client closed on server shutdown via FastMCP lifespan

**What this means for agents:**

- No per-call authentication overhead — login happens once at startup (or on
  first authenticated request)
- Connection keep-alive: TLS handshake happens once, not per request
- No action needed from the agent side; this is automatic

**API token mode:** When `OTASK_API_TOKEN` is set, no login call is ever made.
The token is used directly, with 401 retry fallback to login credentials if
configured.

## 7. Quick wins

| Tip | Expected saving | How |
|---|---|---|
| Use `otask_tasks_compact_list` instead of `otask_tasks_list` | Save ~89% tokens | Projected fields: id, slug, title, status, performers |
| Set `OTASK_TOOL_PROFILE=core` instead of `full` | Save ~240k tokens | 32 tools vs 274 |
| Use `otask_schema_summary` before `otask_tool_schema` | Save ~81% tokens | One-sentence summary vs full JSON Schema |
| Batch parallel reads with `otask_call_batch` | Save 2–3 round-trips | 3 list calls in one invoke instead of sequentially |
| Set `OTASK_SHORT_DESCRIPTIONS=1` | Save ~40–60% description tokens | First-sentence truncation |
| Use `limit=10` for list previews | Save ~80% payload tokens | Smaller pages when full list not needed |

**Combined impact:** A task-management agent going from `full` profile + raw
lists to `core` profile + compact lists + short descriptions can go from
~250k tokens to ~10k tokens — **96% reduction** — before any domain data is
loaded.
