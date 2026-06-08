# Pre-client audit — oTask MCP (v1.6.0 + post-1.6.0 hardening)

**Дата:** 2026-06-03  
**Workspace для live-тестов:** `test_space_2` — `dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e` (team_id 15125)  
**Репозиторий:** `X:\Cursor\otask-mcp`

---

## 1. Покрытие API после Part 1 / Coverage after Part 1

| Метрика | Значение |
|--------|----------|
| Эндпоинты в каталоге | **242** |
| Сопоставлено с MCP (эвристика + aliases `generate_coverage_matrix.py`) | **230 (95.0%)** |
| Осталось UNMAPPED в матрице | **0** |
| Намеренно без tool (auth/account/onboarding) | **12** |
| Инструментов MCP (full profile, `otask_*` в server) | **~264** (+~40 к 224 на v1.6.0) |
| Тесты `pytest -q` | **742+** (зелёные) |
| `ruff` / `mypy` | clean |

### Что добавлено (~45 tools, модуль `post160_gaps.py`)

- **Проекты:** grouped-by-manager, import, change-position, move-kanban, files summary, boards reorder, media download/upload/rename/bulk, notes reorder/pin/PDF, applications widget CRUD, bulk task/payment destroy, project payment update  
- **Задачи:** per-task custom fields attach/set/detach, option PATCH, check change-status, parent search, file delete, interval CRUD, calendar load-more, tasks import, temp upload  
- **Workspace/teams:** team requests list/accept/cancel, workspace create/update/destroy/leave, workspaces reorder, panel summary  
- **Прочее:** article children, payments members, storage bulk download-generate  

### Что остаётся без отдельного tool (и почему)

| Категория | Примеры | Причина |
|-----------|---------|--------|
| Auth / аккаунт | `auth/login`, `remove-account`, `users/pictureUpdate` | MCP использует env-auth; вне scope агента |
| Onboarding analytics | `/analytics/1`, `/analytics/2` | Не agent-facing |
| Дубли UI-маршрутов | `GET …/projects/all`, `…/list` | Покрыто `otask_projects_list` → `panel/projects` |
| Метод в каталоге ≠ код | `PUT …/files/get`, `PUT …/files/upload` | Реализация: `POST …/files/get`, `POST …/files/upload` |
| Низкий приоритет | `GET /me`, часть `members/list` | Частично `otask_auth_status`, `otask_members_list` |

Полная матрица: [`docs/coverage-matrix.md`](coverage-matrix.md).

---

## 2. Live smoke — test_space_2 / Part 2

**Скрипт:** `python scripts/live_smoke_test_space_2.py`  
**Отчёт:** [`docs/live-smoke-test_space_2-2026-06-03.md`](live-smoke-test_space_2-2026-06-03.md)  
**Прогон (UTC):** 2026-06-03 17:28 · workspace `test_space_2` (`dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e`)

### Итог прогона

| Метрика | Значение |
|---------|----------|
| **Всего шагов** | 37 |
| **OK** | **32** |
| **Fail** | **0** |
| **Skip** | **5** (plan limits + повторный project_delete) |
| **`otask_task_complete`** | **verified** — `resolved_board_column_id=303996` |
| **Cleanup** | **4/5 OK** — `project_delete` skip (уже удалён, HTTP 404) |

### Pass / fail по доменам

| Domain | OK | Fail | Skip |
|--------|---:|---:|---:|
| workspace | 5 | 0 | 0 |
| projects | 4 | 0 | 3 |
| tasks | 8 | 0 | 0 |
| crm | 4 | 0 | 0 |
| finance | 2 | 0 | 0 |
| clients | 0 | 0 | 1 |
| kb | 3 | 0 | 0 |
| storage | 1 | 0 | 0 |
| discovery | 1 | 0 | 0 |
| cleanup | 4 | 0 | 1 |

### Что исправлено (2026-06-03, повторный прогон)

| Область | Было | Стало |
|---------|------|--------|
| Smoke script | slug не извлекался из envelope; неверный `call_batch` (`tool`/`arguments`); `board_snapshot` без `board` | `_extract_identifier`, `tool_name`/`args`, skip boards по plan, `board_column_id` для `task_move` |
| MCP `otask_task_create` | slug только в `data.task.slug` не попадал в `task_slug` | `extract_created_task_identity()` в augment |
| MCP `otask_call_batch` | нет поля `ok` → smoke «unknown» | добавлено `ok: errors == 0` |
| finance smoke | 422 без `type` | `type="expense"` + уникальное имя категории |
| discovery | fail | **OK** |
| tasks chain | 1 шаг | **8 шагов** (patch, complete, subtask, move, comments, archive) |

### Skip (не баг MCP)

- **projects / boards*** — 404 plan «Feature unavailable» (kanban на тарифе test_space_2).
- **clients** — 404 plan → использовать **otask_crm_company**.
- **cleanup / project_delete** — 404 если проект уже удалён в cleanup-цепочке.

### Наблюдения по API / MCP

- **DELETE / destroy:** cleanup OK для задач, KB, CRM, платежей; project — skip при повторном destroy.
- **`otask_task_complete`:** live OK, **`_meta.resolved_board_column_id`** зафиксирован в отчёте smoke.
- **Custom fields (CRM):** **4/4 OK**.

### Команда для повтора

```powershell
cd X:\Cursor\otask-mcp
# OTASK_* из Cursor MCP (см. user-otask env)
python scripts/live_smoke_test_space_2.py
```

---

## 3. Top 10 улучшений перед демо клиенту

| # | Impact | Улучшение |
|---|--------|-----------|
| 1 | ~~Критично~~ **Done** | `otask_call_batch` — формат `tool_name`/`args` + поле `ok` в ответе |
| 2 | ~~Критично~~ **Done** | `category_create` — `type=expense` в smoke |
| 3 | ~~Критично~~ **Done** | `otask_task_complete` live: `resolved_board_column_id` проверен |
| 4 | Высокий | Стабильный cleanup проектов (404 на destroy) + отчёт slug |
| 5 | Высокий | Документировать plan limits: boards, clients → CRM company |
| 6 | Высокий | Cookbook: `ws_slug` = UUID; `otask_workspace_resolve(query=...)` |
| 7 | Средний | Синхронизировать coverage scanner с alias-таблицей |
| 8 | Средний | CRM live: round-trip `custom_fields` + `inn` (smoke CRM OK — расширить) |
| 9 | Средний | Consolidated vs atomic tools — сократить дубли |
| 10 | Низкий | Bump **1.6.1** после зелёного повторного smoke |


## 4. Go / No-Go

| Критерий | Статус |
|----------|--------|
| Unit/integration tests green | **Go** (737) |
| Lint / types | **Go** |
| Catalog coverage ≥85% | **Go** (89.3%) |
| Live smoke test_space_2 | **Go** — **32 OK / 0 fail / 5 skip** (2026-06-03 17:28 UTC) |
| Destructive guardrails + `otask_task_complete` | **Go** — live `resolved_board_column_id` подтверждён |
| Smoke cleanup | **Go** — 4/5; project_delete skip при idempotent 404 |

### Рекомендация

**Go** для внутренней QA и agent-facing MCP на `test_space_2`: workspace, tasks (полная цепочка), CRM, finance, KB, storage, discovery batch.  
**Conditional Go** для клиентского demo **kanban boards + clients module** — на текущем тарифе test_space_2 эти домены **skip** (plan 404), использовать CRM company вместо clients.

---

## 5. Краткое резюме (RU)

Повторный live-smoke на **test_space_2**: **32 OK / 0 fail / 5 skip** (37 шагов). Исправлены smoke-скрипт (slug, batch, boards skip, finance payload) и MCP (`task_slug` из `data.task`, `call_batch.ok`). Цепочка tasks — **8 шагов**, `otask_task_complete` с **`resolved_board_column_id`**. Skip только plan limits (boards, clients) и idempotent project_delete.

**Coverage push (2026-06-03):** матрица **230/242 mapped**, **0 UNMAPPED**, **12 intentional** (auth/login/register/logout/reset, remove-account, analytics 1–2, password/avatar/partner/subscribes). Scanner: aliases `panel/projects`↔`projects/all|list`, `roleSlug`↔`role_slug`, `PUT`↔`POST` для task files, comment `PATCH`↔`POST`. Новый tool: `otask_crm_tasks_bulk_delete`.

---

## 6. Blockers для устранения

- Выдать/подтвердить **OTASK_*** env для `test_space_2` в shell или `.env` (в Cursor MCP: user/password/base URL; **нет** `OTASK_API_TOKEN`, **нет** default ws_slug в config — задавать вручную или `OTASK_DEFAULT_WS_SLUG`)
- Если cleanup падает с **404/405** — зафиксировать slug в smoke-отчёте и удалить вручную в UI
- Исправить **otask_call_batch** и **payment category_create** payload; перепроверить **task slug** extraction после create
- Решение: bump **1.6.1** vs оставить **1.6.0** + `[Unreleased]` после успешного повторного smoke

---

## Coordinator summary (EN)

| Item | Value |
|------|-------|
| Part 1 tools added | **~40** (224 → **264** `otask_*`) |
| Coverage | **230/242 (95.0%)**, **0** Phase 2 gaps, **12** intentional |
| Tests | **742+** green |
| Part 2 smoke | **32 OK / 0 fail / 5 skip** on `test_space_2` (2026-06-03 17:28 UTC) |
| Smoke report | `docs/live-smoke-test_space_2-2026-06-03.md` |
| PRE-CLIENT-AUDIT | `docs/PRE-CLIENT-AUDIT.md` |
| Run smoke | `python scripts/live_smoke_test_space_2.py` |

------------------

## Расширенный E2E прогон (test_space_2)

**Дата:** 2026-06-03  
**Скрипт:** `python scripts/comprehensive_live_test_space_2.py`  
**Отчёт:** [`LIVE-E2E-test_space_2-2026-06-03.md`](LIVE-E2E-test_space_2-2026-06-03.md)

| Метрика | Значение |
|---------|----------|
| Шагов | 63 |
| OK | 56 |
| Fail | 0 |
| Skip | 7 |
| Tools live | 50 / 274 |

Сценарии: A (брендинг-проект), B (операционка), C (cleanup), extra read-only probes.
Сравнение с коротким smoke: 32 OK / 5 skip / 0 fail (37 шагов).
