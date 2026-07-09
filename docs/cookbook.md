# Cookbook: практические сценарии

Ниже — типовые сценарии использования инструментов `otask-mcp` из MCP-клиента.

> Обновлено для v1.8.0: **274** tools (full), **214** consolidated exposed, `otask_tool_search` (124-term RU→EN, `category` filter, `required_params`), bulk cleanup, CRM bulk delete (`crm-delete` help topic), `otask_task_complete`, read cache, `outputSchema`, agent playbook.
>
> Ранее для v1.0.0: добавлены рецепты для Consolidated Tools.
>
> Ранее для v0.8.3: добавлены рецепты для Pagination, Retry Behavior.
>
> Ранее для v0.8.2: добавлены рецепты для Agent Onboarding, Subtask Creation, Safe Task Update, Financial Overview, Resolve Performer, Workspace Discovery, Task Triage Dashboard, Enriched Payment List, Tool Discovery и Core Profile.

Для scenario-first агента (Wave 2/3) рекомендуется профиль:

```bash
OTASK_TOOL_PROFILE=ops
```

Если нужно точечно убрать рискованные write-tools:

```bash
OTASK_TOOL_EXCLUDE=otask_task_delete,otask_project_delete
```

---

## Проекты

### Создать проект

Инструмент: `otask_project_create`

```json
{
  "name": "Редизайн сайта",
  "description": "Полный редизайн основного сайта",
  "ws_slug": "my-workspace"
}
```

### Получить статистику проекта

Инструмент: `otask_project_statistics`

```json
{
  "project_slug": "redesign-2026",
  "ws_slug": "my-workspace"
}
```

### Закрыть проект

Инструмент: `otask_project_close`

```json
{
  "project_slug": "redesign-2026",
  "ws_slug": "my-workspace"
}
```

---

## Доски

### Создать доску в проекте

Инструмент: `otask_board_create`

```json
{
  "project_slug": "redesign-2026",
  "name": "Backlog",
  "ws_slug": "my-workspace"
}
```

### Получить задачи доски

Инструмент: `otask_board_tasks`

```json
{
  "project_slug": "redesign-2026",
  "board_slug": "backlog",
  "ws_slug": "my-workspace"
}
```

---

## Задачи

### Быстрый обзор задач исполнителя (best practice)

Для запроса вида «покажи задачи Андрея по сайту» используйте scenario-first пайплайн, а не full workspace dump:

1. `otask_members_list(search="Obukhov")` → получить точный `member_id`.
2. `otask_tasks_compact_list(project=<project_id>, performer=<id>, strict_performer=true, max_pages=3)`.
3. При необходимости сузить по дедлайну/статусу: добавить `date_from/date_to`, `status_id`, `priority`, `tag`.
4. `otask_task_get` только для небольшого набора кандидатов (обычно 2–3 задач), где нужен полный payload.

Raw list-инструменты (`otask_tasks_list`, `otask_task_list_get*`) оставляйте для debug/edge-case сценариев, когда compact-ответа недостаточно.

Почему так:
- меньше вызовов,
- меньше трафика,
- меньше ложноположительных задач «не мой исполнитель».

`otask_tasks_compact_list` дополнительные оптимизации:
- `strict_performer=true` — оставляет только задачи, где performer реально в assignees,
- `max_pages` — сервер сам собирает несколько страниц в один ответ,
- `include_raw` оставляйте `false` для обычного обзора (включайте только для дебага).

### Создать задачу

Инструмент: `otask_task_create`

```json
{
  "name": "Подготовить релизный чеклист",
  "project_id": 123,
  "board_id": 45,
  "board_column_id": 67,
  "priority_id": 2,
  "description": "Собрать final gate перед merge",
  "ws_slug": "my-workspace"
}
```

### Обновить задачу

Инструмент: `otask_task_update`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "my-workspace",
  "json_body": {
    "name": "Подготовить и согласовать релизный чеклист",
    "priority_id": 1
  }
}
```

### Добавить комментарий к задаче

Инструмент: `otask_comment_add`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "my-workspace",
  "comment": "Чеклист обновлён, прошу ревью"
}
```

### Дублировать задачу

Инструмент: `otask_task_duplicate`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "my-workspace"
}
```

### Переместить задачу на другую колонку

Инструмент: `otask_task_move`

```json
{
  "task_slug": "TASK-1001",
  "board_column_id": 12,
  "ws_slug": "my-workspace"
}
```

### Архивировать задачу

Инструмент: `otask_task_archive`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "my-workspace"
}
```

### Установить родительскую задачу (подзадача)

Инструмент: `otask_task_set_parent`

```json
{
  "task_slug": "TASK-1002",
  "parent_slug": "TASK-1001",
  "ws_slug": "my-workspace"
}
```

### Поставить напоминание

Инструмент: `otask_task_set_reminder`

```json
{
  "task_slug": "TASK-1001",
  "remind_at": "2026-06-01T09:00:00Z",
  "ws_slug": "my-workspace"
}
```

---

## Таймеры и интервалы

### Запустить таймер

Инструмент: `otask_task_timer_start`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "my-workspace"
}
```

### Остановить таймер

Инструмент: `otask_task_timer_stop`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "my-workspace"
}
```

### Получить интервалы (затраченное время)

Инструмент: `otask_task_intervals`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "my-workspace"
}
```

---

## Файлы задач

### Загрузить файл в задачу

Инструмент: `otask_task_file_upload`

```json
{
  "task_slug": "TASK-1001",
  "file_path": "/tmp/mockup.png",
  "ws_slug": "my-workspace"
}
```

### Список файлов задачи

Инструмент: `otask_task_files_list`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "my-workspace"
}
```

---

## Календарь

### Получить задачи по месяцам

Инструмент: `otask_task_month_calendar`

```json
{
  "month": "2026-06",
  "ws_slug": "my-workspace"
}
```

---

## CRM

### Создать контакт

Инструмент: `otask_crm_contact_create`

```json
{
  "name": "Иван Петров",
  "email": "ivan@example.com",
  "phone": "+7 999 123-45-67",
  "ws_slug": "my-workspace"
}
```

### Создать сделку

Инструмент: `otask_crm_deal_create`

```json
{
  "name": "Лицензия Enterprise",
  "funnel_id": 3,
  "status_id": 7,
  "amount": 500000,
  "ws_slug": "my-workspace"
}
```

### Компактный список сделок

Инструмент: `otask_crm_deals_compact_list`

```json
{
  "funnel": 3,
  "page": 1,
  "per_page": 20,
  "ws_slug": "my-workspace"
}
```

---

## CRM Воронки и статусы

### Создать воронку

Инструмент: `otask_crm_funnel_create`

```json
{
  "name": "Продажи B2B",
  "ws_slug": "my-workspace"
}
```

### Добавить статус в воронку

Инструмент: `otask_crm_funnel_status_create`

```json
{
  "funnel": 3,
  "name": "Переговоры",
  "color": "#FF5733",
  "ws_slug": "my-workspace"
}
```

### Обновить статус

Инструмент: `otask_crm_funnel_status_update`

```json
{
  "funnel": 3,
  "status": 12,
  "name": "Переговоры (активные)",
  "ws_slug": "my-workspace"
}
```

---

## Теги

### Создать тег

Инструмент: `otask_tag_create`

```json
{
  "name": "urgent",
  "color": "#FF0000",
  "ws_slug": "my-workspace"
}
```

---

## Custom Fields

### Создать кастомное поле

Инструмент: `otask_custom_fields_create`

```json
{
  "name": "Сложность",
  "type": "select",
  "ws_slug": "my-workspace"
}
```

### Добавить вариант в select-поле

Инструмент: `otask_custom_field_option_create`

```json
{
  "field_id": 15,
  "value": "Высокая",
  "color": "#E74C3C",
  "ws_slug": "my-workspace"
}
```

---

## Финансы

### Создать платёж

Инструмент: `otask_payment_create`

```json
{
  "amount": 150000,
  "description": "Оплата по договору #42",
  "category_id": 5,
  "ws_slug": "my-workspace"
}
```

### Аналитика платежей

Инструмент: `otask_payment_analytics`

```json
{
  "ws_slug": "my-workspace"
}
```

---

## Хранилище

### Загрузить файл

Инструмент: `otask_storage_upload`

```json
{
  "file_path": "/tmp/report.pdf",
  "ws_slug": "my-workspace"
}
```

### Просмотреть папку

Инструмент: `otask_storage_browse`

```json
{
  "path": "/documents/2026",
  "ws_slug": "my-workspace"
}
```

---

## Knowledge Base — CKEditor HTML

O!task KB articles use **CKEditor 5 HTML**, not Markdown. Before any create/update, load the rules:

```json
{"name": "kb-markup", "ws_slug": "866076a5-0711-4045-8b42-00d5b1e6f70c"}
```

via **`otask_list_prompts`**, or call **`otask_help(topic='articles')`**, or invoke the native MCP prompt **`kb-markup`**.

### Create a KB article (correct HTML)

**Step 1 — load format rules:**

```json
{"topic": "articles"}
```

**Step 2 — create with HTML content:**

Инструмент: `otask_article_create`

```json
{
  "name": "Онбординг для новых сотрудников",
  "content": "<h2>Шаг 1</h2><p>Получить доступ к системе.</p><ul><li>Почта</li><li>VPN</li></ul>",
  "ws_slug": "866076a5-0711-4045-8b42-00d5b1e6f70c"
}
```

**Step 3 — verify response:** if `_meta.content_format_warning` or `content_link_warning` is present, fix HTML and call `otask_article_update`.

### Link a task to a KB doc in task description

**Step 1 — load rules:**

```json
{"name": "task-description-markup", "ws_slug": "866076a5-0711-4045-8b42-00d5b1e6f70c"}
```

or `otask_help(topic='task-description')`.

**Step 2 — patch description with internal links:**

Инструмент: `otask_task_patch`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "866076a5-0711-4045-8b42-00d5b1e6f70c",
  "merge": true,
  "description": "<p>📎 Спецификация: <a href=\"/ws/866076a5-0711-4045-8b42-00d5b1e6f70c/document/onboarding-guide\">Онбординг</a></p><p>Связанная задача: <a href=\"/ws/866076a5-0711-4045-8b42-00d5b1e6f70c/tasks/TASK-1002\">#1002 Подзадача</a></p>"
}
```

Link text must be human-readable titles — not raw URLs.

### Example HTML snippets

**Internal KB link:**

```html
<a href="/ws/{ws_slug}/document/{article_slug}">Заголовок статьи</a>
```

**Internal task link:**

```html
<a href="/ws/{ws_slug}/tasks/{task_slug}">#123 Название задачи</a>
```

**Todo-list checkbox (KB only — not for task status):**

```html
<ul class="todo-list">
  <li>
    <label class="todo-list__label">
      <input type="checkbox" disabled>
      <span class="todo-list__label__description">Пункт чеклиста</span>
    </label>
  </li>
</ul>
```

**Forbidden:** `# Heading`, `**bold**`, `[text](url)`, `https://api.otask.ru/...`, `/articles/` paths, plain URL text without `<a href>`, unicode ☐/☑ in table cells.

For task completion use `otask_task_complete` — not checkmarks in description. For task checklists use `otask_task_checklist_change_status`.

---

## Knowledge Base (legacy quick reference)

### Создать статью

Инструмент: `otask_article_create`

```json
{
  "name": "Онбординг для новых сотрудников",
  "content": "<h2>Шаг 1</h2><p>Получить доступ к...</p>",
  "ws_slug": "my-workspace"
}
```

> **Deprecated example:** do not use Markdown (`## Шаг 1`) — see [Knowledge Base — CKEditor HTML](#knowledge-base--ckeditor-html) above.

---

## Команда

### Пригласить участника

Инструмент: `otask_member_invite`

```json
{
  "email": "newuser@example.com",
  "role_id": 3,
  "ws_slug": "my-workspace"
}
```

### Изменить роль

Инструмент: `otask_member_change_role`

```json
{
  "member_id": 42,
  "role_id": 2,
  "ws_slug": "my-workspace"
}
```

---

## Отчёты

### Отчёт по задачам

Инструмент: `otask_report_tasks`

```json
{
  "ws_slug": "my-workspace"
}
```

### Отчёт по подзадачам

Инструмент: `otask_report_subtasks`

```json
{
  "ws_slug": "my-workspace"
}
```

---

## Поиск и утилиты

### Глобальный поиск

Инструмент: `otask_global_search`

```json
{
  "ws_slug": "my-workspace",
  "query": "релиз чеклист"
}
```

### Локальный поиск endpoint'ов (без сети)

Инструмент: `otask_endpoint_search`

```json
{
  "query": "comments",
  "section": "tasks",
  "limit": 10
}
```

### Статистика workspace

Инструмент: `otask_workspace_statistics`

```json
{
  "ws_slug": "my-workspace"
}
```

---

## v0.7–0.8.3: Новые возможности

### Agent Onboarding — первичное обнаружение workspace

Агент при запуске должен обнаружить рабочее пространство и получить его обзор. Пайплайн (v1.3.0+):

```
otask_help(topic="tasks-overview")
  → otask_tool_search(query="задача", category="tasks")   # RU OK; смотри required_params
  → otask_workspace_resolve(query="Marketing")            # если slug неизвестен
  → otask_workspace_overview(ws_slug="<uuid>")
  → otask_member_resolve(query="John", ws_slug="<uuid>")
```

**Важно:** `ws_slug` — UUID workspace (не имя). Задай `OTASK_DEFAULT_WS_SLUG` или передавай в каждом вызове.

Инструмент: `otask_workspace_overview`

```json
{
  "ws_slug": "my-workspace",
  "include_samples": true,
  "sample_limit": 10
}
```

Возвращает сводку: проекты, задачи, участники, CRM-сделки. Идеально для первого контакта агента с workspace.

---

### Workspace Discovery — найти slug по имени

Если известен только название workspace, а slug нужен для остальных инструментов:

Инструмент: `otask_member_resolve` (для поиска участника) или глобальный поиск

```json
{
  "query": "Marketing",
  "ws_slug": null
}
```

Альтернатива — использовать `otask_teams_list` для получения списка доступных workspace и их slug.

---

### Resolve Performer — найти user_id по имени

Позволяет найти `member_id` / `performer` по имени, email или слагу с релевантным ранжированием (exact > prefix > contains).

Инструмент: `otask_member_resolve`

```json
{
  "query": "John",
  "ws_slug": "my-workspace"
}
```

Возвращает список подходящих участников с ранжированием по релевантности.

---

### Create Subtask — создание подзадачи в один вызов

Создаёт подзадачу, автоматически наследуя проект от родительской задачи.

Инструмент: `otask_task_set_parent` + `otask_task_create` (двухшаговый)

**Шаг 1 — создать задачу:**

```json
{
  "name": "Fix button",
  "priority_id": 3,
  "ws_slug": "my-workspace"
}
```

**Шаг 2 — привязать к родителю:**

```json
{
  "task_slug": "TASK-1002",
  "parent_slug": "ui-redesign",
  "ws_slug": "my-workspace"
}
```

> Совет: задача автоматически унаследует `project_id` от родителя при привязке через `otask_task_set_parent`.

---

### Mark task complete — статус на доске, не текст в описании

Когда пользователь просит «отметить выполненным» / mark done, меняйте **колонку kanban**, а не только `description` или статью в базе знаний.

Инструмент: **`otask_task_complete`** (предпочтительно) или `otask_task_patch` с `status: "done"`.

```json
{
  "task_slug": "my-task",
  "ws_slug": "my-workspace"
}
```

Проверьте ответ:

- `_meta.resolved_board_column_id` — колонка «Готово» найдена и применена
- `_meta.completion_warning` — колонку не удалось определить (на доске одна колонка или нет `completed`)

Справка: `otask_help(topic="complete-task")`.

Чеклист внутри задачи: `otask_task_checklist_change_status` по каждому пункту, не ☑ в markdown статьи.

---

### Safe Task Update — merge-обновление без сброса полей

Позволяет обновить только нужные поля задачи, не затрагивая остальные. Возвращает `_meta.changed_fields` и `_meta.previous_values` для аудита.

Инструмент: `otask_task_update`

```json
{
  "task_slug": "my-task",
  "ws_slug": "my-workspace",
  "json_body": {
    "priority_id": 3,
    "performers": [42]
  }
}
```

> Совет: `json_body` — merge-объект. Поля, не указанные в теле, не сбрасываются. Используйте `otask_task_get` до обновления, чтобы увидеть текущее состояние.

---

### Financial Overview — агрегация платежей

Получение сводной финансовой информации за период: доходы, расходы, чистая прибыль, разбивка по категориям, burn rate.

Инструмент: `otask_payment_analytics`

```json
{
  "date_from": "2026-01-01",
  "date_to": "2026-05-31",
  "ws_slug": "my-workspace"
}
```

Возвращает: total_income, total_expense, net, by_category, burn_rate.

---

### Task Triage Dashboard — просроченные/неназначенные/устаревшие задачи

Быстрый обзор проблемных задач по исполнителю. Возвращает ограниченные срезы: overdue, unassigned, review, stale.

Инструмент: `otask_tasks_digest`

```json
{
  "performer": "John",
  "ws_slug": "my-workspace",
  "limit_per_section": 20
}
```

Возвращает четыре секции:
- **overdue** — задачи с просроченным дедлайном
- **unassigned** — задачи без исполнителя
- **review** — задачи на ревью
- **stale** — задачи без активности > 7 дней

---

### Enriched Payment List — платежи с названиями категорий

Получение списка платежей с включёнными названиями категорий (вместо только category_id).

Инструмент: `otask_payments_list`

```json
{
  "date_from": "2026-01-01",
  "ws_slug": "my-workspace",
  "per_page": 50
}
```

> Совет: для агрегации по категориям используйте `otask_payment_analytics`. Для получения названий категорий — `otask_payment_categories_list`.

---

### Tool Discovery — найти нужные инструменты по сценарию

Позволяет агенту быстро найти релевантные инструменты для конкретного сценария.

Инструмент: `otask_endpoint_search`

```json
{
  "query": "create subtask",
  "limit": 10
}
```

Возвращает: summary, подходящие инструменты, примеры использования, tips.

---

### Core Profile Setup — лёгкая конфигурация агента

Профиль `core` включает ~30 инструментов для повседневных агентских workflow.

```bash
OTASK_TOOL_PROFILE=core
```

Сравнение профилей:
- **core** (~30 инструментов) — базовые CRUD: проекты, задачи, комментарии, файлы
- **ops** (~60 инструментов) — core + CRM, финансы, хранилище, аналитика
- **full** (~90+ инструментов) — все доступные инструменты

```bash
# Комбинирование с исключениями
OTASK_TOOL_PROFILE=core
OTASK_TOOL_EXCLUDE=otask_task_delete,otask_project_delete
```

---

### Pagination — получить все страницы

Три инструмента поддерживают `auto_paginate`: `otask_tasks_compact_list`, `otask_crm_deals_compact_list`, `otask_payments_list`. При `auto_paginate=true` сервер автоматически запрашивает все страницы и сливает результаты в один ответ. Безопасный лимит: `max_pages=20`.

Инструмент: `otask_tasks_compact_list`

```json
{
  "project": "redesign-2026",
  "auto_paginate": true,
  "ws_slug": "my-workspace"
}
```

> Совет: `auto_paginate` работает вместе со всеми остальными фильтрами (`performer`, `status_id`, `date_from/date_to` и т.д.). Без `auto_paginate` (по умолчанию) возвращается только первая страница.

---

### Retry Behavior — автоматический повтор при сбоях

Начиная с v0.8.3, HTTP-клиент автоматически повторяет запросы при:

- **5xx ошибки сервера** — повторяются только idempotent-методы (GET, HEAD).
- **Сетевые ошибки** (connection timeout, DNS failure, connection reset) — повторяются для всех методов.

Настройка:

- `OTASK_MAX_RETRIES` — максимальное число попыток (default: `3`).
- Экспоненциальная задержка с jitter,上限 30 секунд.

```bash
# Увеличить число попыток для нестабильного соединения
OTASK_MAX_RETRIES=5
```

> Retry не применяется к 4xx ответам — они считаются ошибками клиента и возвращаются сразу.

---

## v1.0.0: Consolidated Tools (action-based)

Consolidated tools используют параметр `action` вместо набора отдельных инструментов. Активируются через `OTASK_TOOL_PROFILE=consolidated` или доступны в `full` профиле.

### Статья KB (otask_article)

Получить список статей:

```json
{
  "action": "list",
  "ws_slug": "my-workspace"
}
```

Создать статью:

```json
{
  "action": "create",
  "name": "Онбординг для новых сотрудников",
  "content": "<h2>Шаг 1</h2><p>Получить доступ к...</p>",
  "ws_slug": "my-workspace"
}
```

> Before create/update: `otask_list_prompts(name='kb-markup')` or `otask_help(topic='articles')`. See [Knowledge Base — CKEditor HTML](#knowledge-base--ckeditor-html).

Получить статью:

```json
{
  "action": "get",
  "article_slug": "onboarding-guide",
  "ws_slug": "my-workspace"
}
```

Обновить статью:

```json
{
  "action": "update",
  "article_slug": "onboarding-guide",
  "content": "<h2>Обновлённый шаг 1</h2><p>...</p>",
  "ws_slug": "my-workspace"
}
```

Удалить статью:

```json
{
  "action": "delete",
  "article_slug": "onboarding-guide",
  "ws_slug": "my-workspace"
}
```

### Хранилище (otask_storage)

Просмотреть корень:

```json
{
  "action": "browse",
  "ws_slug": "my-workspace"
}
```

Просмотреть папку:

```json
{
  "action": "browse",
  "folder_slug": "documents-2026",
  "ws_slug": "my-workspace"
}
```

Создать папку:

```json
{
  "action": "create_folder",
  "name": "Отчёты 2026",
  "ws_slug": "my-workspace"
}
```

Загрузить файл:

```json
{
  "action": "upload",
  "file_path": "/tmp/report.pdf",
  "ws_slug": "my-workspace"
}
```

Скачать файл:

```json
{
  "action": "download",
  "media_slug": "report-pdf-abc",
  "ws_slug": "my-workspace"
}
```

Переименовать:

```json
{
  "action": "rename",
  "media_slug": "report-pdf-abc",
  "new_name": "report-2026.pdf",
  "ws_slug": "my-workspace"
}
```

Удалить файлы:

```json
{
  "action": "delete",
  "media_ids": [123, 456],
  "ws_slug": "my-workspace"
}
```

### Тег (otask_tag)

Создать:

```json
{
  "action": "create",
  "name": "urgent",
  "color": "#FF0000",
  "ws_slug": "my-workspace"
}
```

Обновить:

```json
{
  "action": "update",
  "tag_id": 15,
  "name": "critical",
  "color": "#CC0000"
}
```

Удалить:

```json
{
  "action": "delete",
  "tag_id": 15
}
```

Изменить позицию:

```json
{
  "action": "change_position",
  "tag_id": 15,
  "position": 1
}
```

### Платёж (otask_payment)

Список платежей:

```json
{
  "action": "list",
  "date_from": "2026-01-01",
  "ws_slug": "my-workspace"
}
```

Создать платёж:

```json
{
  "action": "create",
  "amount": 150000,
  "description": "Оплата по договору #42",
  "category_id": 5,
  "ws_slug": "my-workspace"
}
```

Обновить платёж:

```json
{
  "action": "update",
  "payment_slug": "pay-123",
  "amount": 200000
}
```

Удалить платежи:

```json
{
  "action": "delete",
  "payment_ids": [101, 102],
  "ws_slug": "my-workspace"
}
```

Аналитика:

```json
{
  "action": "analytics",
  "date_from": "2026-01-01",
  "date_to": "2026-05-31",
  "ws_slug": "my-workspace"
}
```

Экспорт:

```json
{
  "action": "export",
  "ws_slug": "my-workspace"
}
```

Сводка:

```json
{
  "action": "summary",
  "date_from": "2026-01-01",
  "date_to": "2026-05-31",
  "ws_slug": "my-workspace"
}
```

Список категорий:

```json
{
  "action": "categories_list",
  "ws_slug": "my-workspace"
}
```

Создать категорию:

```json
{
  "action": "category_create",
  "name": "Консалтинг",
  "type": "income",
  "ws_slug": "my-workspace"
}
```

### Участник (otask_member)

Список участников:

```json
{
  "action": "list",
  "search": "John",
  "ws_slug": "my-workspace"
}
```

Получить участника:

```json
{
  "action": "get",
  "member_id": 42,
  "ws_slug": "my-workspace"
}
```

Резолв по имени:

```json
{
  "action": "resolve",
  "query": "John",
  "ws_slug": "my-workspace"
}
```

Пригласить:

```json
{
  "action": "invite",
  "emails": ["newuser@example.com"],
  "role_id": 3,
  "ws_slug": "my-workspace"
}
```

Изменить роль:

```json
{
  "action": "change_role",
  "member_id": 42,
  "role_id": 2,
  "ws_slug": "my-workspace"
}
```

Экспорт:

```json
{
  "action": "export",
  "ws_slug": "my-workspace"
}
```

### CRM: Компания (otask_crm_company)

```json
{
  "action": "list",
  "query": "Acme",
  "ws_slug": "my-workspace"
}
```

```json
{
  "action": "create",
  "name": "Acme Corp",
  "email": "info@acme.com",
  "website": "https://acme.com",
  "custom_fields": {"Tier": "A", "INN": "7700123456"},
  "ws_slug": "my-workspace"
}
```

```json
{
  "action": "get",
  "company_id": 31609,
  "ws_slug": "my-workspace"
}
```

```json
{
  "action": "delete",
  "company_ids": [31609, 31610],
  "ws_slug": "my-workspace"
}
```

### CRM: кастомные поля компании

```json
{
  "tool": "otask_crm_company_custom_fields_list",
  "ws_slug": "my-workspace"
}
```

```json
{
  "tool": "otask_crm_company_create",
  "name": "ООО Ромашка",
  "inn": "7700123456",
  "custom_fields": {"Отрасль": "IT"},
  "ws_slug": "my-workspace"
}
```

`inn` не уходит в нативное тело API — значение кодируется в поле INN/ИНН как `_{field_id}`.

### CRM: дубликаты и удаление (отдельные tools)

```json
{"tool": "otask_crm_company_duplicate", "company_ids": [31609]}
```

```json
{"tool": "otask_crm_deal_complete", "deal_id": 65243, "completed": true}
```

### CRM: Контакт (otask_crm_contact)

```json
{
  "action": "list",
  "query": "Иван",
  "ws_slug": "my-workspace"
}
```

```json
{
  "action": "create",
  "name": "Иван Петров",
  "email": "ivan@example.com",
  "ws_slug": "my-workspace"
}
```

```json
{
  "action": "update",
  "contact_slug": "petrov-ivan",
  "phone": "+7 999 123-45-67"
}
```

### CRM: Сделка (otask_crm_deal)

```json
{
  "action": "list_compact",
  "funnel": 3,
  "ws_slug": "my-workspace"
}
```

```json
{
  "action": "create",
  "name": "Лицензия Enterprise",
  "funnel_id": 3,
  "status_id": 7,
  "ws_slug": "my-workspace"
}
```

```json
{
  "action": "get",
  "deal_slug": "enterprise-lic",
  "ws_slug": "my-workspace"
}
```

### CRM: Воронка (otask_crm_funnel)

```json
{
  "action": "list",
  "ws_slug": "my-workspace"
}
```

```json
{
  "action": "create",
  "name": "Продажи B2B",
  "ws_slug": "my-workspace"
}
```

```json
{
  "action": "status_create",
  "funnel": 3,
  "name": "Переговоры",
  "color": "#FF5733",
  "ws_slug": "my-workspace"
}
```

---

## `otask_raw_request` — escape hatch (осторожно)

Typed tools покрывают почти все сценарии. **`otask_raw_request`** — прямой HTTP к `/api/v1/` для эндпоинтов, которых ещё нет в MCP, или для отладки расхождений с upstream.

### Когда использовать

| Ситуация | Рекомендация |
|----------|--------------|
| Есть typed tool (`otask_task_create`, `otask_payment_create`, …) | **Используйте typed tool** — схема, merge, hints |
| Эндпоинт отсутствует в реестре MCP | `otask_raw_request` после проверки path в `otask_endpoint_search` |
| Regression / сравнение payload с UI | Временно, с `OTASK_ENABLE_RAW_REQUEST=1`, только в test workspace |
| Meta-профиль + `otask_call` | **`otask_raw_request` заблокирован** через proxy — вызывайте напрямую (profile `core`/`full`) |

### Включение

По умолчанию инструмент **выключен** (`OTASK_ENABLE_RAW_REQUEST=0`).

```bash
# Только для доверенного оператора / отладки
export OTASK_ENABLE_RAW_REQUEST=1
export OTASK_TOOL_PROFILE=full   # raw_request не exposed в meta (6 tools)
```

В MCP-клиенте:

```yaml
env:
  OTASK_ENABLE_RAW_REQUEST: "1"
  OTASK_TOOL_PROFILE: "full"
```

### Guardrails (сервер)

- Разрешены только методы: `GET`, `POST`, `PUT`, `PATCH`, `DELETE`
- Path должен начинаться с `/api/v1/` (без absolute URL)
- Upload файлов не поддерживается
- Политика ролей и demo-safe defaults: [mcp-roles-and-guardrails.md](mcp-roles-and-guardrails.md) (Tier **B** — bypass)
- Общая безопасность: [SECURITY.md](../SECURITY.md)

### Пример

```json
{
  "method": "GET",
  "path": "/api/v1/ws/866076a5-0711-4045-8b42-00d5b1e6f70c/projects",
  "params": {"page": 1}
}
```

Ответ — стандартный MCP envelope (`ok`, `method`, `endpoint`, `data` / `error`).

**Production и демо:** держите `OTASK_ENABLE_RAW_REQUEST=0`. Предпочитайте typed tools и `otask_call` для hidden read/write в meta-профиле.

---

## Input Validation (`_validation.py`)

Начиная с v1.9.0, повторяющиеся сценарии валидации вынесены в общий модуль
`src/otask_mcp/tools/_validation.py`. Валидаторы возвращают человекочитаемую ошибку
вместо того, чтобы отправлять на API заведомо некорректные данные.

| Валидатор | Назначение |
|-----------|------------|
| `validate_email` | Формат email (`user@example.com`) |
| `validate_iso_date` | ISO-8601 даты (`2024-01-15`, `2024-01-15T12:00:00Z`) |
| `validate_amount` | Числовые суммы (int, float, строковое число) |
| `validate_positive_int` | Целые положительные числа (page, per_page, limit) |
| `validate_non_empty` | Непустые строки |

Ошибка валидации возвращается в стандартном формате:

```json
{
  "ok": false,
  "error": "Invalid date format: 'not-a-date' — expected ISO format (e.g. '2024-01-15' or '2024-01-15T12:00:00Z')",
  "status_code": null,
  "detail": null
}
```

Валидаторы уже интегрированы в: `crm.py`, `consolidated_crm.py`, `tasks_kanban.py`,
`tasks_mutations.py`, `members.py`, `finance.py`, `_pagination.py`.

---

## Destructive Confirmation (всегда включён)

Начиная с текущей версии, деструктивные операции (`otask_call` с delete/destroy/remove/archive)
всегда требуют двухшагового preview-гейта — никакая переменная окружения не нужна.

```python
# Шаг 1 — Preview (без сайд-эффектов)
otask_call(tool_name="otask_payments_delete", args={"ids": [123]})
# → ok=false, error_code="confirmation_required", entities, impact, retry

# Шаг 2 — Confirm (confirm_destructive — top-level, не внутри args)
otask_call(
    tool_name="otask_payments_delete",
    args={"ids": [123]},
    confirm_destructive=True,
)
```

**Раньше** (v1.8.1–v1.9.1) гейт включался через `OTASK_REQUIRE_CONFIRM_DESTRUCTIVE=1`.
Теперь он обязателен всегда. Переменные `OTASK_REQUIRE_CONFIRM_DESTRUCTIVE` и
`OTASK_DESTRUCTIVE_SKIP` больше не используются — удалите их из конфигурации.

Подробнее: [ADR-004](adr/ADR-004-destructive-preview-gate.md),
[агентский плейбук](agent-playbook.md#destructive-confirmation-gate).

---

## Response Shape Standardization

Все ответы инструментов следуют стандартной форме:

- **Успех:** `{"ok": true, "method": "GET", "endpoint": "/api/v1/...", "data": ...}`
- **Ошибка:** `{"ok": false, "error": "...", "status_code": ..., "detail": {...}}`
- **Доп. мета:** `_meta` с `cached`, `cache_age_seconds`, `changed_fields`, `previous_values`, `board` и другими полями.

Функции-помощники:
- `_make_error()` — создание стандартного error-ответа (всегда `ok: false`)
- `_normalize_success()` — обёртка успешного ответа с `ok: true`, `method`, `endpoint`, `data`
- `_normalize_error()` — обёртка ошибки API с hint и alternative_tool
- `_extract_response_meta()` — извлечение пагинации и системных мета-полей
- `_with_read_cache()` — добавление `_meta.cached` / `_meta.cache_age_seconds` при кэшировании

---

## Заметки

- Все инструменты принимают `ws_slug` — если не передан, используется `OTASK_DEFAULT_WS_SLUG` из env.
