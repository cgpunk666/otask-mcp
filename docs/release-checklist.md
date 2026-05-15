# Release checklist

> Updated for v1.0.0 (2026-05-22)

## Repo hygiene

- [ ] No secrets in tracked files (`.env`, logs, screenshots, etc.)
- [ ] `.env.example` exists and has placeholders only
- [ ] `README.md` includes install, env setup, troubleshooting, security notes
- [ ] Tool-profile docs checked: default `OTASK_TOOL_PROFILE=meta`, migration/compat profile `full`, scoped profiles (`tasks-only`/`crm-only`/`projects-only`/`ops`/`consolidated`), and include/exclude override examples are accurate
- [ ] `docs/quickstart.md` updated
- [ ] `docs/client-config-examples.md` updated
- [ ] `docs/troubleshooting.md` updated

## Quality gates

- [ ] `ruff check .` passes
- [ ] `mypy src/otask_mcp` passes
- [ ] Package build succeeds: `python -m pip wheel . --no-deps`
- [ ] Import verification passes: `python -c "from otask_mcp.server import main; print('OK')"`
- [ ] Package install tested: `python -m pip install -e .`

## Security gates

- [ ] `OTASK_ENABLE_RAW_REQUEST` remains disabled by default in all examples
- [ ] Raw request guard behavior correct
- [ ] Error redaction working (secrets not leaked in error output)

## Profile smoke tests

- [ ] Full profile starts and exposes 169 tools
- [ ] Consolidated profile (`OTASK_TOOL_PROFILE=consolidated`) starts and exposes 115 tools (54 originals excluded, 9 consolidated tools included)
- [ ] Each scoped profile (`tasks-only`, `crm-only`, `projects-only`, `ops`) starts without error
- [ ] Include/exclude overrides apply correctly (e.g. `OTASK_TOOL_INCLUDE=otask_member_resolve` adds tool to restricted profile)

## Domain loading verification

- [ ] `OTASK_TOOL_DOMAINS` env var recognized at startup (e.g. `tasks,crm` limits to those domain buckets)
- [ ] Invalid domain logged with warning, not crash
- [ ] Domain filtering combines correctly with profile selection

## Short descriptions toggle

- [ ] `OTASK_SHORT_DESCRIPTIONS=1` truncates tool descriptions in MCP manifest
- [ ] Default (unset or `0`) preserves full descriptions

## Token count measurement

- [ ] Full profile tool manifest token count measured and logged
- [ ] Consolidated profile tool manifest token count measured and compared (should be significantly lower)
- [ ] Token count delta documented for release notes

## Publication prep

- [ ] Project metadata/version reviewed in `pyproject.toml`
- [ ] Version in `src/otask_mcp/__init__.py` matches `pyproject.toml`
- [ ] Commit history clean and meaningful
- [ ] Tag/release notes drafted
- [ ] Default branch protected (if applicable)
