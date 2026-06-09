# ADR-001: Why async httpx

Date: 2026-06-10
Status: accepted

## Context

otask-mcp is an MCP server wrapping a REST API. Every MCP tool call results in at
least one HTTP request to the oTask backend. We needed to decide on a transport
strategy: synchronous `requests`, bare `httpx` without async, or `httpx.AsyncClient`
with `async def`.

## Decision

**Use `httpx.AsyncClient` with `async def` for all tool functions.**

- The shared client is a process-level singleton (`_get_client` in `server.py`)
  that reuses one `httpx.AsyncClient` across all MCP tool calls.
- The client stores the bearer token in memory and avoids repeated `POST
  /auth/login` calls.
- All tool-registering code wraps MCP functions in `async def`. The core request
  helper `_do_request` in `server_core.py` is `async` and calls
  `await client.request(...)`.
- The client lifecycle is managed by FastMCP's `lifespan` context manager:
  `_reset_shared_client_async()` closes the underlying transport on shutdown.

## Consequences

**Positive:**

- **Concurrency:** `otask_call_batch` runs up to 5 calls in parallel via
  `asyncio.gather` with an `asyncio.Semaphore`, enabling parallel independent
  reads (projects_list + members_list + crm_funnels_list) in one round-trip.
- **Connection reuse:** The shared `AsyncClient` pools connections and avoids
  TCP/TLS handshake overhead per request.
- **Token caching:** One login → one bearer token, reused across all subsequent
  calls until a 401 triggers a fresh login.
- **Non-blocking:** The server process never blocks on I/O, keeping MCP
  stdio/HTTP transport responsive.

**Negative:**

- **Complexity:** Every tool function must be `async def`. Tests require
  `pytest-asyncio` (`asyncio_mode = "auto"`).
- **Single-process constraint:** The shared client is not fork-safe. If the MCP
  server were multi-process, each child would need its own client.
- **Exception surface:** We catch `httpx.TimeoutException`, `httpx.ConnectError`,
  and `OtaskAPIError` explicitly in `_do_request`. The async flow means these
  propagate as coroutine exceptions, requiring careful logging at each catch site.

**Alternatives considered:**

- **Synchronous `requests`:** Would block the event loop during every HTTP call,
  preventing `otask_call_batch` concurrency. Would need a thread pool to avoid
  blocking.
- **`httpx.Client` (sync):** Same blocking problem as `requests`; no concurrency
  benefits.
- **`aiohttp`:** More dependencies, less ecosystem compatibility with FastMCP's
  tool model. `httpx` provides both sync and async from one library.
