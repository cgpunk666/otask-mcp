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

4. Обнови документацию/чейнджлог при необходимости.
5. Открой PR по шаблону.

## Code style

- Ruff — основной линтер.
- Mypy — базовая типовая проверка `src/otask_mcp`.
- Не добавляй секреты в код, тесты, docs, логи.
