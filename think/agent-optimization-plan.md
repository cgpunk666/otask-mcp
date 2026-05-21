# План оптимизации otask MCP для агентных сценариев

Универсальный roadmap улучшения **otask-mcp** для любых workspace, пользователей и MCP-клиентов (Cursor, Claude Desktop, OpenClaw и др.).

**Версия документа:** 1.0  
**Целевой релиз MCP:** v0.7.x+  
**Связанные документы:** [cookbook.md](./cookbook.md), [enterprise-roadmap.md](./enterprise-roadmap.md), [coverage-report.md](./coverage-report.md)

---

## 1. Зачем это нужно

Сейчас сервер предоставляет **~149 typed tools** — полное покрытие oTask API. Для людей это плюс; для LLM-агентов типичные проблемы:

| Проблема | Симптом у агента |
|----------|------------------|
| Tool noise | Выбирает `otask_tasks_list` вместо compact, тянет сотни KB raw JSON |
| Много round-trips | 8–12 вызовов на один вопрос «что у исполнителя X?» |
| Неполный compact | `column: null`, `count` = размер страницы, а не total |
| Неочевидные фильтры | `performer` возвращает задачи без этого исполнителя в списке |
| Нет агрегации | Нет digest/overview/tree — только низкоуровневый CRUD |
| Workspace-agnostic gaps | Агент не знает `ws_slug`, member id, board column id |

**Цель оптимизации:** сохранить полный API surface для power users, добавить **agent-first слой** — меньше вызовов, меньше токенов, предсказуемые сценарии **в любом workspace**.

---

## 2. Принципы (multi-tenant)

1. **Backward compatible** — существующие `otask_*` tools не удаляем; новые composite tools добавляем поверх.
2. **Workspace via config, not hardcode** — `OTASK_DEFAULT_WS_SLUG` опционален; все tools принимают `ws_slug` с fallback на env.
3. **Resolve by name** — человекочитаемые имена (member, project, board, column) резолвятся в id на стороне MCP.
4. **Bounded fetch** — auto-pagination только с `max_items` / `max_pages` (защита от timeout на больших workspace).
5. **Explicit semantics** — фильтры документированы; где API «широкий» — `strict_*` post-filter на MCP.
6. **Profiles over megapayload** — каждый пользователь включает нужный `OTASK_TOOL_PROFILE`, не весь каталог.

---

## 3. Матрица сценариев

### Read-сценарии

| ID | Запрос пользователя | Сейчас (типично) | Целевой tool | Вызовов |
|----|---------------------|------------------|--------------|---------|
| R1 | «Задачи исполнителя X» | members_list → tasks_compact_list × N | `otask_tasks_for_member` | 1–2 |
| R2 | «Доска проекта Y» | projects → boards → board_tasks | `otask_board_snapshot` | 1 |
| R3 | «Эпик и подзадачи» | task_get (большой JSON) | `otask_task_tree` | 1 |
| R4 | «Просрочки / без исполнителя» | full list + ручной разбор | `otask_tasks_digest` | 1 |
| R5 | «Обзор workspace» | statistics + несколько list | `otask_workspace_overview` | 1 |
| R6 | «Найди задачу про …» | search / grep по list | `otask_search` | 1 |
| R7 | CRM: воронка / сделки | crm_deals_list × pages | `otask_crm_pipeline_snapshot` | 1 |
| R8 | KB: структура статей | raw_request / search | `otask_kb_tree` | 1 |

### Write-сценарии

| ID | Запрос пользователя | Сейчас | Целевой tool | Вызовов |
|----|---------------------|--------|--------------|---------|
| W1 | «Создай задачу в проекте P» | нужны board_id, column_id | `otask_task_create_simple` | 1 |
| W2 | «Перенеси в колонку „В работе“» | move + ids | `otask_task_move` | 1 |
| W3 | «Назначь на Maria» | update + user_id | `otask_task_assign` | 1–2 |
| W4 | «Комментарий к задаче» | comment_create | без изменений (уже ок) | 1 |

### Диаграмма целевой архитектуры

```mermaid
flowchart TB
  Agent[MCP Agent]

  subgraph layer_scenario [Scenario layer NEW]
    Resolve[otask_member_resolve]
    ForMember[otask_tasks_for_member]
    BoardSnap[otask_board_snapshot]
    Tree[otask_task_tree]
    Digest[otask_tasks_digest]
    Overview[otask_workspace_overview]
    Search[otask_search]
  end

  subgraph layer_compact [Compact layer EXISTS]
    CompactList[otask_tasks_compact_list]
    CompactDeal[otask_crm_deals_compact_list]
  end

  subgraph layer_raw [Raw layer EXISTS]
    TasksList[otask_tasks_list]
    TaskGet[otask_task_get]
    RawReq[otask_raw_request]
  end

  subgraph api [oTask API]
    REST["/api/v1/ws/{ws_slug}/..."]
  end

  Agent --> layer_scenario
  Agent --> layer_compact
  Agent -. debug only .-> layer_raw
  layer_scenario --> layer_compact
  layer_scenario --> api
  layer_compact --> api
  layer_raw --> api
```

---

## 4. Фазы реализации

### Фаза 0 — Quick wins (3–5 дней)

Изменения только в MCP-слое, без новых endpoint oTask API.

| # | Задача | Модули | Результат |
|---|--------|--------|-----------|
| 0.1 | **MCP server instructions** — когда использовать compact vs raw | `server.py`, metadata | Агент реже вызывает `tasks_list` |
| 0.2 | **Column mapping** — `board_column_id` → name через cache досок | `server.py`, `tools/projects.py` | `column` не null в compact |
| 0.3 | **Pagination meta** — `total`, `page`, `last_page`, `has_more` | `server.py` | Понятная пагинация без догадок |
| 0.4 | **Internal `fetch_pages()`** — helper с `max_items` / `max_pages` | `client.py` или `server.py` | Основа для composite tools |
| 0.5 | **Docstring policy** — в raw list: «prefer compact; debug only» | `tools/tasks.py` | Self-documenting tools |
| 0.6 | **Default ws_slug** — везде fallback на `OTASK_DEFAULT_WS_SLUG` | `config.py`, registrars | Меньше обязательных параметров |

**Acceptance:** типовой запрос R1 без новых tools — ≤ 4 MCP-вызова (было 8–12).

---

### Фаза 1 — Scenario tools (1–2 недели)

Новые composite tools. Старые не трогаем.

#### `otask_member_resolve`

Резолв человека в workspace.

```json
{
  "query": "maria@company.com",
  "ws_slug": null
}
```

**Output:** `{ "user_id", "full_name", "email", "matches": [] }` — при неоднозначности несколько `matches`.

#### `otask_tasks_for_member`

Задачи исполнителя (сценарий R1).

| Параметр | Описание |
|----------|----------|
| `performer` | user_id или строка → через resolve |
| `project` | id / slug / name (optional) |
| `board` | id / slug / name (optional) |
| `open_only` | исключить завершённые колонки |
| `strict_performer` | только задачи, где user в `performers` |
| `max_items` | cap (default 200) |
| `include_subtasks` | bool |

**Output:**

```json
{
  "performer": { "id", "name" },
  "total": 42,
  "items": [ "...compact task..." ],
  "by_project": { "Project A": 12 },
  "by_column": { "In Progress": 5 },
  "overdue": [ "...compact task..." ]
}
```

#### `otask_board_snapshot` (R2)

Одна доска проекта: колонки + задачи (compact), опционально фильтр по исполнителю.

#### `otask_task_tree` (R3)

Эпик + подзадачи до `depth`, счётчики open/done, compact nodes.

#### `otask_tasks_digest` (R4)

Секции: `overdue`, `due_this_week`, `no_performer`, `in_review`, `stale` (N дней без update). Лимит на секцию.

#### `otask_workspace_overview` (R5)

Members (compact), projects (by status/folder если API отдаёт), task count estimates, pinned projects.

**Acceptance:** R1–R3 — ≤ 3 вызова, payload < 30 KB.

---

### Фаза 2 — Tool surface & profiles (1 неделя)

| Действие | Описание |
|----------|----------|
| Новые профили | `ops` (tasks+projects+members), `crm`, `finance` — расширить beyond tasks-only/crm-only |
| `OTASK_TOOL_EXCLUDE` | документировать типовые exclude-листы per profile |
| **`docs/agent-scenarios.md`** | 1 страница: сценарий → tool → пример params |
| Deprecate in docstring | `otask_task_list_get_more` если покрыт snapshot/tree |
| README section | «Agent operators: choose your profile» |

**Acceptance:** в типовом Cursor-конфиге ≤ 40 tools при профиле `ops`.

---

### Фаза 3 — Enrichment & API gaps (2–3 недели)

| # | Задача | Зависимость |
|---|--------|-------------|
| 3.1 | `strict_performer` post-filter | исследование семантики API `performer=` |
| 3.2 | `otask_kb_tree` | typed wrapper или guarded raw для `/articles` |
| 3.3 | Column resolver cache (TTL) | board fetch при первом compact |
| 3.4 | Write helpers W1–W3 | resolve project/board/column/member by name |
| 3.5 | Top-10 typed wrappers из `covered_raw_only` | по coverage-report |

---

### Фаза 4 — Quality & observability (parallel)

Из [enterprise-roadmap.md](./enterprise-roadmap.md):

- Contract / golden tests для scenario tools
- P95 latency budget: composite ≤ 3 sequential API calls
- Opt-in `OTASK_LOG_TOOL_USAGE` для понимания реального usage
- CI artifact `contract-report.json`

---

## 5. Улучшения существующего compact-слоя

Без новых tools — правки `_compact_task` и response wrapper.

### 5.1 Поля compact task (target schema)

```json
{
  "id": 12345,
  "slug": "uuid",
  "title": "Task name",
  "end_at": "2026-05-20T...",
  "status": { "id": 100, "name": "Open" },
  "column": { "id": 295228, "name": "In Progress" },
  "performers": [{ "id": 10977, "name": "Maria K." }],
  "project": { "id": 34635, "name": "Website Redesign" },
  "parent_id": null,
  "priority": { "id": 2, "name": "High" },
  "url": "https://..."
}
```

### 5.2 Pagination wrapper (target)

```json
{
  "items": [],
  "pagination": {
    "page": 1,
    "per_page": 20,
    "total": 144,
    "last_page": 8,
    "has_more": true
  }
}
```

Сейчас `count` = `len(items)` — **вводит агента в заблуждение**.

### 5.3 Фильтр `performer`

Документировать в tool description:

| Режим | Поведение |
|-------|-----------|
| API default | как отдаёт oTask (может включать связанные задачи) |
| `strict_performer=true` (новый param) | MCP оставляет только tasks где user_id ∈ performers |

---

## 6. Конфигурация per deployment

Каждый пользователь / команда настраивает **свой** env — без правок кода.

### Минимальный конфиг

```env
OTASK_USER=user@example.com
OTASK_PASSWORD=***
OTASK_BASE_URL=https://api.otask.ru
OTASK_DEFAULT_WS_SLUG=<uuid-workspace>   # optional, снижает friction
```

### Профили по роли

| Роль | `OTASK_TOOL_PROFILE` | Типичные сценарии |
|------|----------------------|-------------------|
| Task triage / dev | `tasks-only` | R1, R3, W1–W3 |
| PM / координация | `projects-only` | R2, R5 |
| Sales / CRM | `crm-only` | R7 |
| Универсальный ассистент | `full` | всё (больше noise) |
| Операционный агент (рекомендуется) | `ops` *(new)* | R1–R6, W1–W3 |

### Точечная настройка

```env
OTASK_TOOL_INCLUDE=otask_search,otask_workspace_overview
OTASK_TOOL_EXCLUDE=otask_tasks_list,otask_kanban_tasks
OTASK_ENABLE_RAW_REQUEST=0
```

Raw request — только для аудита и endpoint'ов без typed wrapper.

---

## 7. Рекомендации для MCP-клиентов

Универсальные правила (можно копировать в `.cursor/rules`, `CLAUDE.md`, system prompt):

1. **Read tasks:** `otask_tasks_compact_list` или scenario tools — **не** `otask_tasks_list`.
2. **Member by name:** сначала `otask_member_resolve`, потом фильтр по `user_id`.
3. **Board view:** `otask_board_snapshot`, не цепочка project → board → tasks.
4. **Epic drill-down:** `otask_task_tree`, не полный `otask_task_get` без необходимости.
5. **Pagination:** смотреть `pagination.total`, не `count`.
6. **`ws_slug`:** omit если задан `OTASK_DEFAULT_WS_SLUG`.

---

## 8. Метрики успеха

| Метрика | Baseline (оценка) | Target |
|---------|-------------------|--------|
| MCP calls на R1 | 8–12 | ≤ 3 |
| Payload на R1 | до 200 KB | ≤ 30 KB |
| MCP calls на R2 | 3–4 | 1 |
| MCP calls на R3 | 1× large get | 1× compact tree |
| Wrong tool rate (`tasks_list`) | частый | < 5% (с instructions) |
| `column` populated в compact | часто null | > 95% на board tasks |
| Time to first useful answer (agent) | — | −60% |

---

## 9. Anti-goals (что не делаем)

- **Не удаляем** raw/low-level tools — нужны для debug и редких полей API.
- **Не меняем** oTask API — только MCP-адаптация и агрегация.
- **Не hardcode** workspace/project/member — всё через params + env.
- **Не auto-fetch без cap** — риск timeout на enterprise workspace с 10k+ tasks.
- **Не ломаем** `OTASK_TOOL_PROFILE=full` — default остаётся backward compatible.

---

## 10. Backlog (приоритет)

| P | Item | Фаза | Сценарий |
|---|------|------|----------|
| P0 | `otask_member_resolve` | 1 | R1, W3 |
| P0 | `otask_tasks_for_member` | 1 | R1 |
| P0 | Fix column + pagination meta | 0 | all compact |
| P0 | MCP server instructions | 0 | all |
| P1 | `otask_board_snapshot` | 1 | R2 |
| P1 | `otask_task_tree` | 1 | R3 |
| P1 | Profile `ops` | 2 | config |
| P1 | ~~`docs/agent-scenarios.md`~~ ✅ | 2 | DX |
| P2 | `otask_tasks_digest` | 1 | R4 |
| P2 | `otask_workspace_overview` | 1 | R5 |
| P2 | `otask_search` (unified) | 3 | R6 |
| P2 | Write helpers W1–W3 | 3 | W1–W3 |
| P3 | `otask_kb_tree` | 3 | R8 |
| P3 | `otask_crm_pipeline_snapshot` | 3 | R7 |

---

## 11. Связь с существующей документацией

| Документ | Роль |
|----------|------|
| [cookbook.md](./cookbook.md) | Примеры вызовов **сегодня** (low-level) |
| [agent-scenarios.md](./agent-scenarios.md) | Маршрутизация сценариев для **агентов** (сейчас + planned) |
| **agent-optimization-plan.md** (этот файл) | Roadmap **завтра** (scenario-first) |
| [enterprise-roadmap.md](./enterprise-roadmap.md) | SLO, CI, release governance |
| [coverage-report.md](./coverage-report.md) | Какие API ещё только через raw |
| [tool-inventory.md](./tool-inventory.md) | Полный список 149 tools |

После реализации фазы 1 обновить cookbook: scenario tools первыми, legacy — в секции «Advanced / debug».

---

## 12. Критерии готовности релиза v0.7

- [ ] Фаза 0 полностью в main + tests
- [ ] Минимум 4 scenario tools: resolve, tasks_for_member, board_snapshot, task_tree
- [ ] Golden contract tests на synthetic + optional live smoke
- [ ] README: секция «For AI agents»
- [x] `docs/agent-scenarios.md` опубликован
- [ ] Backward compatible: все 149 legacy tools на profile `full`

---

*Документ предназначен для тиражирования: любой пользователь otask-mcp настраивает env под свой workspace и профиль, без форка и без привязки к конкретной организации.*
