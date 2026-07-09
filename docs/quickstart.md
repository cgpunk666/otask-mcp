# Быстрый старт

Этот гайд поднимает `otask-mcp` за ~5 минут и даёт безопасную базовую проверку.

## 1) Что нужно заранее

- Python 3.11+
- Логин/пароль от oTask
- Доступ к API oTask (по умолчанию `https://api.otask.ru`)

## 2) Установка

```bash
git clone https://github.com/pafozz/otask-mcp.git otask-mcp
cd otask-mcp
python -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
```

## 3) Настройка `.env`

```bash
cp .env.example .env
```

Обязательные переменные:

- `OTASK_USER`
- `OTASK_PASSWORD`

Рекомендуемые:

- `OTASK_DEFAULT_WS_SLUG`
- `OTASK_TIMEOUT` (по умолчанию `30`)
- `OTASK_MAX_RETRIES` (по умолчанию `3`)

Безопасность:

- оставляй `OTASK_ENABLE_RAW_REQUEST=0`, если нет явной задачи для raw endpoint.
- Деструктивные операции (delete/destroy/remove/archive) **всегда** требуют двухшагового preview/confirm — см. [Agent Playbook](agent-playbook.md#destructive-confirmation-gate).

Профили инструментов:

- `OTASK_TOOL_PROFILE` — `meta` (по умолчанию), `full`, `consolidated`, `core`, `tasks-only`, `crm-only`, `projects-only`, `ops`
- `OTASK_TOOL_DOMAINS` — ограничение по доменам, например `tasks,crm`
- `OTASK_SHORT_DESCRIPTIONS=1` — сокращает описания инструментов

Подгрузи env в shell:

```bash
set -a
source .env
set +a
```

## 4) Проверка установки

```bash
python -c "from otask_mcp.server import main; print('OK')"
```

Проверяет, что пакет и импорты в порядке. Дополнительно можно проверить валидацию:

```bash
python -c "from otask_mcp.tools._validation import validate_email, validate_iso_date; print('Validation OK')"
```

## 5) Запуск MCP-сервера

```bash
python -m otask_mcp
# или
otask-mcp
```

## 6) Минимальная проверка в MCP-клиенте

Сделай первые вызовы:

- `otask_health`
- `otask_auth_status`
- `otask_teams_list`

Если `otask_auth_status` говорит про отсутствующие креды — MCP-хост не передал env-переменные.

## 7) Где смотреть дальше

- Конфиги клиентов: `docs/client-config-examples.md`
- Частые проблемы: `docs/troubleshooting.md`
- Безопасность: `SECURITY.md`
