# ADR-002: Profile system (meta / core / consolidated / full)

Date: 2026-06-10
Status: accepted

## Context

The full oTask MCP server exposes 274 tools. Loading all tools into an LLM's
context burns ~250k+ tokens before any user query. Most agent workflows only
need 20–40 tools. We needed a way to control which tools are visible to the LLM
at startup, tunable by environment variable with zero code changes.

## Decision

**Implement a profile system with 7 named profiles, controlled by the
`OTASK_TOOL_PROFILE` environment variable.**

Profiles are defined in `server.py` via `_TOOL_PROFILE_PREFIXES` (prefix-based
filtering) and `_CORE_TOOLS` (explicit allowlist):

| Profile | Mechanism | Tool count | Token budget |
|---|---|---|---|
| `meta` | Prefix-level: exact tool names | 7 | ~2k |
| `core` | Explicit `_CORE_TOOLS` frozenset | ~32 | ~8k |
| `consolidated` | `"otask_"` prefix minus `_CONSOLIDATED_REPLACED` | ~30 | ~100k |
| `full` | `"otask_"` prefix | 274 | ~250k+ |
| `tasks-only` | Prefix set (tasks, kanban, comments, tags, columns) | ~45 | ~30k |
| `crm-only` | `"otask_crm_"` prefix | ~20 | ~15k |
| `projects-only` | `"otask_project_"` prefix set | ~12 | ~8k |
| `ops` | tasks + projects + members + reports | ~50 | ~35k |

Profiles can be further tuned with `OTASK_TOOL_INCLUDE` and `OTASK_TOOL_EXCLUDE`
(comma-separated tool names) and `OTASK_TOOL_DOMAINS` (domain-based filtering).
`OTASK_SHORT_DESCRIPTIONS=1` truncates descriptions to the first sentence,
further reducing token usage.

The `meta` profile is the default when no `OTASK_TOOL_PROFILE` is set — it
gives agents just enough tools to discover and call everything else.

## Consequences

**Positive:**

- **Token economy:** An agent that only manages tasks can run with `core`
  (~8k tokens) instead of `full` (~250k), leaving 240k+ tokens for domain
  context.
- **Progressive discovery:** The `meta` profile (7 tools, ~2k tokens) lets the
  agent use `otask_tool_search` → `otask_tool_schema` → `otask_call` to
  discover tools on demand, including hidden-profile tools.
- **Composability:** `include`/`exclude` overrides let advanced users keep `core`
  but add specific CRM tools without switching to `full`.
- **Zero-config default:** `meta` works out of the box with no environment
  variables.

**Negative:**

- **Tool inventory drift:** When new tools are registered, `_CORE_TOOLS` must be
  manually updated to include them in the `core` profile.
- **Consolidated complexity:** When `consolidated` profile is active,
  `_CONSOLIDATED_REPLACED` tools must be explicitly excluded; adding a new
  consolidated tool requires updating both the tool code and the replacement set.
- **Hidden tool confusion:** Agents may discover tools via `otask_tool_search`
  that are not directly callable (marked `exposed: false`), requiring the
  `otask_call` proxy path.
