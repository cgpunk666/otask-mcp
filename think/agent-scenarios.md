# Agent scenarios: otask MCP

Краткий **scenario-first** гид для LLM-агентов. Описывает, **какой tool вызывать** под типовый запрос пользователя, в **любом workspace**.

> **Версия MCP:** v0.6.2 (текущая) · **Planned:** v0.7+ — см. [agent-optimization-plan.md](./agent-optimization-plan.md)  
> **Детальные CRUD-примеры:** [cookbook.md](./cookbook.md)  
> **Не дублирует** cookbook — здесь только маршрутизация и anti-patterns.

---

## 1. Золотые правила (прочитать первым)

| # | Правило |
|---|---------|
| 1 | **Read tasks →** `otask_tasks_compact_list`, **не** `otask_tasks_list` (raw только для debug). |
| 2 | **`ws_slug`** — опусти, если задан `OTASK_DEFAULT_WS_SLUG` в env MCP-сервера. |
| 3 | **Pagination:** смотри `data.meta` (total / last_page). Поле `count` = размер **текущей** страницы. |
| 4 | **`performer`** — фильтр API может быть «широким»; после выборки проверяй `performers[]` на задаче. |
| 5 | **Member id** — это `user_id` из `otask_members_list`, не путать с `member_id` pivot в custom fields. |
| 6 | **Project slug** — UUID из API (`slug` проекта), не display name. Имена ищи через `otask_projects_list(query=...)`. |
| 7 | **Board/column ids** — для create/move нужны числовые id; доски: `otask_project_boards_compact_list`. |
| 8 | **Не вызывай** `otask_raw_request`, если есть typed tool (см. [coverage-report.md](./coverage-report.md)). |

---

## 2. Bootstrap: workspace и контекст

### 2.1 Узнать доступные workspace

**Когда:** пользователь не указал workspace, `OTASK_DEFAULT_WS_SLUG` не задан.

| Шаг | Tool | Params |
|-----|------|--------|
| 1 | `otask_teams_list` | `{}` |

Из ответа возьми `ws_slug` нужной команды.

### 2.2 Проверить, что MCP жив

| Tool | Params |
|------|--------|
| `otask_health` | `{}` |

---

## 3. Индекс сценариев

| ID | Запрос пользователя | Сейчас (v0.6.2) | План (v0.7+) | Вызовов |
|----|---------------------|-----------------|--------------|---------|
| **R1** | Задачи исполнителя X | §4.1 | `otask_tasks_for_member` | 2–8 → 1 |
| **R2** | Доска проекта | §4.2 | `otask_board_snapshot` | 3 → 1 |
| **R3** | Эпик + подзадачи | §4.3 | `otask_task_tree` | 1 |
| **R4** | Просрочки / без исполнителя | §4.4 | `otask_tasks_digest` | 1–3 |
| **R5** | Обзор workspace | §4.5 | `otask_workspace_overview` | 2–4 → 1 |
| **R6** | Найти задачу / текст | §4.6 | `otask_search` | 1 |
| **R7** | CRM: воронка, сделки | §4.7 | `otask_crm_pipeline_snapshot` | 1–2 |
| **R8** | База знаний | §4.8 | `otask_kb_tree` | 1–2 |
| **W1** | Создать задачу | §5.1 | `otask_task_create_simple` | 2–4 |
| **W2** | Сменить колонку | §5.2 | (same + resolve) | 2 |
| **W3** | Назначить исполнителя | §5.3 | `otask_task_assign` | 2 |
| **W4** | Комментарий | §5.4 | — | 1 |

---

## 4. Read-сценарии

### 4.1 R1 — Задачи исполнителя X

**Примеры запросов:** «Что у Maria?», «Мои задачи», «Tasks assigned to ivan@company.com».

#### ✅ Сейчас (v0.6.2)

```
1. otask_members_list(search="<name or email>")
2. otask_tasks_compact_list(performer=<user_id>, separate_subtasks=true, project=<optional>)
3. Если meta.last_page > 1 → повторять page=2..N (или остановиться после 2–3 страниц + предупредить)
4. Отфильтровать items, где user_id реально в performers[] (strict check)
```

**Шаг 1:**

```json
{
  "search": "maria",
  "ws_slug": null
}
```

**Шаг 2:**

```json
{
  "performer": 10117,
  "separate_subtasks": true,
  "project": null,
  "page": 1,
  "per_page": 20,
  "ws_slug": null
}
```

**Опционально — только один проект:**

```json
{
  "performer": 10117,
  "project": "<project_id or slug>",
  "separate_subtasks": true
}
```

#### 🚧 План (v0.7+)

```json
{
  "performer": "maria@company.com",
  "strict_performer": true,
  "open_only": true,
  "max_items": 200,
  "project": null
}
```

→ tool: `otask_tasks_for_member`

#### Pitfalls

- Не делать 3× `members_list` с разным search — одного вызова достаточно.
- Не тянуть `otask_tasks_list` — payload в 10× больше.
- `user_id` брать из поля `id` / `user_id` member record.

---

### 4.2 R2 — Состояние доски проекта

**Примеры:** «Покажи Kanban проекта Website», «Что на доске Backlog?».

#### ✅ Сейчас (v0.6.2)

```
1. otask_projects_list(query="Website")     → project slug
2. otask_project_boards_compact_list(project_slug="...")
3. otask_project_board_tasks_list(project_slug="...", board_slug="...")
   — или —
   otask_board_tasks(project_slug="...", board_slug="...")
```

**Шаг 1 — найти проект:**

```json
{
  "query": "Website Redesign",
  "per_page": 20,
  "ws_slug": null
}
```

**Шаг 2 — доски (compact, с колонками):**

```json
{
  "project_slug": "a1b2c3d4-....",
  "include_raw": false
}
```

**Шаг 3 — задачи доски:**

```json
{
  "project_slug": "a1b2c3d4-....",
  "board_slug": "backlog-board-slug"
}
```

#### 🚧 План (v0.7+)

```json
{
  "project": "Website Redesign",
  "board": "Backlog",
  "group_by_column": true
}
```

→ tool: `otask_board_snapshot`

#### Pitfalls

- Display name ≠ slug — всегда резолви через `projects_list`.
- Prefer `project_boards_compact_list` over raw `project_boards_list`.

---

### 4.3 R3 — Эпик и подзадачи

**Примеры:** «Разверни задачу X», «Подзадачи эпика Platform».

#### ✅ Сейчас (v0.6.2)

```
1. otask_global_search(query="Platform")  — если slug неизвестен
2. otask_task_get(task_slug="...")
```

```json
{
  "task_slug": "080625f0-0f66-4310-8d32-27540ba30fef",
  "ws_slug": null
}
```

Из ответа используй `subtasks[]`, `board_column_id`, `performers`. Ответ **большой** — не вызывай `task_get` для десятков задач подряд.

#### 🚧 План (v0.7+)

```json
{
  "task_slug": "...",
  "depth": 2,
  "compact": true
}
```

→ tool: `otask_task_tree`

---

### 4.4 R4 — Просрочки, без исполнителя, на проверке

**Примеры:** «Что просрочено?», «Задачи без исполнителя», «Что висит на review».

#### ✅ Сейчас (v0.6.2)

Нет одного tool — **комбинируй фильтры + compact list:**

**Просроченные (deadline в прошлом):**

```json
{
  "date_to": "2026-05-20",
  "separate_subtasks": true,
  "project": null,
  "page": 1
}
```

**По колонке** (если знаешь `column_value` / status id workspace kanban):

```json
{
  "column_value": 295229,
  "ws_slug": null
}
```

Колонки workspace: `otask_task_columns`.

После выборки **локально** отфilter:
- `performers.length === 0` → без исполнителя
- `end_at < now` → просрочено

#### 🚧 План (v0.7+)

```json
{
  "sections": ["overdue", "no_performer", "in_review"],
  "project": null,
  "limit_per_section": 20
}
```

→ tool: `otask_tasks_digest`

---

### 4.5 R5 — Обзор workspace

**Примеры:** «Сколько у нас проектов?», «Кто в команде?», «Сводка по workspace».

#### ✅ Сейчас (v0.6.2)

```
1. otask_workspace_statistics(ws_slug=null)
2. otask_members_list(per_page=50)
3. otask_projects_list(per_page=50, status_id=<optional>)
4. (optional) otask_tasks_compact_list per_page=1  → meta.total для оценки объёма задач
```

**Statistics:**

```json
{ "ws_slug": null }
```

**Members:**

```json
{ "per_page": 50, "ws_slug": null }
```

**Projects:**

```json
{
  "per_page": 50,
  "sort_field": "updated_at",
  "sort_type": "desc"
}
```

#### 🚧 План (v0.7+)

→ tool: `otask_workspace_overview` (один вызов)

---

### 4.6 R6 — Поиск по тексту

**Примеры:** «Найди задачу про Strapi», «Где упоминается NDA?».

#### ✅ Сейчас (v0.6.2)

```json
{
  "query": "Strapi tags",
  "ws_slug": null
}
```

→ tool: `otask_global_search`

Для поиска **внутри задачи** (описание, комментарии):

→ `otask_task_search_within(task_slug, query)`

#### Pitfalls

- `global_search` не заменяет полный list — используй для discovery, не для audit всего backlog.

---

### 4.7 R7 — CRM: воронка и сделки

**Примеры:** «Сделки в воронке B2B», «Что на этапе Negotiation».

#### ✅ Сейчас (v0.6.2)

```
1. otask_crm_funnels_list
2. otask_crm_funnel_statuses_list(funnel=<id>)
3. otask_crm_deals_compact_list(funnel=<id>, status=<optional>)
```

**Compact deals:**

```json
{
  "funnel": 3,
  "page": 1,
  "per_page": 20,
  "ws_slug": null
}
```

#### 🚧 План (v0.7+)

→ tool: `otask_crm_pipeline_snapshot`

**Profile:** `OTASK_TOOL_PROFILE=crm-only`

---

### 4.8 R8 — База знаний (KB)

**Примеры:** «Структура KB», «Статья про onboarding», «Документы по процессу X».

#### ✅ Сейчас (v0.6.2)

```
1. otask_global_search(query="onboarding")   — найти article slug/id
2. otask_article_get(article_slug="...")
```

Список корневых статей (может быть неполным для глубокого дерева):

```json
{ "ws_slug": null }
```

→ `otask_articles_list`

#### 🚧 План (v0.7+)

→ tool: `otask_kb_tree(root_slug=null, depth=3)`

#### Pitfalls

- Полный обход дерева `/articles` может требовать `otask_raw_request` (если включён) — см. coverage-report.

---

## 5. Write-сценарии

### 5.1 W1 — Создать задачу

**Примеры:** «Создай задачу в проекте Website», «Добавь подзадачу к эпику X».

#### ✅ Сейчас (v0.6.2)

```
1. otask_projects_list(query="Website") → project_id
2. otask_project_boards_compact_list → board_id, board_column_id (первая колонка / «To Do»)
3. otask_task_create(...)
4. (optional) otask_task_set_parent — если подзадача
```

**Create:**

```json
{
  "name": "Prepare release checklist",
  "project_id": 12345,
  "board_id": 57492,
  "board_column_id": 295227,
  "priority_id": 0,
  "description": null,
  "ws_slug": null
}
```

**Подзадача:**

```json
{
  "task_slug": "<child-slug>",
  "parent_slug": "<parent-slug>",
  "ws_slug": null
}
```

→ `otask_task_set_parent`

#### 🚧 План (v0.7+)

```json
{
  "title": "Prepare release checklist",
  "project": "Website Redesign",
  "column": "To Do",
  "parent_slug": null,
  "performer": "maria@company.com"
}
```

→ tool: `otask_task_create_simple`

---

### 5.2 W2 — Переместить по колонкам

```
1. otask_project_boards_compact_list → column id by name
2. otask_task_move(task_slug, board_column_id)
```

```json
{
  "task_slug": "5a009702-57e7-4261-95e8-97f13678f8f9",
  "board_column_id": 295228,
  "ws_slug": null
}
```

---

### 5.3 W3 — Назначить исполнителя

```
1. otask_members_list(search="maria") → user_id
2. otask_task_update(task_slug, json_body={ "performers": [<user_id>] })
   — состав performers зависит от API; при update мержи с существующими, не затирай silently
```

```json
{
  "task_slug": "...",
  "json_body": {
    "performers": [10117]
  },
  "ws_slug": null
}
```

#### 🚧 План (v0.7+)

→ `otask_member_resolve` + `otask_task_assign`

---

### 5.4 W4 — Комментарий к задаче

```json
{
  "task_slug": "...",
  "comment": "Checklist updated, please review.",
  "ws_slug": null
}
```

→ `otask_comment_add`

---

## 6. Слои tools (что когда)

```
┌─────────────────────────────────────────────────────────┐
│  Scenario layer (v0.7+)     ← предпочитай, когда есть   │
├─────────────────────────────────────────────────────────┤
│  Compact layer              ← default для read/list      │
│  tasks_compact_list, crm_deals_compact_list,             │
│  project_boards_compact_list                             │
├─────────────────────────────────────────────────────────┤
│  Typed raw layer            ← create/update/move/get       │
│  task_create, task_get, projects_list, ...               │
├─────────────────────────────────────────────────────────┤
│  Debug / escape hatch       ← только если нет typed tool │
│  tasks_list (full JSON), raw_request                     │
└─────────────────────────────────────────────────────────┘
```

---

## 7. Пагинация (важно для агентов)

Ответ `otask_tasks_compact_list`:

```json
{
  "data": {
    "count": 20,
    "items": [ "..." ],
    "meta": {
      "meta": {
        "current_page": 1,
        "last_page": 8,
        "total": 144,
        "per_page": 20
      }
    }
  }
}
```

| Поле | Значение |
|------|----------|
| `count` | Задач **на этой странице** (не total!) |
| `meta.meta.total` | Всего задач по фильтру |
| `meta.meta.last_page` | Сколько страниц нужно пройти |

**Стратегия агента:**
- Обзор / топ-N → **page 1–2** достаточно.
- «Все задачи исполнителя» → loop до `last_page` или cap (напр. 5 страниц) + сообщить пользователю о truncation.
- 🚧 v0.7: composite tools делают pagination внутри с `max_items`.

---

## 8. Профили tools (снижение шума)

Настраивается в env MCP-сервера — см. [README](../README.md#профили-инструментов-снижение-tool-noise).

| Роль агента | `OTASK_TOOL_PROFILE` |
|-------------|----------------------|
| Task triage, разработка | `tasks-only` |
| PM, доски, проекты | `projects-only` |
| Sales / CRM | `crm-only` |
| Универсальный (шумно) | `full` |

**Точечно:**

```env
OTASK_TOOL_EXCLUDE=otask_tasks_list,otask_kanban_tasks
OTASK_TOOL_INCLUDE=otask_global_search,otask_workspace_statistics
```

---

## 9. Anti-patterns

| ❌ Не делай | ✅ Делай |
|------------|---------|
| `otask_tasks_list` для обзора | `otask_tasks_compact_list` |
| `task_get` × 20 для списка | compact list + один `task_get` для деталей |
| 3× `members_list` (Andrey/Андрей/Obukhov) | 1× с лучшим search term |
| Игнорировать `meta.total` | Сообщать user о pagination/truncation |
| Hardcode ws_slug в промпте | `OTASK_DEFAULT_WS_SLUG` или `teams_list` |
| `raw_request` для `/tasks` | typed compact/list |
| Create task без board_column_id | `project_boards_compact_list` сначала |

---

## 10. Блок для MCP-клиента (copy-paste)

Ниже — универсальный фрагмент для `.cursor/rules`, `CLAUDE.md` или system prompt:

```markdown
## oTask MCP

- Workspace: omit `ws_slug` if OTASK_DEFAULT_WS_SLUG is configured.
- Listing tasks: always `otask_tasks_compact_list`, never `otask_tasks_list` unless debugging.
- Performer tasks: `otask_members_list(search=...)` → `user_id` → `otask_tasks_compact_list(performer=user_id)`; verify user appears in `performers` on each item.
- Project board: `otask_projects_list(query=...)` → `otask_project_boards_compact_list` → `otask_project_board_tasks_list`.
- Single task tree: `otask_task_get(task_slug)` once; do not bulk-fetch.
- Pagination: use `data.meta.meta.total` and `last_page`; `count` is page size only.
- Search: `otask_global_search` for discovery.
- Writes: resolve project/board/column ids before `otask_task_create` or `otask_task_move`.
```

---

## 11. Связанные документы

| Документ | Назначение |
|----------|------------|
| [agent-optimization-plan.md](./agent-optimization-plan.md) | Roadmap v0.7, новые composite tools |
| [cookbook.md](./cookbook.md) | Полные CRUD-примеры по каждому tool |
| [quickstart.md](./quickstart.md) | Установка и env |
| [troubleshooting.md](./troubleshooting.md) | Ошибки auth, feature_unavailable |
| [coverage-report.md](./coverage-report.md) | Endpoint'ы только через raw |

---

*Документ workspace-agnostic: подставь свои `ws_slug`, email и названия проектов — сценарии одинаковы для всех пользователей otask-mcp.*
