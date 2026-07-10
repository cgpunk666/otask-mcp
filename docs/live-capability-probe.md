# Read-safe live capability probe

`scripts/probe_live_capabilities.py` is an **opt-in operational probe** for checking real oTask route and capability behaviour without mutating a workspace.

## Safety contract

- The manifest is explicitly **GET-only**; `run_probes()` rejects any other method.
- Only collection/workspace routes are included. No entity IDs are discovered or created.
- The script uses one shared `OtaskClient`; an injected client remains caller-owned, while a client constructed by the probe is always closed.
- The JSON report contains endpoint **templates**, HTTP status/error classification, duration, response shape, and top-level key names only. It never records response values, error bodies, credentials, or a workspace UUID.
- Any UUID that reaches middleware guidance is replaced with `[REDACTED_WORKSPACE_UUID]` before reporting.
- Normal CI only lint-checks this script. It never supplies credentials or executes the probe.

## Manual invocation

Run only against an explicitly approved test/disposable workspace:

```bash
set -a && . /path/to/secrets.env && set +a
python scripts/probe_live_capabilities.py \
  --ws-slug <workspace-uuid> \
  --output artifacts/capabilities.json
```

Authentication comes from `OTASK_API_TOKEN` or `OTASK_USER` plus `OTASK_PASSWORD`. The command exits non-zero only for missing/invalid local prerequisites or an unexpected local failure. A 403/404/500 is an observed capability outcome, not a failed run.

## Current bounded route matrix

The manifest contains eight routes, each of which is all of:

- a registered MCP tool;
- a `GET` request with no entity placeholder; and
- present in the committed static upstream catalog.

| Area | Routes |
|---|---|
| Workspace/read | teams, members, panel/projects, statistics |
| Optional modules | payment categories, articles, legacy clients, CRM funnels |

The matrix intentionally excludes every POST, PATCH, PUT, DELETE, download, upload, entity-specific route, local MCP endpoint, and unregistered map alias.

## First observed run and contract correction

A manual read-only run on 2026-07-10 (test workspace, identity omitted) completed 13 probes in 904 ms:

| Outcome | Count | Observed routes |
|---|---:|---|
| Available (`200`) | 8 | teams, members, projects, statistics, payment categories, articles, kanban tags, CRM funnels |
| `feature_unavailable` (`404`) | 1 | legacy clients route; CRM fallback supplied |
| Generic `not_found` (`404`) | 4 | health, account, workspace settings, payment envelopes |

This historical result triggered a route-contract review; it is not an API-wide compatibility guarantee. The four generic 404 paths were not upstream capability results:

- `otask_health` is a local MCP tool, so `/api/v1/health` was a mis-targeted upstream request;
- account, workspace settings, and payment-envelope names were unimplemented stale `TOOL_ENDPOINT_MAP` entries;
- kanban tags returned `200` upstream, but its map alias was not an exposed MCP tool, so it is not tool-capability evidence.

The stale map aliases and all five non-tool/local targets were removed from the current manifest. The probe is not rerun merely for this static correction; a future manual run will produce a new, separately dated observation.
