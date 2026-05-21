# Setup: Linux / macOS / Windows

Краткая памятка по загрузке переменных окружения для `otask-mcp`.

## Linux (bash/zsh)

```bash
cp .env.example .env
# отредактируйте .env — добавьте OTASK_USER, OTASK_PASSWORD
# опционально: OTASK_DEFAULT_WS_SLUG, OTASK_TIMEOUT, OTASK_MAX_RETRIES
set -a
source .env
set +a
python -m otask_mcp
```

## macOS (zsh по умолчанию)

```bash
cp .env.example .env
# отредактируйте .env — добавьте OTASK_USER, OTASK_PASSWORD
# опционально: OTASK_DEFAULT_WS_SLUG, OTASK_TIMEOUT, OTASK_MAX_RETRIES
set -a
source .env
set +a
python -m otask_mcp
```

## Windows PowerShell

```powershell
Copy-Item .env.example .env
# отредактируйте .env
Get-Content .env | ForEach-Object {
  if ($_ -match '^(\w+)=(.*)$') {
    [System.Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process')
  }
}
python -m otask_mcp
```

## Windows CMD

`.env` напрямую не source-ится. Варианты:

1) Использовать PowerShell (рекомендуется).
2) Вручную выставить переменные:

```cmd
set OTASK_USER=...
set OTASK_PASSWORD=...
set OTASK_BASE_URL=https://api.otask.ru
set OTASK_MAX_RETRIES=3
python -m otask_mcp
```

## Проверка перед запуском

```bash
python -c "from otask_mcp.server import main; print('OK')"
```

Если установка прошла корректно, выведет `OK`.
