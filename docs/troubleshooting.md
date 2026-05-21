# Troubleshooting

## `otask_auth_status` says credentials missing

Symptom:
- `OTASK_USER and OTASK_PASSWORD are required...`

Fix:
- Ensure env vars are set in the **MCP host config**, not only your terminal.
- Restart the MCP host app after config changes.

## `ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured`

Cause:
- A workspace-scoped tool was called without `ws_slug`, and `OTASK_DEFAULT_WS_SLUG` is unset.

Fix:
- Set `OTASK_DEFAULT_WS_SLUG`, or pass `ws_slug` in tool args.

## `OTASK_TIMEOUT must be a number`

Cause:
- `OTASK_TIMEOUT` has invalid value.

Fix:
- Use numeric value, e.g. `30` or `12.5`.

## Connection / network failures

Checklist:
- Verify `OTASK_BASE_URL` (default `https://api.otask.ru`).
- Check outbound network access from host machine.
- Retry with a larger timeout (`OTASK_TIMEOUT=60`).

## Retry errors (5xx / network)

The MCP client automatically retries transient server errors (HTTP 5xx) and network failures with exponential backoff and jitter.

Behavior:
- Up to **3 retries** by default (configurable via `OTASK_MAX_RETRIES`).
- Retries apply only to `GET` requests; non-idempotent writes are **not** retried.
- Exponential backoff with random jitter prevents thundering-herd spikes.

If you see repeated failures after retries:
- Check the oTask API status page or contact support.
- Increase `OTASK_MAX_RETRIES` if you experience frequent transient issues.
- Review logs for the specific status codes triggering retries.

## Kanban endpoints return 404 but auth works

Cause:
- In some workspaces/modules, kanban endpoints are feature-gated by plan/permissions.
- In `v0.6.2+` these are normalized with `error_code: feature_unavailable` for `/kanbans*` routes.

How to verify:
- Treat `feature_unavailable` responses as expected behavior, not an MCP regression.
- Treat plain `failed` as a real contract/transport issue and investigate.

## Raw request tool not working

Expected by default:
- `otask_raw_request` is disabled unless `OTASK_ENABLE_RAW_REQUEST=1`.

Fix:
- Keep disabled for routine usage.
- Enable only when you intentionally need an uncovered endpoint.
- Even enabled, only relative `/api/v1/` paths and allowed methods are accepted.

## Secret leakage concerns

Current protections:
- Config secrets are hidden in dataclass repr.
- Error payload redacts token/password-like fields.

Operational best practices:
- Never commit `.env`.
- Use a secret manager or OS keychain where possible.
- Rotate credentials if exposure is suspected.
