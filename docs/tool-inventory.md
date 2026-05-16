# Каталог инструментов oTask MCP

> Документ автогенерируемый. Обновление: `python scripts/generate_tool_inventory.py`

## Краткая сводка

- Полный профиль (`full`): **173** инструмента
- Профиль `meta`: **5** инструментов
- Профиль `core`: **30** инструментов
- Профиль `tasks-only`: **55** инструментов
- Профиль `projects-only`: **36** инструментов
- Профиль `crm-only`: **22** инструмента
- Профиль `ops`: **103** инструмента
- Consolidated action-tools: **9** (заменяют 52 отдельных CRUD-вызова)

> Важно: числа зависят от текущего состава tools. Всегда сверяй с автогенерацией.

## Что такое consolidated tools

Consolidated-инструменты используют параметр `action` (например `list/create/update/delete`) и уменьшают количество отдельных tool-энтри в MCP-каталоге.

Список consolidated-инструментов:

- `otask_article`
- `otask_storage`
- `otask_tag`
- `otask_payment`
- `otask_member`
- `otask_crm_company`
- `otask_crm_contact`
- `otask_crm_deal`
- `otask_crm_funnel`

## Домены инструментов

Текущие доменные группы:

- `tasks`
- `projects`
- `crm`
- `members`
- `finance`
- `storage`
- `knowledge-base`
- `comments`
- `tags`
- `custom-fields`
- `users`
- `workspace`
- `system`
- `auth`
- `discovery`
- `search`
- `reporting`
- `clients`
- `roles`
- `escape-hatch`
- `metadata`
- `uncategorized`

## Рекомендуемые профили

- Повседневная работа агента: `OTASK_TOOL_PROFILE=core`
- Минимальный шум/дискавери: `OTASK_TOOL_PROFILE=meta`
- Широкое покрытие с экономией контекста: `OTASK_TOOL_PROFILE=consolidated`
- Узкий task-агент: `OTASK_TOOL_PROFILE=tasks-only`
- Узкий CRM-агент: `OTASK_TOOL_PROFILE=crm-only`

## Оптимизация контекста

- `OTASK_TOOL_PROFILE=consolidated` — меньше инструментов в каталоге
- `OTASK_SHORT_DESCRIPTIONS=1` — короче descriptions
- `OTASK_TOOL_DOMAINS=tasks,crm` — только нужные домены

Комбинация этих опций обычно даёт максимальную экономию контекста.

## Как получить полный список инструментов

Этот файл хранит краткий inventory. Полный детальный список (`tool -> domain -> profiles`) смотри в автогенерируемом выводе скрипта:

```bash
python scripts/generate_tool_inventory.py
```

Если нужно, можно дополнительно сохранять полный машинный отчёт в JSON рядом с markdown.
