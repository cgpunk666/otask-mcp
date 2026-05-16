# Release governance

> Updated for v1.1.1 (2026-05-23)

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
- `consolidated` profile replaces 54 individual tools with 9 action-based consolidated tools, reducing the manifest from 169 to 115 tools. This is recommended for token-sensitive MCP clients.
- Narrow profiles (`tasks-only`, `crm-only`, `projects-only`, `ops`) reduce tool-noise in agent UIs and improve tool-selection precision.
- `OTASK_TOOL_INCLUDE` and `OTASK_TOOL_EXCLUDE` are CSV overrides applied after profile selection (include first, exclude last).

Operator guidance:
- Token-constrained agents: `OTASK_TOOL_PROFILE=consolidated`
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

# Consolidated profile with domain filtering
OTASK_TOOL_PROFILE=consolidated
OTASK_TOOL_DOMAINS=tasks,crm
```

Troubleshooting:
- If startup fails with `Unknown OTASK_TOOL_PROFILE '...'`, use one of: `full`, `consolidated`, `tasks-only`, `crm-only`, `projects-only`, `ops`.

## Profile testing requirements

Every release must verify:

- **Full profile**: Server starts, all 169 tools registered, no import errors.
- **Consolidated profile**: Server starts, 115 tools registered (54 originals excluded, 9 consolidated tools active).
- **Scoped profiles**: Each of `tasks-only`, `crm-only`, `projects-only`, `ops` starts cleanly.
- **Include/exclude**: Override CSV logic applies correctly on top of profile.

Acceptance criteria:
- Zero startup errors for any profile.
- Consolidated profile produces measurably smaller MCP manifest (token count recorded).

## Domain loading acceptance criteria

- `OTASK_TOOL_DOMAINS` accepts comma-separated domain names (e.g. `tasks,crm,projects`).
- Unknown domains log a warning but do not crash the server.
- Domain filtering is additive with profile selection (intersection semantics).

## Token budget tracking

Each release should include:

- Full profile manifest token estimate (approximate, via tool count × avg description length).
- Consolidated profile manifest token estimate.
- Delta recorded in release notes for downstream MCP client capacity planning.

## Manual release steps

1. Verify version matches in `pyproject.toml` and `src/otask_mcp/__init__.py`.
2. Run quality gates: `ruff check . && mypy src/otask_mcp && python -m pip wheel . --no-deps`.
3. Run import check: `python -c "from otask_mcp.server import main; print('OK')"`.
4. Test full profile: `OTASK_TOOL_PROFILE=full python -c "from otask_mcp.server import main; print('OK')"`
5. Test consolidated profile: `OTASK_TOOL_PROFILE=consolidated python -c "from otask_mcp.server import main; print('OK')"`
6. Verify changelog has correct version and date.
7. Commit and tag: `git tag -a vX.Y.Z -m "Release vX.Y.Z"`.
8. Push tag: `git push origin vX.Y.Z`.

## Version policy

- **patch**: bugfix, no contract break.
- **minor**: backward-compatible additions.
- **major**: approved breaking changes only with deprecation window (minimum 2 minor releases).
