# Release checklist

## Repo hygiene

- [ ] No secrets in tracked files (`.env`, logs, screenshots, etc.)
- [ ] `.env.example` exists and has placeholders only
- [ ] `README.md` includes install, env setup, troubleshooting, security notes
- [ ] Tool-profile docs checked: migration-safe default `OTASK_TOOL_PROFILE=full`, scoped profiles (`tasks-only`/`crm-only`/`projects-only`/`ops`), and include/exclude override examples are accurate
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

## Publication prep

- [ ] Project metadata/version reviewed in `pyproject.toml`
- [ ] Version in `src/otask_mcp/__init__.py` matches `pyproject.toml`
- [ ] Commit history clean and meaningful
- [ ] Tag/release notes drafted
- [ ] Default branch protected (if applicable)
