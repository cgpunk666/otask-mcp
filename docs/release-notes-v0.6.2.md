# Release Notes — v0.6.2

Release date: 2026-05-21
Tag: `v0.6.2`

## TL;DR

`v0.6.2` — стабилизационный patch-релиз с завершением модульной декомпозиции `server.py`, актуализацией архитектурной документации и подтверждёнными quality gates.

## Что изменилось

### Architecture

- Завершена модульная декомпозиция server-монолита.
- `src/otask_mcp/server.py` теперь orchestration-layer.
- Доменные инструменты вынесены в:
  - `src/otask_mcp/tools/tasks.py`
  - `src/otask_mcp/tools/crm.py`
  - `src/otask_mcp/tools/projects.py`
  - `src/otask_mcp/tools/clients.py`
  - `src/otask_mcp/tools/members.py`
  - `src/otask_mcp/tools/finance.py`
  - `src/otask_mcp/tools/storage.py`
  - `src/otask_mcp/tools/articles.py`
  - `src/otask_mcp/tools/accounts.py`
  - `src/otask_mcp/tools/misc.py`

### Compatibility

- Публичный контракт и набор инструментов сохранены без breaking changes.
- Подтверждён стабильный inventory: **149 tools**.

### Documentation

- Обновлены и финализированы:
  - `README.md`
  - `docs/server-modularization-plan.md`
  - `docs/enterprise-roadmap.md`
  - `CHANGELOG.md`

## Quality & Release Evidence

Перед тегированием `v0.6.2` пройдены:

- `pytest --tb=no -q`
- `ruff check src/`
- `mypy src/ --ignore-missing-imports`
- `python -m build`
- `python -m twine check dist/*`

Все проверки — **green**.

## Commit

- `5a9aeca` — `release: bump version to v0.6.2`

## Upgrade notes

- Для потребителей MCP-контракта миграция не требуется.
- Если у вас внешние ссылки/скрипты на внутреннюю структуру `server.py`, переключитесь на доменные модули в `src/otask_mcp/tools/*.py`.
