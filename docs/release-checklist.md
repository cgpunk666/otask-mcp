# Release checklist (private GitHub ready)

## Repo hygiene

- [ ] No secrets in tracked files (`.env`, logs, screenshots, etc.)
- [ ] `.env.example` exists and has placeholders only
- [ ] `README.md` includes install, env setup, smoke check, troubleshooting, security notes
- [ ] Tool-profile docs checked: migration-safe default `OTASK_TOOL_PROFILE=full`, scoped profiles (`tasks-only`/`crm-only`/`projects-only`/`ops`), and include/exclude override examples are accurate
- [ ] `docs/quickstart.md` updated
- [ ] `docs/client-config-examples.md` updated
- [ ] `docs/troubleshooting.md` updated

## Quality gates

- [ ] `python -m pytest -q` passes locally
- [ ] Smoke check tested in missing-credential mode
- [ ] Live contract smoke checked (`python scripts/live_contract_smoke.py --safe --output docs/live-contract-smoke-report.json`) and expected feature-gated 404s reviewed
  - Note: script now prints a concise human summary line and emits a JSON object report (instead of legacy bare list), including `preflight`, `checks`, `counts`, and `exit_code`.
- [ ] SLO policy gate checked (`python scripts/evaluate_slo_policy.py`) against `config/slo-policy.json`
- [ ] Release governance preflight passes (`python scripts/release_preflight.py --release-version <x.y.z>`)
- [ ] Release tag dry-run passes (`python scripts/release_tag.py`)
- [ ] Release tag applied only after verification (`python scripts/release_tag.py --apply`)
- [ ] CI artifacts reviewed: `docs/coverage-report.json`, `docs/coverage-report.md`, `docs/observability-report.json`, `docs/observability-report.md`, `docs/live-contract-smoke-report.json`, `docs/slo-evaluation-report.json`, `docs/release-preflight-report.json`, `docs/release-tag-report.json`
- [ ] Nightly drift workflow green (`.github/workflows/nightly-drift.yml`), drift summary reviewed: `docs/nightly-drift-summary.json` / `docs/nightly-drift-summary.md`
- [ ] Package install tested: `python -m pip install -e .`
- [ ] Scenario contract/perf gate checks reviewed (`tests/test_scenario_contracts.py`): compact contract fixtures, payload-size budgets, and call-budget guideline (R1 target <= 3 calls).

## Security gates

- [ ] `OTASK_ENABLE_RAW_REQUEST` remains disabled by default in all examples
- [ ] Raw request guard behavior covered by tests
- [ ] Error redaction tests pass

## Publication prep

- [ ] Project metadata/version reviewed in `pyproject.toml`
- [ ] Commit history clean and meaningful
- [ ] Tag/release notes drafted
- [ ] Default branch protected (if applicable)

## Branch migration (master -> main) on GitHub

Подготовка локально:

```bash
git checkout master
git checkout -b main
# или если main уже есть:
# git checkout main
```

Публикация `main` и переключение default branch в GitHub:

```bash
git push -u origin main
```

Далее в GitHub UI:
1. `Settings` -> `Branches` -> `Default branch` -> выбрать `main`.
2. Обновить branch protection rules для `main`.
3. Проверить CI triggers на `main`.
4. Не удалять `master`, пока не завершена миграция всех интеграций.
