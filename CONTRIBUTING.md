# Contributing

Спасибо за вклад в `otask-mcp`.

## Local setup

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .[dev]
```

## Development workflow

1. Создай feature-ветку от `main`.
2. Внеси минимальные атомарные изменения.
3. Запусти проверки:

```bash
pytest -q
ruff check .
mypy src/otask_mcp
python -m pip wheel . --no-deps
```

4. При добавлении/удалении tools — перегенерируй артефакты и обнови CHANGELOG:

```bash
python scripts/generate_tool_inventory.py
python scripts/generate_coverage_matrix.py
```

Затем синхронизируй метрики в `README.md` (tool count, coverage %, test count) и `CHANGELOG.md`.
5. Открой PR по шаблону.

## Code style

- Ruff — основной линтер.
- Mypy — базовая типовая проверка `src/otask_mcp`.
- Не добавляй секреты в код, тесты, docs, логи.

## Adding tools

### Individual tools

Individual tools регистрируются в доменных модулях `src/otask_mcp/tools/*.py` (tasks, crm, projects, clients, members, finance, storage, articles, misc). Регистрация принимает **`ToolContext`** (`src/otask_mcp/context.py`) — не передавайте `helpers=globals()`; общие хелперы импортируйте из `server_core.py`.

### Consolidated tools (action-based pattern)

Consolidated tools используют один инструмент с параметром `action` для диспетчеризации CRUD-операций. Реестрация в модулях `consolidated_*.py`:

- `consolidated_simple.py` — `otask_article`, `otask_storage`, `otask_tag`
- `consolidated_finance_members.py` — `otask_payment`, `otask_member`
- `consolidated_crm.py` — `otask_crm_company`, `otask_crm_contact`, `otask_crm_deal`, `otask_crm_funnel`

При добавлении нового consolidated tool:
1. Добавь функцию-обработчик в соответствующий `consolidated_*.py`.
2. Перечисли поддерживаемые actions в docstring.
3. Добавь тесты для каждого action.
4. Запусти `python scripts/generate_tool_inventory.py` (не редактируй `docs/tool-inventory.md` вручную).
