# oTask MCP

`otask-mcp` — локальный [MCP](https://modelcontextprotocol.io/) stdio-сервер для oTask.  
Он подключается к агентным средам (Hermes, Cursor, Claude, OpenClaw и другим MCP-клиентам) и даёт инструменты для работы с проектами, задачами, комментариями и поиском.

## Что умеет

- Типизированные обёртки для auth / teams / projects / project boards / tasks / CRM / comments / search.
- Локальный поиск по каталогу endpoint’ов (без сети).
- Guarded `raw_request` для нестандартных endpoint’ов.
- Runtime reuses one in-process oTask client/token per config to avoid repeated `POST /auth/login` calls and reduce login rate-limit risk.

## Безопасность по умолчанию

- Секреты только через переменные окружения.
- `OTASK_ENABLE_RAW_REQUEST=0` по умолчанию. Для нестандартных endpoint’ов можно осознанно включить guarded escape hatch через `OTASK_ENABLE_RAW_REQUEST=1`; предпочтительнее добавлять typed wrappers под частые сценарии.
- Smoke-скрипт не печатает секреты.
- Редакция чувствительных полей в ошибках (token/password/secret и т.д.).

---

## Требования

- Python 3.11+
- Доступ к oTask API (по умолчанию `https://api.otask.ru`)
- Учётные данные oTask:
  - `OTASK_USER`
  - `OTASK_PASSWORD`

---

## Быстрая установка

```bash
git clone https://github.com/pafozz/otask-mcp.git otask-mcp
cd otask-mcp
python -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
```

---

## Настройка переменных окружения

1. Создай локальный env-файл:

```bash
cp .env.example .env
```

2. Заполни `.env`:

- Обязательные:
  - `OTASK_USER`
  - `OTASK_PASSWORD`
- Опциональные:
  - `OTASK_BASE_URL` (дефолт `https://api.otask.ru`)
  - `OTASK_DEFAULT_WS_SLUG`
  - `OTASK_TIMEOUT` (дефолт `30`)
  - `OTASK_ENABLE_RAW_REQUEST` (дефолт `0`)

3. Подгрузи переменные в текущую сессию:

```bash
set -a
source .env
set +a
```

---

## Проверка подключения (smoke test)

```bash
python scripts/smoke_otask.py
```

Ожидаемое поведение:
- если нет обязательных env — быстрый безопасный fail;
- секреты не выводятся;
- при валидных env выполняется низкорисковый `GET /api/v1/teams`.

---

## Запуск MCP-сервера

```bash
python -m otask_mcp
```

или

```bash
otask-mcp
```

---

## Подключение в разные среды

Ниже минимальные шаблоны. Полные примеры: `docs/client-config-examples.md`.

### 1) Hermes

`~/.hermes/config.yaml`

```yaml
mcpServers:
  otask:
    command: bash
    args:
      - -lc
      - source ~/.config/secrets.env && exec python -m otask_mcp
    env:
      OTASK_BASE_URL: https://api.otask.ru
      OTASK_ENABLE_RAW_REQUEST: "0"
```

Проверка:

```bash
hermes mcp test otask
```

### 2) Cursor

Открой MCP config Cursor и добавь сервер:

```json
{
  "mcpServers": {
    "otask": {
      "command": "bash",
      "args": ["-lc", "source ~/.config/secrets.env && exec python -m otask_mcp"],
      "env": {
        "OTASK_BASE_URL": "https://api.otask.ru",
        "OTASK_ENABLE_RAW_REQUEST": "0"
      }
    }
  }
}
```

### 3) Claude Desktop / Claude Code

В MCP-конфиг Claude:

```json
{
  "mcpServers": {
    "otask": {
      "command": "bash",
      "args": ["-lc", "source ~/.config/secrets.env && exec python -m otask_mcp"],
      "env": {
        "OTASK_BASE_URL": "https://api.otask.ru",
        "OTASK_ENABLE_RAW_REQUEST": "0"
      }
    }
  }
}
```

### 4) OpenClaw

Для OpenClaw (stdio MCP):

```json
{
  "servers": {
    "otask": {
      "command": "bash",
      "args": ["-lc", "source ~/.config/secrets.env && exec python -m otask_mcp"],
      "env": {
        "OTASK_BASE_URL": "https://api.otask.ru",
        "OTASK_ENABLE_RAW_REQUEST": "0"
      }
    }
  }
}
```

> В некоторых клиентах ключ называется `mcpServers`, в некоторых `servers`.

### 5) Codex CLI (OpenAI Codex)

Если используешь Codex как агентную среду с MCP, добавь `otask-mcp` как stdio MCP server в конфиг Codex.

Пример (JSON):

```json
{
  "mcpServers": {
    "otask": {
      "command": "bash",
      "args": ["-lc", "source ~/.config/secrets.env && exec python -m otask_mcp"],
      "env": {
        "OTASK_BASE_URL": "https://api.otask.ru",
        "OTASK_ENABLE_RAW_REQUEST": "0"
      }
    }
  }
}
```

Проверка:
- запусти Codex с включённым MCP-конфигом;
- убедись, что инструменты `otask_*` видны в списке доступных tools.

> Если у тебя в Codex другая схема ключей (`servers` вместо `mcpServers`) — используй тот же блок сервера с нужным верхним ключом.

### 6) Generic stdio MCP client

```json
{
  "command": "bash",
  "args": ["-lc", "source ~/.config/secrets.env && exec python -m otask_mcp"],
  "env": {
    "OTASK_BASE_URL": "https://api.otask.ru",
    "OTASK_ENABLE_RAW_REQUEST": "0"
  }
}
```

---

## Troubleshooting

Смотри:
- `docs/quickstart.md`
- `docs/troubleshooting.md`
- `docs/release-checklist.md`

## Governance и процессы

- `LICENSE`
- `CHANGELOG.md`
- `SECURITY.md`
- `CONTRIBUTING.md`
- `.github/ISSUE_TEMPLATE/*`
- `.github/pull_request_template.md`

## CI / Quality

- GitHub Actions:
  - `.github/workflows/ci.yml` (pytest + wheel build)
  - `.github/workflows/quality.yml` (ruff + mypy)
- Локальные проверки:

```bash
pytest -q
ruff check .
mypy src/otask_mcp
python -m pip wheel . --no-deps
pytest --cov=otask_mcp --cov-report=term-missing
```

## Доп. документация

- `docs/cookbook.md`
- `docs/setup-linux-macos-windows.md`

---

## Тесты

```bash
python -m pytest -q
```

---

## Работа с задачами без больших JSON

`otask_tasks_list` оставляет raw-ответ oTask, но теперь принимает дополнительные фильтры, которые прокидываются в `/api/v1/ws/{ws_slug}/tasks`:

- пагинация: `page`, `per_page`
- участник/исполнитель: `performer`
- статус: `status_id`
- дедлайн: `end_at_from`, `end_at_to`
- старт: `start_at_from`, `start_at_to`
- создание: `created_at_from`, `created_at_to`

Для агентных сценариев предпочтительнее `otask_tasks_compact_list`: он использует deadline-фильтры `date_from/date_to` → `end_at_from/end_at_to`, поддерживает тот же основной набор фильтров (`project`, `performer`, `tag`, `priority`, `column_value`, `status_id`, даты) и возвращает компактный ответ: `count`, `meta`, `items[]` с полями вроде `id`, `slug`, `title`, `end_at`, `localtz_end_at`, `status`, `column`, `performers`, `project`, `priority`, `url`. Если всё же нужен исходный ответ, передай `include_raw=true`.

---

## Работа с project boards для создания задач

Use catalog-backed read-only board endpoints before `otask_task_create` so agents can discover safe `board_id` / `board_column_id` values without enabling `otask_raw_request`:

- `otask_project_boards_list(project_slug, ws_slug?)` returns the raw board payload from `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/boards`.
- `otask_project_boards_compact_list(project_slug, ws_slug?, include_raw=false)` returns `count`, `meta`, and compact `items[]` with `id`, `slug`, `name`, `position`, and any embedded `columns[]`/statuses found in the boards payload. If the API does not embed columns for a workspace/project, `columns` is an empty list.
- `otask_project_board_tasks_list(project_slug, board_slug, ws_slug?)` returns the raw read-only board task payload from `GET /api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}` for additional inspection.

---

## Работа с CRM без больших JSON

CRM-инструменты используют read-only endpoint’ы oTask и не требуют включать `otask_raw_request`:

- `otask_crm_funnels_list` — список воронок: `GET /api/v1/ws/{ws_slug}/crm/funnels`.
- `otask_crm_funnel_statuses_list` — статусы воронок: `POST /api/v1/ws/{ws_slug}/crm/funnels/statuses`, тело собирается из `funnel_id`, `funnel`, `include_archive` без `None`-полей.
- `otask_crm_deals_list` — raw-ответ сделок по воронке: `POST /api/v1/ws/{ws_slug}/crm/funnels/{funnel}/deals/list` с фильтрами `page`, `per_page`, `query`, `status_id`.
- `otask_crm_deals_compact_list` — компактные сделки (`count`, `meta`, `items[]`) с полями `id`, `slug`, `title`, `amount`, `status`, `funnel`, `contact`, `company`, `responsible`, `performers`, даты и `url`; `include_raw=true` добавляет исходный ответ.
- `otask_crm_contacts_list` и `otask_crm_companies_list` — компактные контакты/компании через POST-пагинацию (`page`, `per_page`, `query`), с `include_raw=true` при необходимости.

---

## Инструменты (v1)

- `otask_health`
- `otask_auth_status`
- `otask_teams_list`
- `otask_projects_list`
- `otask_project_get`
- `otask_project_boards_list`
- `otask_project_boards_compact_list`
- `otask_project_board_tasks_list`
- `otask_tasks_list`
- `otask_tasks_compact_list`
- `otask_crm_funnels_list`
- `otask_crm_funnel_statuses_list`
- `otask_crm_deals_list`
- `otask_crm_deals_compact_list`
- `otask_crm_contacts_list`
- `otask_crm_companies_list`
- `otask_task_get`
- `otask_task_create`
- `otask_task_update`
- `otask_comments_list`
- `otask_comment_add`
- `otask_global_search`
- `otask_endpoint_search`
- `otask_raw_request` (guarded, disabled by default)
