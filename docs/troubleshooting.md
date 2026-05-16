# Troubleshooting

> Applies to otask-mcp v1.1.1+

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

## Profile not applying / wrong tool count

Symptom:
- Expected fewer tools but server exposes the full set (169).
- `OTASK_TOOL_PROFILE` seems ignored.

Cause:
- Profile env var not set in the **MCP host config** (Claude Desktop, Cursor, etc.).
- Typo in profile name.

Fix:
- Verify the env var is set in the MCP host configuration, not just the terminal.
- Valid values: `meta`, `full`, `consolidated`, `core`, `tasks-only`, `crm-only`, `projects-only`, `ops`.
- Restart the MCP host after config changes.
- Check server startup log for `Unknown OTASK_TOOL_PROFILE` error.

## Domain not recognized (`OTASK_TOOL_DOMAINS`)

Symptom:
- `OTASK_TOOL_DOMAINS=tasks,crm` has no effect or logs warnings.

Cause:
- Domain name doesn't match a known bucket.

Fix:
- Valid domain names: `tasks`, `crm`, `projects`, `clients`, `members`, `finance`, `storage`, `articles`, `accounts`, `misc`, `system`.
- Unknown domains are logged as warnings but do not crash the server.
- Domain filtering is applied on top of profile selection (intersection).

## Consolidated tool action not found

Symptom:
- `OTASK_TOOL_PROFILE=consolidated` is set, but calling an action like `list` or `create` on a consolidated tool returns an error.

Cause:
- Invalid `action` parameter value passed to a consolidated tool.
- Calling a tool name that was excluded by the consolidated profile.

Fix:
- Check the consolidated tool's schema for valid `action` values (e.g. `list`, `get`, `create`, `update`, `delete`).
- If you need the original individual tool, switch to `OTASK_TOOL_PROFILE=full`.
- Use `otask_auth_status` to verify which profile is active.

## Token budget exceeded (MCP client context window)

Symptom:
- MCP client (Claude, GPT, etc.) fails with context/token limit errors.
- Tool list too large for the model's context window.

Fix:
- Switch to `OTASK_TOOL_PROFILE=consolidated` (115 tools, 32% reduction).
- Enable short descriptions: `OTASK_SHORT_DESCRIPTIONS=1`.
- Use a narrower profile: `tasks-only`, `crm-only`, `projects-only`, `ops`.
- Combine with domain filtering: `OTASK_TOOL_DOMAINS=tasks,crm`.
- Use `OTASK_TOOL_EXCLUDE` to remove unused tools.

## Clients API returns 404 (`feature_unavailable`)

Symptom:
- `otask_clients_list` / `otask_client_create` return 404 on `/clients` routes.

Cause:
- The legacy clients module is not enabled in some workspaces (for example, some test workspaces).
- CRM companies/contacts cover the same use case.

Fix:
- Use `otask_crm_company` (`action=list` / `action=create`) or `otask_crm_companies_list`.
- Treat `error_code: feature_unavailable` as expected — not an MCP regression.

## Storage upstream HTTP 500 {#storage-upstream-500}

Symptom:
- `otask_storage_browse` or `otask_storage_upload` return HTTP 500 with HTML «Ошибка сервера».
- `error_code: upstream_error`.

Cause:
- oTask API server failure on `/storages*` routes after MCP sends a valid request.
- Observed as a regression in the test workspace (r10-misc); MCP field mapping (#12) is separate.

Fix:
- Retry later or contact oTask support — this is not fixable in MCP alone.
- For folder creation, ensure MCP uses `currentFolder` / `folderNew` body keys (#12).
- Do not treat `upstream_error` as an MCP mapping bug.

## Secret leakage concerns

Current protections:
- Config secrets are hidden in dataclass repr.
- Error payload redacts token/password-like fields.

Operational best practices:
- Never commit `.env`.
- Use a secret manager or OS keychain where possible.
- Rotate credentials if exposure is suspected.
