# Enterprise-prod roadmap

> **Note (2026-06-03):** Shipped milestones are tracked in [CHANGELOG.md](../CHANGELOG.md) (see **v1.6.1** for post-1.6.0 gap closure). This roadmap remains a forward-looking plan.

Цель: довести `otask-mcp` до уровня enterprise-prod с предсказуемой надежностью, управляемыми релизами, наблюдаемостью и безопасностью без регрессий для текущих интеграций.

## Scope и принципы

- Scope: MCP server, transport (stdio), typed tools, auth/session layer, CI/CD, release governance, incident operations.
- Out of scope (для этого плана): изменение бизнес-логики самого oTask API.
- Принципы:
  - *Safety by default*: небезопасные возможности выключены по умолчанию.
  - *Evidence-driven quality*: каждое требование подтверждается тестами/метриками.
  - *Backward compatibility first*: несовместимые изменения только через контролируемый процесс.

## Current status: v2.0.0 ✅ RELEASED

- Shipped after **v1.9.1**: Wave 0 stabilization (registry dedup, CI, security docs), Wave 1 contracts (risk-priority ledger, static catalog snapshot, nightly drift, capability error semantics), Wave 1.x stretch (live probe, route-contract correction), Wave 3 agent-quality product (217 output schemas, MCP Resources, progress reporting, OTel tracing, agent workflows, job-to-be-done recipes). See [CHANGELOG.md](../CHANGELOG.md) for full details.
- **95% API catalog coverage** (230/242 endpoints — see [coverage-matrix.md](coverage-matrix.md))
- Domain modules under `tools/` (incl. `calendar.py`, `crm_tasks.py` + consolidated helpers)
- CI: `ruff check`, `mypy`, **`pytest`**, `pip wheel`, import verification, offline benchmark (`quality.yml`)
- Automatic retry with exponential backoff for 5xx/network errors
- Pagination helper with `auto_paginate` on list tools
- Feature-gated endpoint handling (`feature_unavailable` error code)
- Domain loading via `OTASK_TOOL_DOMAINS` env var
- Short descriptions toggle via `OTASK_SHORT_DESCRIPTIONS` env var
- Consolidated profile: 54 individual tools → 9 action-based tools
- Observability (Wave 5 partial): `OTASK_LOG_FORMAT`, MCP/HTTP health, `scripts/benchmark.py`

---

## ✅ Wave 1 — Foundation hardening (DONE)

Completed deliverables:

- CI quality gates: `ruff check .`, `mypy src/otask_mcp`, `python -m pip wheel . --no-deps`, import check
- Secure defaults: `OTASK_ENABLE_RAW_REQUEST=0`, secret redaction in errors/logs
- Tool profile system: `full`, `tasks-only`, `crm-only`, `projects-only`, `ops`, `consolidated` with include/exclude overrides
- Capability preflight: feature-gated endpoints return `feature_unavailable` without hard-fail
- Modular architecture: `server.py` → domain modules under `tools/`

## ✅ Wave 2 — Operability and release governance (DONE)

Completed deliverables:

- Structured tool inventory and classification
- Release governance: version consistency check (`pyproject.toml` + `__init__.py`), changelog validation
- Backward compatibility policy: no tool rename/remove, no schema field removal, deprecation windows
- CI workflow: `quality.yml` (lint + type-check + build + verify)

## ✅ Wave 3 — Reliability and resilience (DONE)

Completed in v0.8.3:

- Automatic retry with exponential backoff + jitter for 5xx and network errors
- `OTASK_MAX_RETRIES` env var for retry tuning
- GET-only retry policy (non-idempotent writes not retried)
- Pagination helper (`_pagination.py`) with `auto_paginate` on list tools

Completed in v0.9.0:

- Domain loading via `OTASK_TOOL_DOMAINS` for fine-grained tool filtering
- Short descriptions mode via `OTASK_SHORT_DESCRIPTIONS=1` for token budget control
- Consolidated tool profile reducing manifest size for constrained clients

Completed in v0.10.0:

- CRUD consolidation: 54 individual tools → 9 action-based consolidated tools

Completed in v0.10.1:

- Full regression suite verification (#1–#54 + misc)
- All finance, CRM, storage, client, member, task envelope fixes validated

Released as **v1.0.0** (2026-05-22).
- Three new consolidated modules: `consolidated_crm.py` (4 tools), `consolidated_finance_members.py` (2 tools), `consolidated_simple.py` (3 tools)
- Consolidated profile: 169 → 115 tools (38% reduction)
- Profile smoke tests added to release checklist

## ✅ Wave 4 — Token optimization and consolidation (DONE)

Completed in v0.9.0–v0.10.0:

- `OTASK_TOOL_DOMAINS` domain-based tool filtering
- `OTASK_SHORT_DESCRIPTIONS` toggle for truncated tool descriptions
- Consolidated profile with 9 action-based tools replacing 54 originals
- Token budget tracking in release governance

---

## Remaining: Wave 5 — Observability and operations

Partial in **v1.9.0:** structured JSON logging (`OTASK_LOG_FORMAT`), health endpoints (MCP + HTTP), offline benchmark in CI. Still open:

- Incident response framework (SEV model, runbook templates)
- Chaos/failure-injection testing scenarios
- Error-budget policy and SLO monitoring
- Advanced security: threat model, periodic secret scanning
- Broader observability hooks / metrics beyond logging + health
- Performance regression detection with baseline comparison (artifact upload is placeholder)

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
- **Consolidated tools**
  - Requires: `OTASK_TOOL_PROFILE=consolidated`
  - Fallback: full profile includes both original and consolidated tools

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

- выполнены DoD Wave 1–4;
- Wave 5 observability targets met (SLO, incidents, performance regression detection);
- SLO/latency/rollback метрики держатся 2 месяца подряд;
- есть формализованные compatibility и incident policies;
- каждый stable release сопровождается проверяемыми quality/security evidence.
