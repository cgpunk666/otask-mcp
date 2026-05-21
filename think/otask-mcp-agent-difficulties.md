# Трудности агентов при работе с otask MCP

**Дата:** 21 мая 2026  
**Контекст:** Cursor-воркспейс `mcp_test`, MCP-сервер `user-otask`, workspace **Argument**  
**Источник:** анализ 4 сессий агентов в этом воркспейсе

---

## Сессии, на которых основан анализ

| Сессия | Задача |
|--------|--------|
| [Проверка MCP](7d90209f-50d8-43aa-9041-aa1fd1b988d0) | Проверка доступа к Argument, обновление MCP из GitHub |
| [Финансы и KB](4f642886-dc4a-4157-97f0-de90242d6ddb) | Анализ расходов, создание статьи в базе знаний |
| [Тестовый проект](d889603e-c38d-43fd-82c0-c39b9b7a8678) | Создание проекта, задач, приоритетов, подзадач |
| [Правила workspace](69b11d66-0b73-4413-b75e-67f9b0583b50) | Фиксация правила «только Argument» |

---

## Карта трудностей

| # | Проблема | Где проявилась | Сколько лишних шагов |
|---|----------|----------------|----------------------|
| 1 | Непонятный `ws_slug` | Проверка Argument | 2–3 вызова + правило в `.cursor/rules` |
| 2 | Нет справочников enum/ID | Задачи, приоритеты | 10+ grep/read/web search |
| 3 | «Чёрный ящик» `json_body` | `otask_task_update` | 4–5 итераций на задачу |
| 4 | Сломанный `otask_task_set_parent` | Подзадачи | 15+ попыток → `raw_request` |
| 5 | Баг `name` vs `title` | `otask_article_create` | 8+ попыток → Python-скрипт |
| 6 | Огромные ответы API | Финансы | Python-скрипт + ручной mapping категорий |
| 7 | 155 инструментов | Все сессии | Много чтения descriptor'ов |
| 8 | 403 без контекста | `otask_workspace_statistics` | Ложный «MCP сломан» |

---

## 1. Идентификация workspace

### Что было

Агент находил Argument через `otask_teams_list`, выяснял что имя `"Argument"` даёт **404**, а нужен UUID:

```
866076a5-0711-4045-8b42-00d5b1e6f70c
```

Это привело к отдельному workspace-правилу в `.cursor/rules/otask-argument-workspace.mdc`.

### Предложения

- **`otask_workspace_resolve(name)`** — по имени возвращает slug, id, роль пользователя
- **Дефолтный `ws_slug` из env** (`OTASK_DEFAULT_WS_SLUG`) — не передавать в каждом вызове
- **`serverUseInstructions`** с явным предупреждением: не использовать human name как slug
- В **`otask_teams_list`** возвращать поле `ws_slug_for_api` рядом с `name`

---

## 2. Недокументированная семантика полей

### Что было

- **`priority_id`**: для задач — **1–4**, для проектов — **100/200/300**. Агент узнал через web search и разбор существующих задач
- **`performers: [user_id]`** — не описано в `otask_task_create`
- При создании задачи `priority_id` **не применялся**, только через update
- **`otask_task_update`** требовал `name` и при частичном update **сбрасывал** дедлайн и приоритет

### Шкала приоритетов задач (выведена эмпирически)

| `priority_id` | Значение |
|-------------|----------|
| 1 | Низкий |
| 2 | Средний |
| 3 | Высокий |
| 4 | Критический |

> Не путать с проектными приоритетами `100 / 200 / 300`.

### Предложения

Добавить в description инструментов:

```json
"priority_id": "1=низкий, 2=средний, 3=высокий, 4=критический. НЕ путать с проектными 100/200/300"
"performers": "массив user_id из otask_members_list"
```

- **`otask_reference_data`** или расширить `otask_workspace_overview`:
  - шкала приоритетов задач
  - `type_id` платежей (100 доход / 200 расход)
  - mapping slug ↔ id для board/column
- **Типизированные параметры** вместо голого `json_body`:
  - `otask_task_update(task_slug, name?, priority_id?, performers?, end_at?, merge=true)`
- **Режим merge** — MCP сам читает задачу, мержит поля, шлёт полное тело
- **`performers` и `priority_id` в `otask_task_create`** с явной документацией

---

## 3. Сломанные или неполные инструменты

### `otask_task_set_parent` → 404

Инструмент шлёт `parent_slug`, рабочий API:

```
POST /tasks/{slug}/parent
Body: {"parent_id": <int>}
```

**Fix:** принимать `parent_slug` **или** `parent_id`, внутри резолвить slug → id.

### `otask_article_create` → баг `name` vs `title`

API ждёт `title`, MCP отправлял `name`. Агент ушёл в Python-клиент и `otask_raw_request`.

**Fix:** исправлено локально в `articles.py` — нужен release + перезапуск MCP. Добавить интеграционный тест «create → get → content not empty».

---

## 4. «Чёрный ящик» `otask_task_update`

Текущий descriptor:

> Update an oTask task with a caller-provided JSON body; empty bodies are rejected.

Агенту пришлось методом проб узнать обязательный набор полей:

- `name`
- `project_id`
- `board_id`
- `board_column_id`
- `priority_id`
- `performers`
- `end_at`

### Предложения

- JSON Schema для `json_body` с `required`, `enum`, примерами
- **`otask_task_patch`** — high-level partial update с auto-merge
- В ответе update возвращать **`changed_fields`** и **`ignored_fields`**
- Ошибки API проксировать с hint: «используй merge mode или передай name»

---

## 5. Объём данных и аналитика

### Что было

- `otask_payments_list` вернул 54 платежа в огромный JSON-файл
- Агент написал Python-скрипт для анализа
- Вручную захардкодил дерево категорий (40+ id → path), потому что API отдаёт плоский список без полного пути

### Предложения

- **`include_category_path: true`** в payments/categories — полный путь «Подписки / Игорь / GPT»
- **`otask_payments_summary`** — агрегация по категориям, регулярность, burn rate
- **`response_format: compact | full`** — compact без лишних вложенных объектов
- **`max_items` + cursor** — не отдавать 500 записей когда нужна аналитика

---

## 6. Discovery: 155 инструментов

Агенты тратили много шагов на grep по `mcps/user-otask/tools/` в поисках assign/priority/parent.

### Предложения

- **Tiered exposure:** базовый набор (~25 tools) + `otask_advanced_*` или profiles (`tasks`, `finance`, `kb`)
- **`otask_help(topic)`** — «как назначить исполнителя», «как создать подзадачу» с рабочим примером JSON
- **MCP Resources** (не tools): `cookbook.md`, `field-reference.json`, `common-errors.md`
- Группировка в description: `[tasks/write]`, `[finance/read]`

---

## 7. Ошибки и права доступа

### Что было

`otask_workspace_statistics` → **403** «недостаточно прав» без пояснения, что это нормально для admin-but-not-owner.

### Предложения

Стандартизировать ошибки:

```json
{
  "ok": false,
  "code": "FORBIDDEN",
  "hint": "Используй otask_workspace_overview",
  "alternative_tool": "otask_workspace_overview"
}
```

- В description помечать tools с частым 403
- **`otask_capabilities`** — что доступно текущему пользователю в workspace

---

## 8. Escape hatches как симптом

Когда high-level tools не работали, агенты уходили в:

- `otask_raw_request`
- прямой Python-клиент (`OtaskClient`)
- web search по api.otask.ru

Это сигнал, что MCP не покрывает happy path.

### Предложения

- Логировать использование `raw_request` → приоритет для добавления typed tool
- **`otask_task_create_subtask(parent_slug, name, ...)`** — one-shot create + link
- **`otask_article_create_rich(title, content_md)`** — create + verify content

---

## Приоритетный roadmap

### P0 — блокеры агентов

| Изменение | Эффект |
|-----------|--------|
| Fix `otask_task_set_parent` | Подзадачи без `raw_request` |
| Deploy fix `otask_article_create` (`title`) | KB без Python-скриптов |
| `task_update` с merge mode | −70% итераций на update задач |
| Reference data: priorities, payment types | −10 шагов discovery на сессию |

### P1 — снижение трения

| Изменение | Эффект |
|-----------|--------|
| `workspace_resolve` + env default ws_slug | Не нужны cursor rules для slug |
| Typed task fields в create/update | Меньше ошибок в параметрах |
| Structured errors с `hint` + `alternative_tool` | Меньше ложных «MCP сломан» |

### P2 — UX и масштаб

| Изменение | Эффект |
|-----------|--------|
| `payments_summary` | Финансовый анализ без Python |
| Tool tiers (155 → ~25 базовых) | Быстрее выбор инструмента |
| Compact response format | Меньше токенов, быстрее анализ |

---

## Вывод

MCP **работает** — базовые read/write проходят. Узкие места:

1. **Несовпадение контракта** MCP ↔ API (`title`, `parent_id`, partial update)
2. **Недостаток domain-контекста** в schemas (enum, обязательные поля, merge semantics)
3. **Слишком низкоуровневый API** для LLM-агентов (`json_body`, 155 tools, сырые JSON на тысячи строк)

Самый быстрый ROI: **merge-update для задач**, **fix set_parent**, **reference data в overview**, **deploy article fix** — это закрывает ~80% боли из реальных сессий.

---

## Связанные артефакты

- Workspace rule: `.cursor/rules/otask-argument-workspace.mdc`
- Репозиторий MCP: https://github.com/pafozz/otask-mcp
- Локальная копия: `X:\Cursor\otask-mcp`
- Argument ws_slug: `866076a5-0711-4045-8b42-00d5b1e6f70c`
