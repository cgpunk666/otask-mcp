# oTask MCP — План исправлений и доработок (Аудит 10.06.2026)

## Сводка аудита

Проведён полный аудит тремя параллельными subagent'ами (DeepSeek v4 Flash):
- **Аудит 1**: Все 37 файлов тулов — bugs, error handling, DRY, endpoint mismatches
- **Аудит 2**: 762 теста + git-история (~450 коммитов) — flaky tests, coverage gaps, regression patterns
- **Аудит 3**: Config, entry points, packaging, CI/CD, security

### Ключевые цифры
- 178 зарегистрированных тулов
- 37 source файлов в tools/
- 762 теста (98.95% pass rate)
- 8 падающих тестов (6 test-only bugs, 1 prod bug, 1 flaky)
- 0 CI/CD workflows (README врёт)
- 5 major regression waves за последние 6 недель (размер снижается: 36→17→11)

---

## Приоритет P0: Критические баги (немедленное исправление)

### P0-1: Dead code — дублирующиеся return
- **Файлы**: `finance.py:466`, `articles.py:263`
- **Проблема**: Второй `return` никогда не выполняется — артефакт неаккуратного редактирования
- **Исправление**: Удалить мёртвые строки

### P0-2: Scenarios bypass ToolContext
- **Файл**: `scenarios.py:17`
- **Проблема**: `register_scenarios_tools(mcp_server)` — нет параметра `ctx: ToolContext`. Все 5 scenario-тулов используют прямые импорты из server вместо DI
- **Исправление**: Добавить `ctx: ToolContext` параметр, переключить на контекстные фабрики

### P0-3: _classify_search_category — CRM deals → "finance" (логическая ошибка)
- **Файл**: `discovery.py:340-341`
- **Проблема**: `otask_crm_deal*` классифицируется как "finance", а не "crm"
- **Исправление**: Переместить в секцию "crm"

### P0-4: Mojibake в pyproject.toml
- **Файл**: `pyproject.toml:8`
- **Проблема**: UTF-8 дважды перекодирован: `MCP-Ð¾Ð±Ñ'Ñ€Ñ‚ÐºÐ° Ð½Ð°Ð´`
- **Исправление**: `MCP-обёртка над oTask REST API`

---

## Приоритет P1: Важные исправления

### P1-1: CI/CD — создать GitHub Actions
- **Файл**: `.github/workflows/ci.yml` (не существует)
- **Проблема**: README заявляет о CI, но workflow нет
- **Исправление**: Создать workflow с ruff + mypy + pytest

### P1-2: DRY — _ann() определена 13 раз
- **Файлы**: 13 tool modules
- **Проблема**: Идентичная функция в каждом модуле
- **Исправление**: Экспортировать из общего хелпера (`_tasks_helpers.py` или новый `_annotations.py`)

### P1-3: DRY — дублирование CRM compact функций
- **Файлы**: `crm.py:64-112`, `consolidated_crm.py:62-103`
- **Исправление**: Вынести в общий `_crm_helpers.py`

### P1-4: DRY — дублирование _fetch_payment_object
- **Файлы**: `finance.py:54-96`, `consolidated_finance_members.py:55-93`
- **Исправление**: Вынести в общий хелпер

### P1-5: Исправить 8 падающих тестов
- `test_task_move_*` (2 теста) — assertion на /move вместо /update
- `test_tag_create_validates_name_is_required` (3 теста) — отсутствует model_type
- `test_v04_write_tools_return_safe_error_when_ws_missing` — отсутствует model_type
- `test_property_envelopes::test_never_crashes_on_any_scalar` — Unicode digit '¹'
- `test_tasks_compact_list_auto_paginates_with_max_pages` — flaky

### P1-6: structured_logging.log_tool_event — мёртвый код
- **Файл**: `structured_logging.py:61-107`
- **Проблема**: Функция определена, но нигде не вызывается
- **Исправление**: Интегрировать в request pipeline ИЛИ удалить

---

## Приоритет P2: Оптимизация и доработки

### P2-1: accounts.py — избыточный if/else
- **Файл**: `accounts.py:58-62`
- **Исправление**: Убрать ветку else (делает то же самое)

### P2-2: Стандартизировать HTTP-вызовы
- ~40% тулов используют прямой try/except вместо `_do_request()`
- **Исправление**: Перевести на единый `_do_request()` pattern

### P2-3: max_retries — мёртвое поле конфига
- **Файл**: `config.py:23,48`
- **Исправление**: Добавить верхнюю границу (clamp) + задокументировать использование в client.py

### P2-4: Startup validation
- **Файл**: `server.py:643-649` (main)
- **Исправление**: Добавить проверку credentials при старте + structured log

### P2-5: RU→EN fallback для search auto-expand
- Уже есть в `_SEARCH_SYNONYMS`, но не покрывает все кейсы
- **Исправление**: Расширить словарь синонимов

### P2-6: env.example — добавить недостающие переменные
- OTASK_TOOL_PROFILE, OTASK_SHORT_DESCRIPTIONS, OTASK_TOOL_DOMAINS, etc.

---

## Приоритет P3: Nice-to-have

### P3-1: Добавить project notes CRUD tools
### P3-2: Добавить project media DELETE tool
### P3-3: Добавить project payments list/create tools
### P3-4: Атомарность article create+content update
### P3-5: Ranked member resolver в otask_workload

---

## План реализации

### Этап 1: P0 fixes (15 мин)
1. Удалить dead returns (finance.py, articles.py)
2. Починить _classify_search_category
3. Починить mojibake в pyproject.toml

### Этап 2: CI + тесты (30 мин)
4. Создать .github/workflows/ci.yml
5. Починить 8 падающих тестов
6. Прогнать полный тест-сьют

### Этап 3: DRY рефакторинг (20 мин)
7. _ann() → общий хелпер
8. CRM compact → _crm_helpers.py
9. _fetch_payment_object → общий хелпер
10. accounts.py if/else fix

### Этап 4: Инфраструктура (15 мин)
11. Startup validation в main()
12. max_retries clamp
13. env.example дополнения

### Этап 5: Тестирование в test_space_2 (20 мин)
14. Live smoke test через MCP
15. Проверка основных сценариев (task CRUD, members, payments)
16. Проверка meta-profile proxy

### Этап 6: Коммит + Push
17. ruff check + mypy
18. Полный прогон тестов
19. Commit + push
