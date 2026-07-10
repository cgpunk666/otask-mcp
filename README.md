# oTask API MCP

**oTask API MCP** (`otask-mcp`) — MCP-сервер-обёртка над oTask API с 293 инструментами и agent-quality observability.

Подключается к Cursor, Claude Desktop/Code, Codex CLI, Hermes и другим MCP-клиентам.

## Коротко о важном

- Версия: **2.0.0**
- Python: **3.11+**
- Инструментов: **293** (full profile) / **7** (meta discovery)
- Output schemas: **217** (167 write + 50 top-read) — агент знает что получит
- API coverage: **95%** (242 endpoints, 179 с tool-маппингом)
- Тестов: **970+**
- MCP Resources: `otask://articles/{slug}` + `otask://storage/{slug}`
- OTel tracing: опционально, `pip install otask-mcp[tracing]`
- Профили: `meta` (discovery), `core` (повседневная работа), `consolidated` (mixed-use), `full` (полный каталог), scoped (tasks/crm/projects/finance)

### Что нового в 2.0.0

Wave 0 → 1 → 3: четыре полных цикла разработки после v1.9.1.

| Область | Что сделано |
|---|---|
| **Стабилизация** | 10 дубликатов убраны, registry чистый (291), CI/Quality зелёные, offline-test policy |
| **Контракты** | Risk-priority ledger (12 tools), API catalog snapshot (242 endpoints), nightly drift |
| **Capability errors** | 403 → `plan_restricted` / `forbidden`, 404 → `feature_unavailable` / `not_found` — без ложных срабатываний |
| **Output schemas** | 217 JSON Schema — агент видит структуру ответа до вызова |
| **MCP Resources** | `otask://articles/{slug}` (markdown), `otask://storage/{slug}` (metadata) |
| **Progress** | `report_progress()` в `otask_call_batch` для пачек от 3 вызовов |
| **Agent workflows** | `otask_resolve` (7 типов сущностей), `otask_preview_delete` (dry-run) |
| **OTel tracing** | Spans на каждый API-вызов + batch parent span, zero-overhead no-op по умолчанию |
| **Рецепты** | 7 job-to-be-done workflows в `docs/recipes/`, доступны как MCP prompts |

Полная история: [CHANGELOG.md](CHANGELOG.md). Детали: [docs/](docs/).

---

## Быстрый старт

```bash
git clone https://github.com/pafozz/otask-mcp.git
cd otask-mcp
python -m venv .venv && . .venv/bin/activate
pip install -e .
cp .env.example .env
```

Минимальный `.env`:

```bash
OTASK_USER=...          # или OTASK_API_TOKEN=... (приоритетнее)
OTASK_PASSWORD=...
OTASK_DEFAULT_WS_SLUG=...  # UUID workspace-а
```

Запуск:

```bash
otask-mcp          # stdio (для Cursor, Claude Desktop)
otask-mcp-http     # HTTP/SSE (для веб-клиентов)
```

Для трейсинга:

```bash
pip install otask-mcp[tracing]
export OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318
# или OTEL_TRACES_CONSOLE=1 для локальной отладки
```

## Для агентов

Агенты, подключающиеся к oTask MCP — начните с:

- [Agent Playbook](docs/agent-playbook.md) — правила работы, разрушительные операции, пагинация
- [Рецепты](docs/recipes/README.md) — 7 готовых job-to-be-done последовательностей
- `otask_list_prompts()` — загрузка markup-правил и рецептов

## Структура репозитория

```
src/otask_mcp/
├── server.py              # FastMCP server, bootstrap, tool registration
├── server_core.py         # _do_request, error normalization, validation
├── output_schemas.py      # 217 JSON Schema output contracts
├── tracing.py             # OTel spans (no-op when packages missing)
├── progress.py            # report_progress helper for batch operations
├── resources.py           # MCP Resources: articles + storage
├── recipes.py             # Job-to-be-done recipe prompts
├── tools/                 # 40+ tool modules, 293 registered tools
├── prompts.py             # Markup-rule prompts (KB, task descriptions)
└── config.py / client.py  # oTask API client, httpx async, retry logic

docs/
├── recipes/               # 7 job-to-be-done рецептов
├── contracts/             # API catalog snapshot + risk-priority ledger
├── agent-playbook.md      # Правила для агентов
├── cookbook.md            # Примеры использования
├── troubleshooting.md     # Частые проблемы и решения
└── adr/                   # Architecture Decision Records
```

## Лицензия

MIT — см. [LICENSE](LICENSE).
