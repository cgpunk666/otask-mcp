# Enterprise-prod roadmap

Цель: довести `otask-mcp` до уровня enterprise-prod с предсказуемой надежностью, управляемыми релизами, наблюдаемостью и безопасностью без регрессий для текущих интеграций.

## Scope и принципы

- Scope: MCP server, transport (stdio), typed tools, auth/session layer, CI/CD, release governance, incident operations.
- Out of scope (для этого плана): изменение бизнес-логики самого oTask API.
- Принципы:
  - *Safety by default*: небезопасные возможности выключены по умолчанию.
  - *Evidence-driven quality*: каждое требование подтверждается тестами/метриками.
  - *Backward compatibility first*: несовместимые изменения только через контролируемый процесс.

## Current status: v0.8.3

- **160 tools**, 30 core
- **26 source files** (modular `tools/` domain modules + `_pagination.py`)
- CI: `ruff check`, `mypy`, `pip wheel`, import verification (`quality.yml`)
- Automatic retry with exponential backoff for 5xx/network errors
- Pagination helper with `auto_paginate` on 3 list tools
- Feature-gated endpoint handling (`feature_unavailable` error code)

---

## ✅ Wave 1 — Foundation hardening (DONE)

Completed deliverables:

- CI quality gates: `ruff check .`, `mypy src/otask_mcp`, `python -m pip wheel . --no-deps`, import check
- Secure defaults: `OTASK_ENABLE_RAW_REQUEST=0`, secret redaction in errors/logs
- Tool profile system: `full`, `tasks-only`, `crm-only`, `projects-only`, `ops` with include/exclude overrides
- Capability preflight: feature-gated endpoints return `feature_unavailable` without hard-fail
- Modular architecture: `server.py` → domain modules under `tools/`

## ✅ Wave 2 — Operability and release governance (DONE)

Completed deliverables:

- Structured tool inventory and classification
- Release governance: version consistency check (`pyproject.toml` + `__init__.py`), changelog validation
- Backward compatibility policy: no tool rename/remove, no schema field removal, deprecation windows
- CI workflow: `quality.yml` (lint + type-check + build + verify)

## ✅ Wave 3 — Reliability and resilience (IN PROGRESS)

Completed in v0.8.3:

- Automatic retry with exponential backoff + jitter for 5xx and network errors
- `OTASK_MAX_RETRIES` env var for retry tuning
- GET-only retry policy (non-idempotent writes not retried)
- Pagination helper (`_pagination.py`) with `auto_paginate` on list tools
- Source count: 26 files (up from 25)

Remaining:

- Incident response framework (SEV model, runbook templates)
- Chaos/failure-injection testing scenarios
- Error-budget policy and SLO monitoring
- Advanced security: threat model, periodic secret scanning

---

## Capability preflight matrix

Baseline для текущего состояния репозитория и типового workspace-профиля:

- **Kanban board operations**
  - Requires: kanban module / board access
  - Fallback: `feature_unavailable` + подсказка на list-only flow
- **CRM deals/funnels**
  - Requires: CRM module
  - Fallback: compact read-only response с пояснением
- **Payments/finance**
  - Requires: finance module + role permission
  - Fallback: disable write tools, сохранить read diagnostics
- **Raw request**
  - Requires: `OTASK_ENABLE_RAW_REQUEST=1` + explicit operator intent
  - Fallback: deny-by-default с безопасной ошибкой

---

## Governance cadence

- Weekly roadmap review (30 мин): прогресс по метрикам и блокерам.
- Bi-weekly quality report: flakiness, contract drift, vuln status, release lead time.
- Monthly operational review: SLO, incidents, action items, risk register.

## RACI (минимум)

- Engineering owner: реализация gates/tests/observability.
- Security owner: threat model, secret/vuln controls, security sign-off.
- Release owner: release checklist, tagging, rollback readiness.
- Product/PM owner: приоритизация waves и acceptance критериев.

## Exit criteria (enterprise-prod)

Считается достигнутым, когда:

- выполнены DoD Wave 1/2/3;
- SLO/latency/rollback метрики держатся 2 месяца подряд;
- есть формализованные compatibility и incident policies;
- каждый stable release сопровождается проверяемыми quality/security evidence.
