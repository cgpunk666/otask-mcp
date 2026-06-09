# ADR-006: Read cache TTL design

Date: 2026-06-10
Status: accepted

## Context

Agent workflows call the same list endpoints repeatedly: `otask_projects_list`,
`otask_members_list`, `otask_crm_funnels_list`, `otask_teams_list`. Each call
costs ~200–500ms HTTP round-trip time and returns data that changes rarely
(minutes to hours). We needed a cache that reduces both latency and upstream
load without serving stale data.

## Decision

**Implement a TTL-based in-memory read cache with LRU eviction and
domain-based invalidation.**

Implementation in `utils/read_cache.py`:

| Parameter | Value |
|---|---|
| Default TTL | 120 seconds |
| Max entries | 200 |
| Eviction policy | LRU (least-recently-used) |
| Concurrency | `asyncio.Lock` per operation |
| Cache key | `tool_name:ws_slug:sha256(sorted_params)[:16]` |
| Invalidation | Substring match on cache key (domain-level) |

**Cached endpoints** (via `_cached_list_call` in `server_core.py`):
- `otask_projects_list`
- `otask_members_list`
- `otask_crm_funnels_list`
- `otask_teams_list`

On cache hit, the response gets `_meta.cached: true` and `_meta.cache_age_seconds`.

**Domain-based invalidation** (via `_invalidate_cache_for_domain`):
- Creating/deleting a project → invalidates `otask_projects_list`
- Adding/removing a member → invalidates `otask_members_list`
- Creating/deleting a funnel → invalidates `otask_crm_funnels_list`
- Changing workspace → invalidates `otask_teams_list`

## Consequences

**Positive:**

- **Latency reduction:** Cache hits return in microseconds instead of 200–500ms
  HTTP round-trips.
- **Upstream load reduction:** During multi-step agent workflows (overview →
  list tasks → create task → list projects again), repeated list calls hit the
  cache instead of the API.
- **Staleness bounded:** 120s TTL ensures data is at most 2 minutes old. For
  list-type reference data (projects, members, funnels), this is acceptable.
- **Write-aware:** Domain-based invalidation on create/delete prevents the
  "just-created but can't see it" problem.
- **LRU memory safety:** 200-entry cap prevents unbounded memory growth in
  long-running server processes.

**Negative:**

- **Partial invalidation granularity:** Invalidation is per-tool (e.g., all
  `otask_projects_list` cache entries), not per-workspace+tool. A project
  create in workspace A invalidates cached lists for workspace B.
- **No persistent cache:** Cache is process-memory only. Server restart = cold
  cache.
- **TTL-only expiry:** There's no active invalidation from upstream webhooks or
  polling. If someone creates a project in the oTask UI, the cache won't know
  for up to 120 seconds.
- **Not cache-busting on update:** Only create/delete triggers invalidation.
  Updating a project name won't refresh the cache until TTL expires.

**Alternatives considered:**

- **No cache:** Every call is live. 200–500ms per call, 4 calls = 800–2000ms
  overhead per agent interaction. Rejected.
- **Short TTL (5s):** Would mostly defeat the purpose — cache hit rate would
  be very low for multi-step agent workflows.
- **Long TTL (600s):** Risk of serving stale data when workspace changes happen
  outside MCP. The 120s sweet spot was chosen empirically.
