# Release governance

## What it validates

- Version consistency across:
  - `pyproject.toml` (`project.version`)
  - `src/otask_mcp/__init__.py` (`__version__`)
- Changelog sanity:
  - `## [Unreleased]` section exists
  - current release section exists and has ISO date (`YYYY-MM-DD`)
- Quality gates:
  - `ruff check .` passes
  - `mypy src/otask_mcp` passes
  - `python -m pip wheel . --no-deps` succeeds
  - Import check: `python -c "from otask_mcp.server import main; print('OK')"`
- Git cleanliness:
  - working tree should be clean before tagging
  - CI runs are advisory-only for dirty tree (`CI=true`)

## Tool profiles and migration intent

`OTASK_TOOL_PROFILE` is a release-safe scope control for tool exposure in MCP clients.

- Default is `full` (all `otask_*` tools) to keep behavior non-breaking for existing integrations.
- Narrow profiles (`tasks-only`, `crm-only`, `projects-only`, `ops`) reduce tool-noise in agent UIs and improve tool-selection precision.
- `OTASK_TOOL_INCLUDE` and `OTASK_TOOL_EXCLUDE` are CSV overrides applied after profile selection (include first, exclude last).

Operator guidance:
- Task-focused agents: `OTASK_TOOL_PROFILE=tasks-only`
- CRM-focused agents: `OTASK_TOOL_PROFILE=crm-only`
- Project operations agents: `OTASK_TOOL_PROFILE=projects-only`
- Scenario-first operations agents: `OTASK_TOOL_PROFILE=ops`
- General assistants / migration phase: `OTASK_TOOL_PROFILE=full`

Override examples:

```bash
# Keep ops profile but remove destructive writes
OTASK_TOOL_PROFILE=ops
OTASK_TOOL_EXCLUDE=otask_task_delete,otask_project_delete

# Start from projects profile and add one scenario helper
OTASK_TOOL_PROFILE=projects-only
OTASK_TOOL_INCLUDE=otask_member_resolve
```

Troubleshooting:
- If startup fails with `Unknown OTASK_TOOL_PROFILE '...'`, use one of: `full`, `tasks-only`, `crm-only`, `projects-only`, `ops`.

## Manual release steps

1. Verify version matches in `pyproject.toml` and `src/otask_mcp/__init__.py`.
2. Run quality gates: `ruff check . && mypy src/otask_mcp && python -m pip wheel . --no-deps`.
3. Run import check: `python -c "from otask_mcp.server import main; print('OK')"`.
4. Verify changelog has correct version and date.
5. Commit and tag: `git tag -a vX.Y.Z -m "Release vX.Y.Z"`.
6. Push tag: `git push origin vX.Y.Z`.

## Version policy

- **patch**: bugfix, no contract break.
- **minor**: backward-compatible additions.
- **major**: approved breaking changes only with deprecation window (minimum 2 minor releases).
