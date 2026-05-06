# Cookbook: практические сценарии

Ниже — типовые сценарии использования инструментов `otask-mcp` из MCP-клиента.

> Обновлено для v0.6.2: используйте `scripts/live_contract_smoke.py` для раздельной диагностики `expected_feature_unavailable` vs реальных endpoint-сбоев; для релизной проверки запускайте `scripts/release_preflight.py`.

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

## Knowledge Base

### Создать статью

Инструмент: `otask_article_create`

```json
{
  "name": "Онбординг для новых сотрудников",
  "content": "## Шаг 1\nПолучить доступ к...",
  "ws_slug": "my-workspace"
}
```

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

## Заметки

- Для production-сценариев держите `OTASK_ENABLE_RAW_REQUEST=0`.
- Для нестандартного API используйте `otask_raw_request` только при явной необходимости.
- Все инструменты принимают `ws_slug` — если не передан, используется `OTASK_DEFAULT_WS_SLUG` из env.
