# Release governance automation

This repository includes an automated release preflight:

- Script: `scripts/release_preflight.py`
- Core logic: `src/otask_mcp/release_governance.py`
- Machine report: `docs/release-preflight-report.json` (default output)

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
python scripts/release_preflight.py --release-version 0.6.1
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

## JSON output contract (stable keys)

Top-level fields:

- `ok`: boolean
- `exit_code`: integer
- `release_version`: string
- `generated_at`: ISO timestamp
- `counts`: `{total, failed, warnings, passed}`
- `checks`: list of `{name, ok, severity, details, data}`

This JSON is intended for CI ingestion and release checklist enforcement.
