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

- Версия: **1.2.0**
- Python: **3.11+**
- Инструментов: **174** (169 domain + 5 discovery, включая `otask_call_batch`)
- Default профиль инструментов: **`meta`** (минимум tool-noise)
- Ключевые фичи: batch-вызовы, response compaction (auto-strip метаданных), schema cache, search auto-expand (рус→англ / domain синонимы)
- Режимы работы (профили):
  - `meta` — discovery/scenario-first, минимальный набор для навигации и роутинга.
  - `core` — повседневная работа по задачам/проектам без лишнего шума.
  - `consolidated` — компактный универсальный набор для mixed-use.
  - `full` — полный каталог инструментов для edge-cases и глубокого админства.
  - scoped-профили — узкие доменные срезы (tasks/crm/projects/finance и т.д.).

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

## For AI agents

Use scenario-first routing:
1. `otask_help(topic="tasks-overview")`
2. `otask_workspace_resolve(query="...")` (if needed)
3. `otask_workspace_overview()`
4. `otask_member_resolve(query="...")`
5. Choose focused tools:
   - `otask_tasks_for_member(...)`
   - `otask_board_snapshot(...)`
   - `otask_task_tree(...)`
   - `otask_tasks_digest(...)`
6. Use safe updates: `otask_task_patch(..., merge=True)`

**New in v1.2.0:** batch multiple reads with `otask_call_batch`:
```json
[
  {"tool_name": "otask_tasks_for_member", "args": {"performer": "John"}},
  {"tool_name": "otask_members_list", "args": {}},
  {"tool_name": "otask_workspace_overview", "args": {}}
]
```
One round-trip instead of three. All calls are independent — a failure in one doesn't stop others.

Avoid defaulting to raw workspace-wide scans when compact/scenario tools are enough.
