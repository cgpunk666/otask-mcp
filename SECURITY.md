# Security Policy

## Supported versions

Currently supported for security updates:

- `0.10.x`
- `0.9.x`
- `0.8.x`
- `0.7.x`
- `0.6.x`

## Reporting a vulnerability

Please report security issues privately and **do not open a public issue**.

1. Send details to repository maintainers through private channel (security email / direct message in your org).
2. Include:
   - affected component and version
   - impact and attack scenario
   - reproduction steps / PoC
   - suggested mitigation (if any)
3. You will receive an acknowledgement within 3 business days.

## Security best practices

- Never commit secrets (`OTASK_PASSWORD`, tokens, cookies) into git.
- Keep `OTASK_ENABLE_RAW_REQUEST=0` unless you explicitly need it.
- Use least-privilege credentials for integration users.
- Set `OTASK_TOOL_PROFILE=consolidated` or narrower profiles to reduce attack surface in production agents.
- Review `OTASK_TOOL_EXCLUDE` to explicitly disable destructive tools (`otask_task_delete`, `otask_project_delete`, etc.).
- No secrets or tokens are stored in documentation files or example configs.
- `.env.example` contains only placeholder values, never real credentials.
