# CI audit (WP1 → input for WP6)

Audit date: 2026-05-30 · branch `wp1/repo-hygiene` · repo `pafozz/otask-mcp`.

## Workflows

| Workflow | Trigger | What runs |
|----------|---------|-----------|
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | push/PR → `main`, `master` | `pip install -e .` → ruff → mypy → `pip wheel` |
| [`.github/workflows/quality.yml`](../.github/workflows/quality.yml) | push/PR → `main`, `master` | Same lint/type/build + import smoke (`otask_mcp`, config, client, server) |
| [`.github/workflows/nightly-drift.yml`](../.github/workflows/nightly-drift.yml) | cron 02:17 UTC + manual | Coverage/observability/SLO/live-smoke/preflight/drift scripts → artifact upload |

## Covered today

- **Lint:** `ruff check .` with weak config (`select = ["F", "E9"]` only — see WP6).
- **Types:** `mypy src/otask_mcp` with `disallow_untyped_defs = false`.
- **Packaging:** wheel build on every PR (`ci.yml` + `quality.yml` duplicate this).
- **Import smoke:** `quality.yml` only — verifies package entrypoints import.
- **Nightly (when secrets/scripts exist):** drift pipeline + JSON/MD artifacts under `docs/`.

## Gaps (WP6 backlog)

1. **No pytest in any workflow** — 572 tests never run in CI despite README claiming “650+ tests / CI”.
2. **`ci.yml` vs `quality.yml` overlap** — duplicate ruff/mypy/wheel; neither runs tests; consolidate or split responsibilities.
3. **Nightly drift references missing scripts** (workflow will fail if triggered):
   - `scripts/generate_coverage_report.py`
   - `scripts/generate_observability_report.py`
   - `scripts/live_contract_smoke.py`
   - `scripts/evaluate_slo_policy.py`
   - `scripts/generate_drift_summary.py`
   Present in repo: `generate_tool_inventory.py`, `release_preflight.py`, `release_tag.py`, `smoke_otask.py`.
4. **Enterprise modules orphaned from runtime:** `slo_policy.py`, `observability_metrics.py` have no imports in `src/` or `tests/`; only intended for missing nightly scripts.
5. **No coverage gate** — `generate_coverage_report.py` absent; no `--cov` pytest step.
6. **No lockfile/install consistency** — workflows use pip + editable install; `uv.lock` tracked but not used in CI.
7. **No Python version matrix** — single 3.11 job only.
8. **Nightly requires secrets** for full live smoke (`OTASK_USER`, `OTASK_PASSWORD`, `OTASK_*_WS_SLUG`); safe mode exists but still depends on missing scripts.
9. **Strict typing/lint deferred** — ruff/mypy configs explicitly non-strict (documented in EXEC plan).

## Recommended WP6 order

1. Add `pytest -q` (and optionally `--cov`) to `ci.yml` or `quality.yml`.
2. Deduplicate `ci.yml` / `quality.yml` (one lint job + one test job).
3. Either restore nightly scripts + wire `slo_policy` / `observability_metrics`, or trim `nightly-drift.yml` until scripts land.
4. Tighten `pyproject.toml` ruff/mypy; fail CI on regression.
5. Consider `uv sync --frozen` in CI if `uv.lock` remains canonical.

## WP6 applied (branch `wp6/quality`, 2026-05-30)

- **Ruff:** `select = E,F,I,B,UP,SIM,RUF` (not full strict: no ANN/PTH/C90/D/…).
- **Mypy:** staged stricter (`strict_optional`, `warn_unused_ignores`, …); `disallow_untyped_defs` still false; `warn_return_any` still false.
- **Pytest:** `ci.yml` + `quality.yml` run `pytest`; `test_meta_integration.py` ignored via `addopts` + `collect_ignore` in `conftest.py`.
- **Silent-fail:** 8 `except: pass` in `src/` resolved; 3 `except Exception` in `_envelopes.py` → `OtaskAPIError`.
- **Tests:** 658 collected / 658 passed (excluding live meta integration script).
