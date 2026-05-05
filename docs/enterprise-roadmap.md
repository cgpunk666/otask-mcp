# Enterprise-prod roadmap (actionable plan)

Цель: довести `otask-mcp` до уровня enterprise-prod с предсказуемой надежностью, управляемыми релизами, наблюдаемостью и безопасностью без регрессий для текущих интеграций.

## Scope и принципы

- Scope: MCP server, transport (stdio), typed tools, auth/session layer, CI/CD, release governance, incident operations.
- Out of scope (для этого плана): изменение бизнес-логики самого oTask API.
- Принципы:
  - *Safety by default*: небезопасные возможности выключены по умолчанию.
  - *Evidence-driven quality*: каждое требование подтверждается тестами/метриками.
  - *Backward compatibility first*: несовместимые изменения только через контролируемый процесс.

## Целевые SLO/SLA (к концу Wave 3)

- Availability (сервер + критичные инструменты): **99.9%** за 30 дней.
- Error budget: **<= 43 мин/мес** недоступности.
- P95 latency:
  - lightweight read tools: **<= 800ms**
  - write tools: **<= 2.5s**
- Unhandled exceptions: **0** в production релизе.
- Failed releases requiring rollback: **< 5%** за квартал.

---

## Wave 1 — Foundation hardening (2–3 недели)

Фокус: reliability gates, базовая контрактная защита, preflight совместимости, безопасные defaults.

### 1) Reliability gates (минимальный gate-set)

Deliverables:

- Обязательные CI-gates для merge в main:
  - `pytest -q`
  - `ruff check .`
  - `mypy src/otask_mcp`
  - `python -m pip wheel . --no-deps`
- Coverage gate для критических модулей (`auth`, `transport`, `error taxonomy`, `tool registry`) — минимум **80% line coverage**.
- Smoke gate:
  - `scripts/smoke_otask.py` (missing-credential safe-fail + valid-env happy path)
  - `scripts/live_contract_smoke.py` (feature-gated endpoints отдельно маркируются как expected).

Measurable criteria:

- 100% PR проходят все обязательные gates до merge.
- Flaky test rate < 2% за 2 недели.

### 2) Contract testing strategy (v1)

Deliverables:

- Ввести 3 слоя контрактных тестов:
  - **Local schema contracts**: проверка формата входов/выходов инструментов.
  - **Golden response contracts**: стабильные snapshot/fixtures для ключевых read tools.
  - **Live compatibility smoke**: низкорисковые live проверки against oTask.
- Категоризация endpoint outcomes:
  - `pass`
  - `expected_feature_unavailable`
  - `unexpected_failure`
- Отчёт в CI artifacts: `contract-report.json`.

Measurable criteria:

- 0 неожиданных breaking changes в tool output schema на main.
- 100% критичных инструментов (top 20 по использованию) покрыты local contract tests.

### 3) Capability preflight matrix

Deliverables:

- Документированный capability matrix: feature → required plan/module/permission → fallback behavior.
- Preflight checker перед live-сценариями:
  - определяет, что доступно в workspace;
  - помечает недоступные функции как `feature_unavailable` без hard-fail всего прогона.
- Публикация матрицы в `docs/capability-preflight-matrix.md` (или секцией в docs, если отдельный файл не нужен).

Measurable criteria:

- Preflight coverage для всех premium/optional функций = 100%.
- Снижение ложных инцидентов «endpoint broken» из-за feature-gating как минимум на 70%.

### 4) Security controls baseline

Deliverables:

- Подтвердить secure defaults:
  - `OTASK_ENABLE_RAW_REQUEST=0` по умолчанию.
  - redaction токенов/секретов в ошибках и логах.
- Добавить security regression tests:
  - secret leakage tests (logs/errors).
  - raw request guard tests.
- Dependency scanning в CI (pip-audit или эквивалент).

Measurable criteria:

- 0 критичных secret leaks в CI тест-пакете.
- 0 unresolved high/critical dependency vulnerabilities перед release.

### Definition of Done (Wave 1)

- Все deliverables реализованы и включены в CI.
- Merge blocked при провале reliability/contract/security gates.
- Есть базовый артефакт контрактного отчёта и capability preflight.

---

## Wave 2 — Operability and release governance (3–4 недели)

Фокус: наблюдаемость, воспроизводимые релизы, policy по совместимости.

### 1) Observability / logging

Deliverables:

- Structured logging (JSON) с correlation fields:
  - `request_id`, `tool_name`, `workspace_slug`, `endpoint`, `duration_ms`, `result_class`.
- Log levels policy:
  - INFO — бизнес-события и успешные вызовы high-level.
  - WARN — recoverable деградации.
  - ERROR — user-visible failures.
- Базовые runtime метрики:
  - request count/rate
  - success/failure ratio
  - latency histogram (p50/p95/p99)
  - auth refresh/retry counters.
- Error taxonomy dashboards/queries (по `error_code`).

Measurable criteria:

- >= 95% запросов имеют `request_id` и `tool_name` в логе.
- MTTR по повторяемым operational incidents сокращен минимум на 30%.

### 2) CI/CD release policy

Deliverables:

- Release train:
  - `main` → release candidate tag (`vX.Y.Z-rcN`) → stable tag (`vX.Y.Z`).
- SemVer enforcement:
  - patch: bugfix/no contract break.
  - minor: backward-compatible additions.
  - major: approved breaking changes only.
- Required checks перед stable release:
  - reliability + contract + security gates
  - wheel build/install smoke
  - changelog validation
- Signed artifacts / provenance (если инфраструктура позволяет).

Measurable criteria:

- 100% релизов проходят единый checklist.
- Time-to-release (от merge freeze до stable tag) <= 1 рабочий день.

### 3) Backward compatibility policy

Deliverables:

- Policy документ:
  - что считается breaking change (tool rename/remove, schema field removal/type change, error_code semantics change);
  - deprecation window (минимум 2 minor релиза);
  - required migration notes.
- Compatibility test suite:
  - проверка, что существующие tool signatures и обязательные output fields сохраняются.
- API surface inventory с versioned snapshot.

Measurable criteria:

- 0 незапланированных breaking changes в stable релизах.
- 100% deprecations имеют warning + срок удаления + migration path.

### Definition of Done (Wave 2)

- Структурированные логи и базовые метрики доступны.
- Release policy и compatibility policy приняты и применяются в CI.
- Для каждого релиза есть machine-readable quality evidence (artifacts).

---

## Wave 3 — Enterprise readiness and incident excellence (4–6 недель)

Фокус: SLO-driven operations, incident response, resilience drills.

### 1) Incident response framework

Deliverables:

- Incident severity model (SEV1/SEV2/SEV3) + критерии.
- On-call runbook:
  - triage flow
  - rollback flow
  - customer communication template
  - postmortem template (blameless, action items with owners/dates).
- Incident tooling integration:
  - alert routing
  - status channel
  - escalation ladder.

Measurable criteria:

- MTTA (mean time to acknowledge):
  - SEV1 <= 10 min
  - SEV2 <= 30 min
- 100% SEV1/SEV2 инцидентов имеют постмортем в течение 5 рабочих дней.

### 2) Reliability gates (advanced)

Deliverables:

- Soak tests (длительные прогоны) для auth/session reuse и retry paths.
- Chaos/Failure-injection сценарии:
  - network timeout spikes
  - rate-limit bursts
  - partial upstream outages.
- Error-budget policy:
  - если budget burn > 50% в середине периода — freeze на risky changes.

Measurable criteria:

- No regression в availability после chaos drills.
- Retry-success rate при transient failures >= 90%.

### 3) Security controls (advanced)

Deliverables:

- Threat model для MCP server surface (credential handling, raw request misuse, logging exfiltration).
- Periodic secret scanning (pre-commit + CI).
- Security review gate для:
  - новых write-инструментов;
  - изменений auth flow;
  - расширения raw request scope.

Measurable criteria:

- 100% high-risk changes проходят security review.
- 0 known critical findings старше 30 дней.

### Definition of Done (Wave 3)

- Достижение целевых SLO/latency/error-budget на 2 последовательных monthly окнах.
- Incident response процесс отработан минимум на 2 game day exercises.
- Enterprise-prod readiness sign-off (engineering + security + product owner).

---

## Cross-wave capability preflight matrix (актуальное состояние для v0.6.2)

Ниже зафиксирован рабочий baseline для текущего состояния репозитория и типового workspace-профиля:

- Capability: Kanban board operations
  - Requires: kanban module / board access
  - Preflight check: board list доступен и не пуст
  - Fallback: вернуть `feature_unavailable` + подсказка на list-only flow
- Capability: CRM deals/funnels
  - Requires: CRM module
  - Preflight check: funnels endpoint доступен
  - Fallback: compact read-only response с пояснением
- Capability: Payments/finance
  - Requires: finance module + role permission
  - Preflight check: categories/list endpoint доступен
  - Fallback: disable write tools, сохранить read diagnostics
- Capability: Raw request
  - Requires: `OTASK_ENABLE_RAW_REQUEST=1` + explicit operator intent
  - Preflight check: env flag + path allowlist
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
