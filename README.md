# oTask MCP

`otask-mcp` — локальный [MCP](https://modelcontextprotocol.io/) stdio-сервер для oTask API.

Подходит для Hermes, Cursor, Claude Desktop/Code, Codex CLI и других MCP-клиентов. Даёт typed-инструменты для задач, проектов, CRM, комментариев, финансов, хранилища и поиска.

## Статус

- Version: **1.1.1**
- Python: **3.11+**
- Архитектура: agent-first, compact ответы, доменная декомпозиция tools

---

## Ключевые возможности

- Typed MCP tools для oTask API (включая task/project/CRM/finance/storage).
- Профили инструментов для снижения tool-noise:
  - `meta` (default), `full`, `consolidated`, `core`, `tasks-only`, `crm-only`, `projects-only`, `ops`
- Consolidated action-tools (CRUD в одном инструменте) для экономии контекста у LLM-агентов.
- Domain filtering: `OTASK_TOOL_DOMAINS=tasks,crm,...`
- Short descriptions: `OTASK_SHORT_DESCRIPTIONS=1`
- Guarded escape hatch: `otask_raw_request` (выключен по умолчанию)
- Scenario-first инструменты:
  - `otask_tasks_compact_list`
  - `otask_tasks_for_member`
  - `otask_tasks_digest`
  - `otask_task_tree`
  - `otask_board_snapshot`
- Workspace/member resolve:
  - `otask_workspace_resolve(query="...")`
  - `otask_member_resolve(query="...")`

---

## Требования

- Python 3.11+
- Доступ к oTask API (default: `https://api.otask.ru`)
- oTask credentials:
  - `OTASK_USER`
  - `OTASK_PASSWORD`

---

## Быстрый старт

```bash
git clone https://github.com/pafozz/otask-mcp.git
cd otask-mcp
python -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
```

Создай `.env`:

```bash
cp .env.example .env
```

Минимально заполни:

```bash
OTASK_USER=...
OTASK_PASSWORD=...
```

Рекомендуемо:

```bash
OTASK_DEFAULT_WS_SLUG=your-workspace-uuid-slug
OTASK_TOOL_PROFILE=core
OTASK_SHORT_DESCRIPTIONS=1
```

Подгрузи env в shell:

```bash
set -a
source .env
set +a
```

Проверка импорта:

```bash
python -c "from otask_mcp.server import main; print('OK')"
```

Запуск:

```bash
python -m otask_mcp
# или
otask-mcp
```

---

## Переменные окружения

### Обязательные

- `OTASK_USER`
- `OTASK_PASSWORD`

### Основные

- `OTASK_BASE_URL` (default: `https://api.otask.ru`)
- `OTASK_DEFAULT_WS_SLUG` (рекомендуется)
- `OTASK_TIMEOUT` (default: `30`)
- `OTASK_MAX_RETRIES` (default: `3`)

### Контекст/профили инструментов

- `OTASK_TOOL_PROFILE` (default: `meta`)
- `OTASK_TOOL_INCLUDE` (CSV)
- `OTASK_TOOL_EXCLUDE` (CSV)
- `OTASK_TOOL_DOMAINS` (CSV: `tasks,projects,crm,members,finance,storage,articles,clients`)
- `OTASK_SHORT_DESCRIPTIONS` (`1`/`0`)

### Безопасность

- `OTASK_ENABLE_RAW_REQUEST` (default: `0`)

---

## Профили инструментов

- `meta` — discovery/control (`otask_tool_search`, `otask_tool_schema`, `otask_schema_summary`, `otask_call`, `otask_help`)
- `full` — все инструменты
- `consolidated` — action-based CRUD + scenario-first
- `core` — повседневный набор для агентных workflow
- `tasks-only` — только task-домен
- `crm-only` — только CRM
- `projects-only` — только project/board/report
- `ops` — task + project + member для операционных сценариев

Override порядок:
1. Профиль (`OTASK_TOOL_PROFILE`)
2. Добавления (`OTASK_TOOL_INCLUDE`)
3. Исключения (`OTASK_TOOL_EXCLUDE`)

---

## MCP конфиг (пример)

### Hermes (`~/.hermes/config.yaml`)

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

Больше примеров клиентов: `docs/client-config-examples.md`

---

## Безопасность по умолчанию

- Секреты только через env vars.
- `otask_raw_request` выключен по умолчанию.
- Ошибки редактируют чувствительные поля (token/password/secret).
- Рекомендуется держать креды в `~/.config/secrets.env` и source-ить только в командной строке запуска MCP.

См. также: `SECURITY.md`

---

## For AI agents

Use scenario-first routing instead of raw workspace-wide scans.

1. Start with discovery:
   - `otask_help(topic="tasks-overview")`
   - `otask_help(topic="all")`
2. Resolve workspace slug if needed:
   - `otask_workspace_resolve(query="My Workspace")`
3. Pull workspace context:
   - `otask_workspace_overview()`
4. Resolve performer:
   - `otask_member_resolve(query="John")`
5. Choose focused tool by scenario:
   - Assignee triage → `otask_tasks_for_member(...)`
   - Board state → `otask_board_snapshot(...)`
   - Subtask hierarchy → `otask_task_tree(...)`
   - Overdue/unassigned/review → `otask_tasks_digest(...)`
6. Create subtask in one call:
   - `otask_task_create_subtask(name="...", parent_slug="...")`
7. Update safely with merge semantics:
   - `otask_task_patch(task_slug="...", merge=True, ...)`

Recommended profile: `core` (or `consolidated` when you need wider coverage with lower token cost).

---

## Локальная разработка и качество

```bash
pytest -q
ruff check .
mypy src/otask_mcp
python -m pip wheel . --no-deps
pytest --cov=otask_mcp --cov-report=term-missing
```

CI workflows:
- `.github/workflows/ci.yml`
- `.github/workflows/quality.yml`
- `.github/workflows/nightly-drift.yml`

---

## Документация

- Быстрый старт: `docs/quickstart.md`
- Troubleshooting: `docs/troubleshooting.md`
- Cookbook: `docs/cookbook.md`
- Setup (Linux/macOS/Windows): `docs/setup-linux-macos-windows.md`
- Tool inventory: `docs/tool-inventory.md`
- Release checklist: `docs/release-checklist.md`
- Release governance: `docs/release-governance.md`

---

## Governance

- `LICENSE`
- `CHANGELOG.md`
- `SECURITY.md`
- `CONTRIBUTING.md`
- `.github/ISSUE_TEMPLATE/*`
- `.github/pull_request_template.md`
