# Release governance automation

This repository includes an automated release preflight:

- Script: `scripts/release_preflight.py`
- Core logic: `src/otask_mcp/release_governance.py`
- Machine report: `docs/release-preflight-report.json` (default output)
- Nightly drift summary reports: `docs/nightly-drift-summary.json` and `docs/nightly-drift-summary.md`
- Regression trend dashboard reports: `docs/regression-trend-dashboard.json` and `docs/regression-trend-dashboard.md`
- History ledger: `docs/ci-regression-history.jsonl`

And release tagging automation:

- Script: `scripts/release_tag.py`
- Core logic: `src/otask_mcp/release_tagging.py`
- Machine report: `docs/release-tag-report.json` (default output)

## What it validates

- Version consistency across:
  - `pyproject.toml` (`project.version`)
  - `src/otask_mcp/__init__.py` (`__version__`)
  - `tests/test_imports.py` (if present)
- Changelog sanity:
  - `## [Unreleased]` section exists
  - current release section exists and has ISO date (`YYYY-MM-DD`)
- Required release artifacts exist and are fresh enough:
  - `docs/coverage-report.json`
  - `docs/coverage-report.md`
  - `docs/observability-report.json`
  - `docs/observability-report.md`
  - `docs/live-contract-smoke-report.json`
  - `docs/slo-evaluation-report.json`
- Git cleanliness guidance:
  - local runs fail on dirty tree by default
  - CI runs are advisory-only for dirty tree (`CI=true`), with explicit guidance

## Tool profiles and migration intent

`OTASK_TOOL_PROFILE` is a release-safe scope control for tool exposure in MCP clients.

- Default is `full` (all `otask_*` tools) to keep behavior non-breaking for existing integrations.
- Narrow profiles (`tasks-only`, `crm-only`, `projects-only`, `ops`) reduce tool-noise in agent UIs and improve tool-selection precision.
- `OTASK_TOOL_INCLUDE` and `OTASK_TOOL_EXCLUDE` are CSV overrides applied after profile selection (include first, exclude last).

Operator guidance:
- Task-focused agents: `OTASK_TOOL_PROFILE=tasks-only`
- CRM-focused agents: `OTASK_TOOL_PROFILE=crm-only`
- Project operations agents: `OTASK_TOOL_PROFILE=projects-only`
- Scenario-first operations agents (R1-R3/W1-W3 baseline): `OTASK_TOOL_PROFILE=ops`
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

## Exit codes

- `0`: preflight passed
- `1`: release governance checks failed
- `2`: runtime/configuration error while running preflight

## Usage

Local strict preflight:

```bash
python scripts/release_preflight.py
```

Pin expected release version:

```bash
python scripts/release_preflight.py --release-version 0.6.2
```

Allow dirty git state (still reported):

```bash
python scripts/release_preflight.py --allow-dirty-git
```

Tune artifact recency threshold:

```bash
python scripts/release_preflight.py --max-artifact-age-hours 24
```

Custom JSON output path:

```bash
python scripts/release_preflight.py --output /tmp/release-preflight.json
```

## Regression trend dashboard usage

Generate/refresh trend dashboard from history:

```bash
python scripts/generate_regression_trend_dashboard.py
```

Use a custom history source (jsonl file or directory with JSON snapshots):

```bash
python scripts/generate_regression_trend_dashboard.py --history /path/to/history.jsonl
```

When history is empty, the script seeds a baseline snapshot from current CI artifacts:

- `docs/observability-report.json`
- `docs/live-contract-smoke-report.json`

## Release tagging usage (safe by default)

Dry-run validation (default, no side effects):

```bash
python scripts/release_tag.py
```

Apply mode (creates annotated tag only when checks pass):

```bash
python scripts/release_tag.py --apply
```

Override tag name explicitly (must still match version-derived expectation):

```bash
python scripts/release_tag.py --tag v0.6.2
```

Checks performed:

- Derive expected tag from `project.version` as `vX.Y.Z`
- Validate `pyproject.toml` version matches `src/otask_mcp/__init__.py`
- Validate `CHANGELOG.md` includes `## [X.Y.Z] - YYYY-MM-DD`
- Validate chosen tag matches derived expected tag
- Validate existing tag safety:
  - if tag already exists on `HEAD` -> no-op success
  - if tag already exists on another commit -> fail (safe)

Custom report path:

```bash
python scripts/release_tag.py --output /tmp/release-tag-report.json
```

## JSON output contract (stable keys)

Top-level fields:

- `ok`: boolean
- `exit_code`: integer
- `release_version`: string
- `generated_at`: ISO timestamp
- `counts`: `{total, failed, warnings, passed}`
- `checks`: list of `{name, ok, severity, details, data}`

This JSON is intended for CI ingestion and release checklist enforcement.
