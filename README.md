# oTask MCP

`otask-mcp` — локальный [MCP](https://modelcontextprotocol.io/) stdio-сервер для oTask.  
Он подключается к агентным средам (Hermes, Cursor, Claude, OpenClaw и другим MCP-клиентам) и даёт инструменты для работы с проектами, задачами, комментариями и поиском.

## Что умеет

- Типизированные обёртки для auth / teams / projects / tasks / comments / search.
- Локальный поиск по каталогу endpoint’ов (без сети).
- Guarded `raw_request` для нестандартных endpoint’ов.

## Безопасность по умолчанию

- Секреты только через переменные окружения.
- `OTASK_ENABLE_RAW_REQUEST=0` по умолчанию.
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

## Инструменты (v1)

- `otask_health`
- `otask_auth_status`
- `otask_teams_list`
- `otask_projects_list`
- `otask_project_get`
- `otask_tasks_list`
- `otask_task_get`
- `otask_task_create`
- `otask_task_update`
- `otask_comments_list`
- `otask_comment_add`
- `otask_global_search`
- `otask_endpoint_search`
- `otask_raw_request` (guarded, disabled by default)
