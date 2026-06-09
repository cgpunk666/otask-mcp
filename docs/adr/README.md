# Architecture Decision Records

This directory contains Architecture Decision Records for the otask-mcp project.

## Index

| ADR | Title | Status | Key concept |
|---|---|---|---|
| [ADR-001](ADR-001-why-async-httpx.md) | Why async httpx | accepted | `httpx.AsyncClient`, `async def`, connection reuse, batch concurrency |
| [ADR-002](ADR-002-profile-system.md) | Profile system (meta / core / consolidated / full) | accepted | Token budgets, env-var profile selection, include/exclude overrides |
| [ADR-003](ADR-003-consolidated-tools.md) | Consolidated tools (C→R→U→D in one function) | accepted | Action dispatch, 9 tools replacing 46, bulk delete |
| [ADR-004](ADR-004-destructive-preview-gate.md) | Destructive preview gate | accepted | Two-step delete, preview → confirm_destructive, safety envelope |
| [ADR-005](ADR-005-meta-first-discovery.md) | Meta-first discovery workflow | accepted | `otask_help` → `otask_tool_search` → `otask_tool_schema` → `otask_call` |
| [ADR-006](ADR-006-read-cache-ttl.md) | Read cache TTL design | accepted | 120s TTL, 200 entries, LRU, domain-based invalidation |

## ADR format

Each ADR follows the standard format:

```
# ADR-NNN: Title
Date: YYYY-MM-DD
Status: {proposed | accepted | deprecated | superseded}

## Context
## Decision
## Consequences
```

See [adr.github.io](https://adr.github.io/) for the ADR methodology background.
