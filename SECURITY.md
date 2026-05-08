# Security Policy

## Supported versions

Currently supported for security updates:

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
