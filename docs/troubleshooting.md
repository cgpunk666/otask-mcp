# Диагностика проблем (Troubleshooting)

> Актуально для `otask-mcp v1.8.0+`

## `otask_auth_status`: нет кредов

**Симптом**
- `OTASK_USER and OTASK_PASSWORD are required...`

**Причина**
- env-переменные заданы только в терминале, но не в конфиге MCP-хоста.

**Что делать**
- Пропиши env в конфиге клиента (Hermes/Cursor/Claude и т.д.).
- Перезапусти MCP-хост.

---

## `ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured`

**Причина**
- Вызван workspace-scoped инструмент без `ws_slug`, и `OTASK_DEFAULT_WS_SLUG` не задан.

**Что делать**
- Либо добавь `OTASK_DEFAULT_WS_SLUG`, либо передавай `ws_slug` в аргументах.

---

## `OTASK_TIMEOUT must be a number`

**Причина**
- Невалидное значение `OTASK_TIMEOUT`.

**Что делать**
- Используй число, например `30` или `12.5`.

---

## Ошибки сети / connection failures

**Проверь**
- `OTASK_BASE_URL` (по умолчанию `https://api.otask.ru`)
- исходящий доступ в сеть с машины, где запущен MCP
- увеличенный timeout: `OTASK_TIMEOUT=60`

---

## Повторы запросов (5xx / network)

Сервер автоматически ретраит временные ошибки:
- по умолчанию до **3** попыток (`OTASK_MAX_RETRIES`)
- ретраи только для `GET`
- backoff + jitter

Если после ретраев всё равно ошибка:
- проверь статус oTask API,
- увеличь `OTASK_MAX_RETRIES`,
- посмотри коды ошибок в логах.

---

## Kanban endpoint даёт 404, но авторизация работает

**Причина**
- В некоторых workspace kanban-модуль недоступен по тарифу/правам.

**Что делать**
- `error_code: feature_unavailable` для `/kanbans*` — ожидаемое поведение, не баг MCP.
- `failed` без feature-метки — уже повод разбирать контракт/транспорт.

---

## `otask_raw_request` «не работает»

**Это нормально, если**
- `OTASK_ENABLE_RAW_REQUEST=0` (по умолчанию).

**Что делать**
- Оставляй выключенным для обычной работы.
- Включай только под конкретный кейс.
- Даже при включении разрешены только относительные пути `/api/v1/` и allow-listed методы.

---

## Профиль не применился / не то число инструментов

**Симптом**
- Ожидал узкий профиль, а получил полный набор инструментов.

**Причина**
- `OTASK_TOOL_PROFILE` не проброшен в MCP-хост.
- Опечатка в имени профиля.

**Что делать**
- Проверь env именно в конфиге хоста.
- Валидные профили: `meta`, `full`, `consolidated`, `core`, `tasks-only`, `crm-only`, `projects-only`, `ops`.
- Перезапусти хост.
- Проверь стартовый лог на `Unknown OTASK_TOOL_PROFILE`.

---

## `OTASK_TOOL_DOMAINS` не срабатывает

**Причина**
- Неизвестное имя домена.

**Что делать**
- Используй: `tasks`, `crm`, `projects`, `clients`, `members`, `finance`, `storage`, `articles`, `accounts`, `misc`, `system`.
- Неизвестные домены дают warning, но не падают.
- Фильтрация по доменам применяется поверх профиля (intersection).

---

## Ошибка action у consolidated-инструмента

**Причина**
- Неверный `action` или инструмент исключён профилем.

**Что делать**
- Проверь схему инструмента и доступные `action`.
- Если нужен legacy вызов — используй `OTASK_TOOL_PROFILE=full`.
- Проверить активный профиль можно через `otask_auth_status`.

---

## Контекст/токены переполнены в MCP-клиенте

**Симптом**
- Клиент падает по context/token limit.

**Что делать**
- Переключи профиль на `consolidated` или `core`.
- Включи `OTASK_SHORT_DESCRIPTIONS=1`.
- Используй scoped профили (`tasks-only`, `crm-only`, ...).
- Добавь `OTASK_TOOL_DOMAINS=tasks,crm`.
- Убирай лишние tools через `OTASK_TOOL_EXCLUDE`.

---

## Clients API возвращает 404 (`feature_unavailable`)

**Причина**
- Модуль legacy clients может быть выключен в workspace.

**Что делать**
- Используй CRM-инструменты (`otask_crm_company*`, `otask_crm_contact*`).
- `feature_unavailable` в этом кейсе — ожидаемо.

---

## Storage: upstream HTTP 500

**Симптом**
- `otask_storage_browse`/`otask_storage_upload` дают 500 и `error_code: upstream_error`.

**Причина**
- Проблема на стороне API oTask.

**Что делать**
- Повтори позже или эскалируй в поддержку oTask.
- Это обычно не фиксится внутри MCP-сервера.

---

## Риски утечки секретов

**Что уже есть**
- редактирование чувствительных полей в ошибках,
- скрытие секретов в repr/config.

**Операционные правила**
- не коммить `.env`,
- держи секреты в secret manager,
- при подозрении утечки сразу ротируй креды.

---

## KB / task description: `_meta` format warnings

**Симптом**
- После `otask_article_create` / `otask_article_update` в ответе есть `_meta.content_format_warning`, `content_link_warning`, или `content_checkbox_warning`.
- После `otask_task_create` / `otask_task_patch` — `_meta.description_*_warning`.

**Причина**
- Контент выглядит как Markdown, содержит запрещённые ссылки (`api.otask.ru`, `/articles/`), голые URL без `<a href>`, или unicode ☐/☑ вместо todo-list.

**Что делать**
1. Перед записью загрузи правила: `otask_help(topic='articles')` или `otask_list_prompts(name='kb-markup')` для KB; `otask_help(topic='task-description')` или `otask_list_prompts(name='task-description-markup')` для описания задачи.
2. Перепиши контент в CKEditor HTML (см. [cookbook.md](cookbook.md#knowledge-base--ckeditor-html)).
3. Внутренние ссылки: `/ws/{ws_slug}/document/{slug}` (KB) или `/ws/{ws_slug}/tasks/{slug}` (задача).
4. Повтори create/update и убедись, что предупреждений в `_meta` нет.

**Клиент без MCP prompts UI**
- Используй `otask_list_prompts` — тот же текст, что у native prompts `kb-markup`, `task-description-markup`, `kb-links`.

---

## Known API limitations (MCP workarounds)

| Tool | Issue | Notes |
|------|-------|-------|
| `otask_task_set_reminder` | API-side 422 on some payloads | MCP normalizes `remind_at` and retries form-encoded body; full fix pending backend |
| `otask_crm_company_create` / `otask_crm_company_update` | `website` field not persisted by API | MCP maps `website` → `url`; verify in UI after create/update |
| `otask_task_calendar` | No weekly calendar route | Falls back to `GET /tasks/month-calendar` when weekly returns 404 |

---

## Validation errors (v1.9.0+)

**Симптом:** `Invalid date format`, `Invalid email format`, `'amount' must be a numeric value`.

**Причина:** Входные параметры не прошли локальную валидацию в `_validation.py`. Ошибка возвращается сразу, без отправки запроса к API.

**Что делать:**
- Даты: используй ISO-8601 (`2024-01-15` или `2024-01-15T12:00:00Z`).
- Email: `user@example.com`.
- Суммы: число (int/float), не строка с валютой.
- Положительные числа (page, per_page, limit): целое число ≥ 1.

---

## `confirm_destructive` doesn't work / destructive calls go straight through

**Симптом:** Delete/remove/archive операции выполняются без запроса подтверждения, даже если передаёшь `confirm_destructive: true` или ожидаешь preview.

**Причина:** `confirm_destructive` — **opt-in** механизм. По умолчанию (без `OTASK_REQUIRE_CONFIRM_DESTRUCTIVE=1`) все деструктивные вызовы выполняются немедленно с переданными аргументами. Параметр `confirm_destructive` просто игнорируется.

**Что делать:**
- Установи `OTASK_REQUIRE_CONFIRM_DESTRUCTIVE=1` в конфиге MCP-хоста.
- После включения первый вызов вернёт preview (entities, impact, retry).
- Передай `confirm_destructive=True` как **top-level** параметр `otask_call` / `otask_call_batch` (не внутри `args`).
- Для исключения отдельных инструментов: `OTASK_DESTRUCTIVE_SKIP=otask_task_archive`.

---

## Response shape changed / unexpected fields

**Симптом:** Раньше ответ выглядел как `{"data": [...]}`, а теперь содержит `{"ok": true, "method": "...", "endpoint": "...", "data": [...]}`. Или наоборот — раньше ошибка возвращала сырой текст, теперь структурированный JSON.

**Причина:** v1.9.0+ внедрила стандартизацию ответов (`_make_error`, `_normalize_success`, `_normalize_error`). Все инструменты теперь следуют единому формату.

**Новый формат успеха:**
```json
{"ok": true, "method": "GET", "endpoint": "/api/v1/...", "data": ...}
```

**Новый формат ошибки:**
```json
{"ok": false, "error": "...", "status_code": 422, "detail": {...}, "hint": "...", "alternative_tool": "..."}
```

**Что делать:** Обнови агентские промпты и логику парсинга — парси `data` только когда `ok: true`. Для ошибок используй `error` и `hint` вместо сырого текста.
