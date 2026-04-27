# Cookbook: практические сценарии

Ниже — типовые сценарии использования инструментов `otask-mcp` из MCP-клиента.

## 1) Создать задачу

Инструмент: `otask_task_create`

Пример payload:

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

## 2) Обновить задачу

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

## 3) Добавить комментарий к задаче

Инструмент: `otask_comment_add`

```json
{
  "task_slug": "TASK-1001",
  "ws_slug": "my-workspace",
  "comment": "Чеклист обновлён, прошу ревью"
}
```

## 4) Глобальный поиск по workspace

Инструмент: `otask_global_search`

```json
{
  "ws_slug": "my-workspace",
  "query": "релиз чеклист"
}
```

## 5) Локальный endpoint search (без сети)

Инструмент: `otask_endpoint_search`

```json
{
  "query": "comments",
  "section": "tasks",
  "limit": 10
}
```

## Заметки

- Для production-сценариев держите `OTASK_ENABLE_RAW_REQUEST=0`.
- Для нестандартного API используйте `otask_raw_request` только при явной необходимости.
