# ADR-005: Meta-first discovery workflow

Date: 2026-06-10
Status: accepted

## Context

With 274 tools in the full profile, an agent cannot load all of them and still
have room for domain context. But the agent needs to discover *which* tools
exist and how to call them. We needed a compact discovery path that works with
any profile.

## Decision

**Provide a 7-tool meta layer: the recommended path for any agent is
`otask_help` → `otask_tool_search` → `otask_tool_schema` → `otask_call`.**

The meta profile (default) registers 7 tools:

| Tool | Purpose |
|---|---|
| `otask_help` | Guided workflow topics with examples, tips, and next-tool hints |
| `otask_tool_search` | Full-text search across ALL 274 tools (including hidden), with Russian support, relevance scoring, and domain/category/action filters |
| `otask_tool_schema` | Full JSON Schema for any tool (process-lifetime cached) |
| `otask_schema_summary` | Human-friendly one-liner: "tool does X, needs params A, B, C" — ~81% smaller than full schema |
| `otask_call` | Proxy to invoke any tool by name (exposed or hidden in current profile) |
| `otask_call_batch` | Parallel invocation of up to 5 calls via asyncio.gather |
| `otask_list_prompts` | List/fetch MCP prompt templates (kb-markup, task-description-markup, kb-links) |

The discovery flow:
1. **`otask_help()`** — See available workflow guides (getting_started,
   create-task, complete-task, etc.)
2. **`otask_tool_search(query="<intent>", category="<domain>")`** — Find relevant
   tools with relevance scores, required params, and example args. Russian
   queries auto-translate (e.g., "задача" → "task").
3. **`otask_tool_schema(tool_name="...")`** or **`otask_schema_summary(...)`** —
   Get parameter details.
4. **`otask_call(tool_name="...", args={...})`** — Invoke the tool, even if it's
   hidden in the current profile.

## Consequences

**Positive:**

- **~2k token overhead:** The entire meta profile fits in 2k tokens, leaving
  98%+ of context for domain data.
- **Full-proxy access:** `otask_call` can invoke any tool from
  `_FULL_TOOL_REGISTRY` (captured before profile filtering), so `meta` agents
  can call `otask_task_create` or `otask_payment_create` without loading those
  tools into context.
- **Russian-language support:** `otask_tool_search` translates 100+ Russian
  tokens to English before matching, with 0-result auto-expand via domain
  synonyms.
- **Process-lifetime caching:** `otask_tool_schema` and `otask_schema_summary`
  cache results (200-entry cap) so repeated lookups are instant.
- **Safety integrated:** The destructive preview gate works through `otask_call`,
  so proxy access doesn't bypass safety.

**Negative:**

- **Extra round-trips:** Following the 4-step flow takes 4 MCP calls vs 1 direct
  call. For repeated operations, agents should learn the tool names and call
  directly.
- **Schema cache staleness:** If the server is restarted and tools change, the
  in-memory schema cache is stale until the next restart. (Acceptable since
  tool schemas don't change at runtime.)
- **`otask_call` overhead:** Every proxy call goes through the confirmation gate
  and compact-output pipeline, adding ~10ms vs direct tool invocation.

**Alternatives considered:**

- **Always load full profile:** Burns 250k+ tokens before any work. Rejected.
- **Dynamic tool loading:** MCP protocol does not support adding tools after
  server initialization. Rejected.
