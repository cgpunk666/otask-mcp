# Error middleware (oTask MCP)

The MCP server does not use FastMCP HTTP middleware for API errors. Instead, all outbound oTask HTTP traffic goes through a single runtime chain in `server_core.py` that normalizes successes and failures into stable tool payloads (`{"ok": true|false, ...}`).

## Request chain

```
Tool handler
  → _resolve_ws_slug / _require_ws_slug (workspace context, local only)
  → _do_request(client, config, method, endpoint, ...)
       ├─ validate_ws_slug (from /ws/{slug}/ in endpoint, local only)
       ├─ client.request (httpx → oTask API)
       ├─ OtaskAPIError → _normalize_error
       ├─ httpx.TimeoutException → _timeout_error
       └─ httpx.ConnectError → _connect_error
  → _normalize_success (on success)
```

Local validation (missing or invalid `ws_slug`, required IDs, path safety) returns `_make_error` / `_validation_error` **without** calling `client.request`.

## Error envelope

Every failure uses `_make_error`:

| Field | Meaning |
|-------|---------|
| `ok` | Always `false` |
| `error` | Human-readable message |
| `status_code` | HTTP status when the error came from the API; `null` for local validation |
| `detail` | `method`, `endpoint`, and optional API `path` / `body` |
| `error_code` | Stable machine code (see taxonomy below) |
| `hint` | Optional agent guidance |
| `alternative_tool` | Optional suggested MCP tool |

## Taxonomy (`error_code`)

Assigned by `_error_code_for_endpoint` for API errors, or set explicitly for local errors.

| Code | When | Typical HTTP |
|------|------|----------------|
| `missing_ws_slug` | No `ws_slug` and no `OTASK_DEFAULT_WS_SLUG` | — (local) |
| `invalid_ws_slug` | `ws_slug` is not a UUID (e.g. human workspace name) | — (local) |
| `plan_restricted` | 403 with plan/restriction body evidence (e.g. "not available for your plan") | 403 |
| `feature_unavailable` | 404 on known workspace-level feature collection routes (`/kanbans`, `/payments`, `/clients`, …) or body evidence; project-scoped board paths remain `not_found` | 404 |
| `upstream_error` | Storage list 500 from oTask | 500 |
| `not_found` | Generic 404 (missing record/workspace UUID on API; includes CRM resource paths) | 404 |
| `validation_failed` | API 422 | 422 |
| `rate_limited` | API 429 | 429 |
| `forbidden` | API 401 / 403 (generic; no plan/restriction body) | 401, 403 |
| `request_failed` | Other API failures | varies |
| `timeout` | httpx timeout | — |
| `connect_error` | Cannot reach `base_url` | — |

### Workspace slug rules

- **`_require_ws_slug`**: single gate for tools — resolve default, require value, `validate_ws_slug` via `uuid.UUID`.
- **`_do_request`**: defense in depth — re-validates slug embedded in `/api/v1/ws/{ws_slug}/...` before HTTP.
- Invalid human-readable names (e.g. `"test workspace"`) → `invalid_ws_slug` locally, not an oTask 404.

## `_normalize_error` behavior

`_normalize_error(OtaskAPIError, *, method, endpoint)`:

1. Computes `error_code` via `_error_code_for_endpoint`.
2. Rewrites message for `plan_restricted`, `feature_unavailable`, and `upstream_error`.
3. Attaches `hint` / `alternative_tool` for common cases (`plan_restricted`, 403, gated clients, storage 500, workspace 404, 422 required fields, CRM resource 404 with a verified collection-list alternative when known).

## Testing

- `tests/test_error_classification.py` — API error code mapping.
- `tests/test_ws_slug_validation.py` — invalid workspace name → local error, no `client.request`.

## Future

Optional FastMCP middleware could wrap tool results; today the “middleware” is this shared `_do_request` + `_normalize_*` layer to avoid duplicating try/except in every tool file.
