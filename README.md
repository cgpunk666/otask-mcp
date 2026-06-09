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

- Версия: **1.8.0**
- Python: **3.11+**
- Инструментов: **274** (full profile; consolidated exposed **214**; meta — 6 discovery tools, incl. `otask_call_batch`)
- Покрытие каталога API: **95%** (230/242 endpoints mapped; см. `docs/coverage-matrix.md`)
- Тестов: **747**
- **Async:** `httpx.AsyncClient`; `otask_call_batch` — до 5 параллельных вызовов
- Default профиль инструментов: **`meta`** (минимум tool-noise)
- Ключевые фичи: batch-вызовы, response compaction (auto-strip метаданных), schema cache, search auto-expand (124-term RU→EN словарь / domain синонимы), bulk workspace cleanup, read cache (TTL 120s), `outputSchema` (top-20 tools), CRM auto-funnel, comment/workspace aliases, agent playbook
- Режимы работы (профили):
  - `meta` — discovery/scenario-first, минимальный набор для навигации и роутинга.
  - `core` — повседневная работа по задачам/проектам без лишнего шума.
  - `consolidated` — компактный универсальный набор для mixed-use.
  - `full` — полный каталог инструментов для edge-cases и глубокого админства.
  - scoped-профили — узкие доменные срезы (tasks/crm/projects/finance и т.д.).

### Новое в v1.8.0

- **Read cache (C2):** TTL-based кеш (120s, 200 entries) для `projects_list`, `members_list`, `funnels_list`, `teams_list`; авто-инвалидация при create/delete; `otask_cache_invalidate`
- **`outputSchema` (C3):** JSON-схемы ответов для top-20 инструментов — LLM точнее парсит результаты
- **Agent Playbook (C1):** `docs/agent-playbook.md` — структурированный гид для Cursor-агентов по workflow, pitfalls, кешированию, профилям
- **Hidden tool JSON Schema (#002):** `otask_raw_request` больше не «чёрный ящик» — полная input-схема через `tools/list`
- **CRM auto-funnel (#006/#007):** `funnel_id` опционален в `otask_crm_deal_create` — авто-выбор первой воронки; статус авто-резолвится
- **Comment alias (#009):** `otask_task_comment_create` — алиас для `otask_comment_add`, снижает confusion с именованием
- **Workspace name aliases (#010):** `ws_slug` принимает display-name для известных workspace (авто-резолв в UUID)
- **Help `related_topics` (B6):** кросс-ссылки между help-топиками + `all-topics` индекс
- **Unified `_do_request` (B5):** единая обработка ошибок, ретраев и логирования для всех инструментов
- **Descriptor sync (#022):** `otask_call` description в `tools/list` всегда соответствует рантайму
- **Parameter examples + RU multi-word search tests (C4):** примеры параметров в схемах; тесты для русского поиска из нескольких слов
- **Payment slug normalization (#017):** единый формат slug в ответах платежей
- **`test_meta_integration` in CI (#016):** интеграционный тест meta-инструментов в CI-пайплайне
- **Post-1.6.0 gap closure:** +50 tools (projects media/import, task intervals/custom fields, workspace admin, CRM bulk delete и др.) — см. `docs/coverage-matrix.md`
- **CRM bulk delete:** slug-aware company/contact delete с post-delete verification; help topic `crm-delete`
- **Live E2E:** `scripts/comprehensive_live_test_space_2.py` + отчёт `docs/LIVE-E2E-test_space_2-2026-06-03.md`
- **Каталог:** **274** tools (full); endpoint map **230/242 (95%)**; CI budget consolidated+short **222** tools

### Новое в v1.6.0

- **Async core (WP5):** все инструменты `async def`, общий `httpx.AsyncClient`, retry/login/401 как в sync
- **`otask_call_batch`:** до **5** параллельных proxied-вызовов (`asyncio.gather`), порядок результатов сохраняется
- **~34 новых инструмента:** CRM custom fields + tasks board, finance category CRUD/import, clients import/delete, roles/comments CRUD, `otask_task_complete` + guardrail против «✅ в description»

### Новое в v1.5.1

- **Destructive confirm для `otask_call`:** двухшаговое удаление в **meta** — сначала preview (`entities`, `impact`, `retry`), затем `confirm_destructive=True`; см. [MCP roles & guardrails](docs/mcp-roles-and-guardrails.md#otask_call--otask_call_batch-destructive-confirmation-meta-safe-deletes)
- **`_destructive_preview.py`:** read-only preview перед delete; `otask_raw_request` по-прежнему заблокирован

### Новое в v1.5.0

- **Архитектура EXEC-0530:** `server_core.py`, `ToolContext`, domain-split `tasks_*` modules (без WP5 async)
- **Auth:** `OTASK_API_TOKEN` bearer mode; UUID validation для `ws_slug`
- **Качество:** pytest в CI, **679** тестов, ужесточённые ruff/mypy, coverage gaps (WP8)
- **Документация:** guardrails, error middleware, anti-patterns, licenses, CI audit — см. [Документация](#документация)

### Новое в v1.4.0

- **Production baseline:** зелёный CI (ruff + mypy), очистка репозитория от внутренних утилит, переименование конфигов
- **Инструменты:** +6 новых (CRM, теги, доски, хранилище)
- **Документация:** актуализирован Quickstart, добавлены Enterprise Roadmap, Client Config Examples
- **Стабильность:** 12 файлов удалено, чистый production-grade код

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

## Как получить код

Используйте **`git clone`**, а не zip-архив с [GitHub Releases](https://github.com/pafozz/otask-mcp/releases):

- В zip **нет** каталога `.git/` — не видна история коммитов, сложнее откаты и сравнение версий.
- На Windows 11 проводник может открыть zip как обычную папку — кажется, что репозиторий уже на месте, хотя это не git checkout.

```bash
git clone https://github.com/pafozz/otask-mcp.git
cd otask-mcp
```

Для воспроизводимой установки пиньте тег: `git checkout v1.8.0` (или актуальный из [CHANGELOG.md](CHANGELOG.md)).

> Старые release zip на GitHub лучше не раздавать клиентам — только clone или pin по тегу.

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

Минимальный `.env` (логин/пароль):

```bash
OTASK_USER=...
OTASK_PASSWORD=...
```

Минимальный `.env` (API-токен, без login):

```bash
OTASK_API_TOKEN=...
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

- `OTASK_BASE_URL` (default: `https://api.otask.ru`)
- `OTASK_TIMEOUT` (default: `30`)
- `OTASK_MAX_RETRIES` (default: `3`)
- `OTASK_ENABLE_RAW_REQUEST` (default: `0`) — см. раздел **`otask_raw_request`** ниже и [docs/cookbook.md](docs/cookbook.md)
- `OTASK_TOOL_PROFILE` (default: `meta`)

Если нужен полный список переменных и профилей — см. [docs/quickstart.md](docs/quickstart.md).

---

## Подключение к MCP-клиенту

Пример конфигурации MCP-клиента:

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

Проверка подключения: убедитесь, что сервер отвечает через `otask_health`.

---

---

## `otask_raw_request` (escape hatch)

Generic HTTP к `/api/v1/` для эндпоинтов без typed tool. **Выключен по умолчанию.**

| | |
|---|---|
| **Когда** | Нет подходящего typed tool; отладка upstream; проверка payload (см. [docs/cookbook.md](docs/cookbook.md#otask_raw_request--escape-hatch-осторожно)) |
| **Включить** | `OTASK_ENABLE_RAW_REQUEST=1` + profile `core` или `full` (в meta не exposed; через `otask_call` — заблокирован) |
| **Guardrails** | Allowlist методов и `/api/v1/` paths · [docs/mcp-roles-and-guardrails.md](docs/mcp-roles-and-guardrails.md) · [SECURITY.md](SECURITY.md) |

## Безопасность

- Не храните креды в репозитории.
- Передавайте секреты только через env vars.
- `otask_raw_request` выключен по умолчанию — не включайте в production/demo без явной необходимости.

Подробнее: [SECURITY.md](SECURITY.md)

---

## Готовность к production

### Политика версионирования

Проект следует [Semantic Versioning 2.0.0](https://semver.org/):

- **PATCH** (Z): обратно совместимые исправления — безопасно обновляться без изменений в конфигурации
- **MINOR** (Y): новая функциональность с полной обратной совместимостью — новые инструменты и фичи не ломают существующие вызовы, параметры и `OTASK_*` переменные окружения
- **MAJOR** (X): breaking changes — изменение сигнатур инструментов, удаление `OTASK_*` переменных, смена поведения по умолчанию

Обратная совместимость гарантируется между PATCH- и MINOR-версиями. При MAJOR-обновлении публикуются migration notes и полный changelog.

### Совместимость

- **Python:** 3.11+
- **Зависимости:** `httpx`, `pydantic` (≥2), `mcp`; опционально `uvloop`
- **MCP-клиенты:** любой stdio-совместимый клиент: Claude Desktop, Claude Code, Cursor, VS Code, Codex CLI, Jan, LibreChat и др.
- **OS:** Linux, macOS, WSL2

Сервер запускается через `python -m otask_mcp` по протоколу stdio и не требует дополнительных зависимостей на стороне клиента.

### Откат версии

Для возврата к предыдущей версии используйте Git-тег:

```bash
cd otask-mcp
git fetch --tags
git checkout v1.8.0       # целевая версия
pip install -e .
```

Все переменные окружения (`OTASK_*`) сохраняют совместимость между PATCH и MINOR версиями — откат не требует правки `.env`.

### Гарантии качества

- **747 тестов** — unit-тесты, интеграционные тесты API, property-based и сценарные тесты
- **CI** — `ruff`, `mypy`, `pytest` на каждом PR (см. `.github/workflows/quality.yml`)
- **Contract smoke tests** — проверка сигнатур **274** инструментов на соответствие заявленной JSON-схеме
- **MCP protocol conformance** — валидация `tools/list`, `tools/call`, `prompts/list`, `resources/list` согласно спецификации MCP
- **Schema cache** — JSON-схемы инструментов кешируются на время жизни сервера для предсказуемой производительности

### Политика обновлений

- **CHANGELOG.md** — ведётся для каждого релиза (PATCH, MINOR, MAJOR)
- **Migration notes** — публикуются при MAJOR-обновлении и при существенных изменениях MINOR-версий (если deprecation затрагивает публичное API)
- **Deprecation window** — устаревшие параметры и переменные окружения сохраняют работоспособность минимум один MINOR-цикл перед удалением
- **Bleeding-edge** — ветка `main` проходит CI перед мёржем и пригодна для раннего тестирования

### For integrators

**Version policy:** This project uses SemVer 2.0.0. PATCH and MINOR releases are backward-compatible — safe to upgrade without config changes. MAJOR releases include migration notes in CHANGELOG.md. Pin Git tags (`v1.8.0`) or PyPI versions (`otask-mcp==1.8.0`) for reproducible deployments.

**Rollback:** `git checkout v<prev> && pip install -e .` — environment variables are stable across PATCH/MINOR releases.

**Quality:** All **274** tools have contract smoke tests. CI enforces ruff + mypy + pytest on every PR. If a tool's behavior deviates from its schema, it's a bug — check CHANGELOG.md for known issues and workarounds.

---

## Документация

- Быстрый старт и env: [docs/quickstart.md](docs/quickstart.md)
- **Agent Playbook (для Cursor):** [docs/agent-playbook.md](docs/agent-playbook.md)
- Конфиги клиентов MCP: [docs/client-config-examples.md](docs/client-config-examples.md)
- Troubleshooting: [docs/troubleshooting.md](docs/troubleshooting.md)
- Cookbook: [docs/cookbook.md](docs/cookbook.md) (в т.ч. `otask_raw_request`)
- Полный каталог инструментов: [docs/tool-inventory.md](docs/tool-inventory.md)
- MCP roles & guardrails: [docs/mcp-roles-and-guardrails.md](docs/mcp-roles-and-guardrails.md)
- Error middleware: [docs/error-middleware.md](docs/error-middleware.md)
- Helpers anti-patterns: [docs/anti-patterns-helpers.md](docs/anti-patterns-helpers.md)
- Third-party licenses: [docs/LICENSES.md](docs/LICENSES.md)
- CI audit: [docs/ci-audit.md](docs/ci-audit.md)
- Pre-client audit: [docs/PRE-CLIENT-AUDIT.md](docs/PRE-CLIENT-AUDIT.md)
- Live E2E report (test_space_2): [docs/LIVE-E2E-test_space_2-2026-06-03.md](docs/LIVE-E2E-test_space_2-2026-06-03.md)
- API coverage matrix: [docs/coverage-matrix.md](docs/coverage-matrix.md)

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

## For integrators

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

## KB articles and task descriptions (CKEditor HTML)

O!task stores **KB article `content` and task `description`** in the CKEditor 5 HTML editor — **not Markdown**. Wrong format renders broken or non-clickable links in the UI.

### Format rules

| Element | Use | Avoid |
|---------|-----|-------|
| Headings | `<h2>`, `<h3>` | `# Heading` |
| Bold | `<strong>text</strong>` | `**text**` |
| Links | `<a href="/ws/{ws_slug}/document/{slug}">Title</a>` | `[text](url)`, bare URLs |
| Checklists (KB) | `<ul class="todo-list">` + `<input type="checkbox" disabled>` | Unicode ☐/☑ in cells |
| Checklists (tasks) | `otask_task_checklist_*` tools | ☑ in description text |

### Internal link paths (panel SPA)

- **KB article:** `/ws/{ws_slug}/document/{article_slug}`
- **Task:** `/ws/{ws_slug}/tasks/{task_slug}`

Never use `api.otask.ru`, `otask.ru/.../articles/`, or `/articles/` instead of `/document/`.

### Enforcement layers

Agents should load rules **before** any KB create/update or task description write:

1. **Server `instructions`** — global hint on MCP connect (CKEditor HTML, link paths, prompts).
2. **`otask_help`** — topics `articles`, `task-description`, `kb-links` with examples and MD→HTML tips.
3. **`otask_list_prompts`** — fetch full markup text when the client has no native MCP prompts UI:
   - `name='kb-markup'` — before `otask_article_create` / `otask_article_update`
   - `name='task-description-markup'` — before `otask_task_create` / `otask_task_patch` with `description`
   - `name='kb-links'` — compact internal link reference
4. **Native MCP prompts** — same bodies as `otask_list_prompts` (`kb-markup`, `task-description-markup`, `kb-links`) for clients that support `prompts/list`.
5. **`_meta` warnings** — write tools attach `content_*_warning` / `description_*_warning` when content looks like Markdown, bad links, or unicode checkboxes.

Check `_meta` after every write; fix format and retry if warnings appear.

See [docs/cookbook.md](docs/cookbook.md#knowledge-base--ckeditor-html) for worked recipes.

---

## Known limitations

| Tool | Issue | Workaround |
|------|-------|------------|
| `otask_task_set_reminder` | API-side bug (422 на части payload) | Workaround в MCP есть; полный fix — на стороне backend |
| `otask_crm_company_create` / `otask_crm_company_update` | Поле `website` не сохраняется в API | MCP маппит `website` → `url`; persistence зависит от backend |
| `otask_task_calendar` | Нет weekly view в API | Fallback на `month_calendar` |

Подробнее: [docs/troubleshooting.md](docs/troubleshooting.md)
