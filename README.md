# oTask MCP

`otask-mcp` — MCP stdio-сервер для oTask API.

Он подключается к Hermes, Cursor, Claude Desktop/Code, Codex CLI и другим MCP-клиентам и даёт инструменты для:
- задач и подзадач
- проектов и досок
- CRM
- комментариев
- финансов
- файлового хранилища

## Коротко о важном

- Версия: **1.3.1**
- Python: **3.11+**
- Инструментов: **183** (full profile; meta — 6 discovery tools, incl. `otask_call_batch`)
- Тестов: **658**
- Default профиль инструментов: **`meta`** (минимум tool-noise)
- Ключевые фичи: batch-вызовы, response compaction (auto-strip метаданных), schema cache, search auto-expand (124-term RU→EN словарь / domain синонимы), bulk workspace cleanup
- Режимы работы (профили):
  - `meta` — discovery/scenario-first, минимальный набор для навигации и роутинга.
  - `core` — повседневная работа по задачам/проектам без лишнего шума.
  - `consolidated` — компактный универсальный набор для mixed-use.
  - `full` — полный каталог инструментов для edge-cases и глубокого админства.
  - scoped-профили — узкие доменные срезы (tasks/crm/projects/finance и т.д.).

### Новое в v1.3.1

- **Теги задач:** `otask_tags_list`, `otask_task_tag_add`, `otask_task_tag_remove`, `otask_task_tags_list`
- **CRM get:** `otask_crm_company_get`, `otask_crm_contact_get`
- **Доски:** `otask_project_board_columns_list`
- Исправления: `tasks_list` search/limit, обязательный `type` в payments, onboarding в `otask_help`, UUID `project_slug`, сохранение тегов в `task_patch`, единая pagination `limit`/`page`

### Новое в v1.3.0

- `otask_workspace_cleanup` — массовая очистка сущностей по префиксу имени (`dry_run` + `confirm`)
- `otask_crm_company_update` — обновление полей CRM-компании
- Wave 4 fixes: reminder body, calendar fallback, status resolution, schema discovery для hidden tools

---

## Быстрый старт

```bash
git clone https://github.com/pafozz/otask-mcp.git
cd otask-mcp
python -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
cp .env.example .env
```

Минимальный `.env`:

```bash
OTASK_USER=...
OTASK_PASSWORD=...
```

Рекомендуемый `.env`:

```bash
OTASK_DEFAULT_WS_SLUG=your-workspace-uuid-slug
OTASK_TOOL_PROFILE=core
OTASK_SHORT_DESCRIPTIONS=1
```

Запуск:

```bash
set -a && source .env && set +a
python -m otask_mcp
# или: otask-mcp
```

---

## Базовые настройки

- `OTASK_BASE_URL` (default: `https://api.otask.ru`)
- `OTASK_TIMEOUT` (default: `30`)
- `OTASK_MAX_RETRIES` (default: `3`)
- `OTASK_ENABLE_RAW_REQUEST` (default: `0`)
- `OTASK_TOOL_PROFILE` (default: `meta`)

Если нужен полный список переменных и профилей — см. [docs/quickstart.md](docs/quickstart.md).

---

## Подключение к Hermes

Пример `~/.hermes/config.yaml`:

```yaml
mcp_servers:
  otask:
    command: "bash"
    args: ["-lc", "source ~/.config/secrets.env && exec python -m otask_mcp"]
    env:
      OTASK_BASE_URL: "https://api.otask.ru"
      OTASK_ENABLE_RAW_REQUEST: "0"
      OTASK_TOOL_PROFILE: "core"
      OTASK_SHORT_DESCRIPTIONS: "1"
```

Проверка:

```bash
hermes mcp test otask
```

---

## Безопасность

- Не храните креды в репозитории.
- Передавайте секреты только через env vars.
- `otask_raw_request` выключен по умолчанию.

Подробнее: [SECURITY.md](SECURITY.md)

---

## Документация

- Быстрый старт и env: [docs/quickstart.md](docs/quickstart.md)
- Конфиги клиентов MCP: [docs/client-config-examples.md](docs/client-config-examples.md)
- Troubleshooting: [docs/troubleshooting.md](docs/troubleshooting.md)
- Cookbook: [docs/cookbook.md](docs/cookbook.md)
- Полный каталог инструментов: [docs/tool-inventory.md](docs/tool-inventory.md)

---

## otask_tool_search

Discovery-инструмент для поиска по полному каталогу (включая tools, скрытые текущим профилем). Каждый результат содержит `exposed`, `category`, `required_params`, `related_tools` и `example_args`.

**Русский язык:** 124-term RU→EN словарь — запросы вроде `задача`, `сделка`, `исполнитель` автоматически переводятся перед матчингом. При срабатывании перевода или domain-синонимов в ответе будет `auto_expanded: true`.

**Фильтр `category`:** `tasks`, `projects`, `finance`, `crm`, `storage`, `articles`, `members`, `workspace`, `discovery`.

Пример:

```json
{
  "query": "задача",
  "category": "tasks"
}
```

Дополнительные фильтры: `domain`, `action` (`read`/`write`), `read_only`.

---

## For AI agents

**Workspace slug обязателен:** передавай `ws_slug` (UUID) в каждый workspace-scoped вызов или задай `OTASK_DEFAULT_WS_SLUG`. Имя workspace как строка даст 404.

Scenario-first routing:

1. `otask_help(topic="tasks-overview")` — workflow и релевантные tools
2. `otask_tool_search(query="...", category="tasks")` — discovery с RU-поддержкой и `required_params`
3. `otask_workspace_resolve(query="...")` (если slug неизвестен)
4. `otask_workspace_overview(ws_slug="...")`
5. `otask_member_resolve(query="...", ws_slug="...")`
6. Выбери focused tools:
   - `otask_tasks_for_member(...)`
   - `otask_board_snapshot(...)`
   - `otask_task_tree(...)`
   - `otask_tasks_digest(...)`
7. Безопасные обновления: `otask_task_patch(..., merge=True)`

**Batch reads (v1.2.0+):** несколько чтений одним round-trip через `otask_call_batch`:

```json
[
  {"tool_name": "otask_tasks_for_member", "args": {"performer": "John", "ws_slug": "866076a5-0711-4045-8b42-00d5b1e6f70c"}},
  {"tool_name": "otask_members_list", "args": {"ws_slug": "866076a5-0711-4045-8b42-00d5b1e6f70c"}},
  {"tool_name": "otask_workspace_overview", "args": {"ws_slug": "866076a5-0711-4045-8b42-00d5b1e6f70c"}}
]
```

**Bulk cleanup (v1.3.0):** `otask_workspace_cleanup(prefix="...", dry_run=True)` — сначала dry-run, затем `confirm=True`.

Избегай raw workspace-wide scans, когда хватает compact/scenario tools.

---

## Known limitations

| Tool | Issue | Workaround |
|------|-------|------------|
| `otask_task_set_reminder` | API-side bug (422 на части payload) | Workaround в MCP есть; полный fix — на стороне backend |
| `otask_crm_company_create` / `otask_crm_company_update` | Поле `website` не сохраняется в API | MCP маппит `website` → `url`; persistence зависит от backend |
| `otask_task_calendar` | Нет weekly view в API | Fallback на `month_calendar` |

Подробнее: [docs/troubleshooting.md](docs/troubleshooting.md)
