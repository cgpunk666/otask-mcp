# oTask API MCP

**oTask API MCP** (`otask-mcp`) — MCP stdio-сервер-обёртка над oTask API.

Он подключается к Cursor, Claude Desktop/Code, Codex CLI и другим MCP-клиентам и даёт инструменты для:
- задач и подзадач
- проектов и досок
- CRM
- комментариев
- финансов
- файлового хранилища

## Коротко о важном

- Версия: **1.9.1**
- Python: **3.11+**
- Инструментов: full profile расширен относительно 1.8.2 (calendar, CRM Tasks, funnel/workspace CRUD и др.; см. [CHANGELOG.md](CHANGELOG.md))
- Покрытие каталога API: **95%** (230/242 endpoints; см. `docs/coverage-matrix.md`)
- Тестов: **923**
- **Async:** `httpx.AsyncClient`; `otask_call_batch` — до 5 параллельных вызовов
- Default профиль инструментов: **`meta`** (минимум tool-noise; 7 discovery tools включая `otask_call_batch`)
- Ключевые фичи: batch-вызовы, response compaction, schema cache, search auto-expand (124-term RU→EN словарь), bulk workspace cleanup, read cache (TTL 120s), `outputSchema` (top-20 tools), CRM auto-funnel, calendar, CRM Tasks, comment/workspace aliases, agent playbook, JSON logging (`OTASK_LOG_FORMAT`)
- Профили: `meta` (discovery), `core` (повседневная работа), `consolidated` (mixed-use), `full` (полный каталог), scoped (tasks/crm/projects/finance)

### Новое в v1.9.1

- **Meta:** `otask_call_batch` в allowlist (7 exposed tools)
- **DX docs:** checklist add = UI/upstream; `confirm_destructive` — top-level на `otask_call`

### Новое в v1.9.0

- **Calendar:** `otask_calendar_weekly`, `otask_calendar_days_load_more`, `otask_calendar_month_days`
- **CRM Tasks:** модуль из 7 инструментов (list / list-view / get / update / duplicate / delete / bulk-delete)
- **API coverage:** Funnel CRUD + status CRUD, workspace create/update/destroy, расширенный member lifecycle, task list pagination helpers, `otask_task_attach_from_url`
- **Wave 5 (частично):** JSON-логирование (`OTASK_LOG_FORMAT`), health (`otask_health` + HTTP `/health`/`/ready`), benchmark в CI
- **Багфиксы:** #75–#82 (deal delete, article delete→archive, comment 405, `<em>`→`<i>`, storage folder slug, payments category filter) + 15 audit-правок маршрутов
- **Quality:** mypy — 0 ошибок

Полная история изменений: [CHANGELOG.md](CHANGELOG.md).

---

## Быстрый старт

Для Cursor-агентов, работающих с oTask через MCP — [Agent Playbook](docs/agent-playbook.md).

```bash
git clone https://github.com/pafozz/otask-mcp.git
cd otask-mcp
python -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
cp .env.example .env
```

Минимальный `.env` (логин/пароль или API-токен):

```bash
OTASK_USER=...          # или OTASK_API_TOKEN=... (приоритетнее)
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

**Аутентификация:** `OTASK_API_TOKEN` **или** пара `OTASK_USER` + `OTASK_PASSWORD`. При 401 с одним только токеном клиент вернёт понятную ошибку; с парой логин/пароль — одна повторная попытка через login.

- `OTASK_API_TOKEN` — API-токен (приоритетнее логина/пароля)
- `OTASK_DEFAULT_WS_SLUG` — workspace UUID по умолчанию
- `OTASK_TOOL_PROFILE` (default: `meta`) — `meta`, `core`, `consolidated`, `full` или scoped
- `OTASK_TIMEOUT` (default: `30`)
- `OTASK_BASE_URL` (default: `https://api.otask.ru`)

Полный список переменных и профилей: [docs/quickstart.md](docs/quickstart.md).

---

## Подключение к MCP-клиенту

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

---

## `otask_raw_request`

Escape hatch для эндпоинтов без typed tool. **Выключен по умолчанию.** Включение: `OTASK_ENABLE_RAW_REQUEST=1`. См. [docs/cookbook.md](docs/cookbook.md) и [SECURITY.md](SECURITY.md).

---

## Безопасность

- Не храните креды в репозитории.
- Передавайте секреты только через env vars.
- `otask_raw_request` выключен по умолчанию — не включайте в production/demo без явной необходимости.

Подробнее: [SECURITY.md](SECURITY.md)

---

## Готовность к production

Python 3.11+. Совместим с любыми MCP stdio-клиентами. [SemVer](https://semver.org/). [CHANGELOG.md](CHANGELOG.md) для каждого релиза. 923 теста, CI (ruff + mypy + pytest) на каждом PR.

---

## Документация

- Быстрый старт и env: [docs/quickstart.md](docs/quickstart.md)
- **Agent Playbook:** [docs/agent-playbook.md](docs/agent-playbook.md)
- Конфиги клиентов MCP: [docs/client-config-examples.md](docs/client-config-examples.md)
- Troubleshooting: [docs/troubleshooting.md](docs/troubleshooting.md)
- Cookbook: [docs/cookbook.md](docs/cookbook.md)
- Полный каталог инструментов: [docs/tool-inventory.md](docs/tool-inventory.md)
- MCP roles & guardrails: [docs/mcp-roles-and-guardrails.md](docs/mcp-roles-and-guardrails.md)
- Error middleware: [docs/error-middleware.md](docs/error-middleware.md)
- API coverage matrix: [docs/coverage-matrix.md](docs/coverage-matrix.md)
- Live E2E report: [docs/LIVE-E2E-test_space_2-2026-06-03.md](docs/LIVE-E2E-test_space_2-2026-06-03.md)
- Read-safe live capability probe: [docs/live-capability-probe.md](docs/live-capability-probe.md)
- CI audit, licenses, anti-patterns: [docs/ci-audit.md](docs/ci-audit.md) · [docs/LICENSES.md](docs/LICENSES.md) · [docs/anti-patterns-helpers.md](docs/anti-patterns-helpers.md)

---

## `otask_tool_search`

Discovery-инструмент с RU→EN словарём (124 термина), фильтры по `category`/`domain`/`action`. Примеры — в [docs/cookbook.md](docs/cookbook.md).

---

## KB articles and task descriptions (CKEditor HTML)

O!task хранит **KB article `content` и task `description`** в CKEditor 5 HTML — **не Markdown**. Неверный формат ломает ссылки и рендеринг в UI.

### Format rules

| Element | Use | Avoid |
|---------|-----|-------|
| Headings | `<h2>`, `<h3>` | `# Heading` |
| Bold | `<strong>text</strong>` | `**text**` |
| Links | `<a href="/ws/{ws_slug}/document/{slug}">Title</a>` | `[text](url)`, bare URLs |
| Checklists (KB) | `<ul class="todo-list">` + `<input type="checkbox" disabled>` | Unicode ☐/☑ in cells |
| Checklists (tasks) | `otask_task_checklist_change_status` (toggle existing items) | ☑ in description text; no MCP add tool |

### Internal link paths

- **KB article:** `/ws/{ws_slug}/document/{article_slug}`
- **Task:** `/ws/{ws_slug}/tasks/{task_slug}`

Никогда не используйте `api.otask.ru`, `otask.ru/.../articles/` или `/articles/` вместо `/document/`.

Перед записью загружайте правила через `otask_help` или `otask_list_prompts`. Проверяйте `_meta`-warnings после каждой записи.

Полное руководство: [docs/cookbook.md](docs/cookbook.md#knowledge-base--ckeditor-html).

---

## Known limitations

| Tool | Issue | Workaround |
|------|-------|------------|
| `otask_task_set_reminder` | API-side bug (422 на части payload) | Workaround в MCP есть; полный fix — на стороне backend |
| `otask_crm_company_create` / `otask_crm_company_update` | Поле `website` не сохраняется в API | MCP маппит `website` → `url`; persistence зависит от backend |
| `otask_task_calendar` | Нет weekly view в API | Fallback на `month_calendar` |
| `otask_task_comment_update` | API не принимает PUT (405) — upstream bug | Использовать `otask_comment_add` + delete |
| `otask_article_delete` | Permanent delete 404 на API — endpoint не реализован | Архивация работает; permanent delete в ожидании |
| `otask_storage_create_folder` | API не возвращает slug созданной папки | Использовать `otask_storage_browse` после create |
| Checklist item create | Нет MCP-инструмента `otask_task_checklist_add`; в API нет явного POST create (только change-status) | Добавление пунктов — UI/upstream; toggle существующих: `otask_task_checklist_change_status` |

Подробнее: [docs/troubleshooting.md](docs/troubleshooting.md)
