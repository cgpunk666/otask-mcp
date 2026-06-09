# ADR-003: Consolidated tools (C→R→U→D in one function)

Date: 2026-06-10
Status: accepted

## Context

The full profile exposes 18+ CRM tools: `otask_crm_company_create`,
`otask_crm_company_get`, `otask_crm_company_update`, `otask_crm_company_delete`,
`otask_crm_company_list` — and the same pattern for contacts, deals, and
funnels. An agent managing CRM data sees 18 tool names that differ only by
suffix. This wastes context tokens and forces the LLM to remember which
suffix corresponds to which operation.

## Decision

**Replace groups of granular tools with action-dispatched consolidated
tools using an `action` parameter.**

Each consolidated tool maps 4–8 individual tools into one function:

| Consolidated tool | Replaces | Actions |
|---|---|---|
| `otask_crm_company` | 5 company tools | `list`, `create`, `update`, `get`, `delete` |
| `otask_crm_contact` | 5 contact tools | `list`, `create`, `update`, `get`, `delete` |
| `otask_crm_deal` | 5 deal tools | `list`, `list_compact`, `get`, `create`, `update`, `delete` |
| `otask_crm_funnel` | 8 funnel/status tools | `list`, `create`, `update`, `delete`, `status_list`, `status_create`, `status_update`, `status_delete` |
| `otask_article` | 5 article tools | `list`, `get`, `create`, `update`, `delete` |
| `otask_storage` | 6 storage tools | `browse`, `create_folder`, `upload`, `download`, `rename`, `delete` |
| `otask_tag` | 4 tag tools | `list`, `create`, `update`, `delete` |
| `otask_payment` | 3 payment tools | `list`, `create`, `update`, `delete` |
| `otask_member` | 5 member tools | `list`, `get`, `create`, `update`, `delete` |

The `consolidated` profile activates these tools and removes the individual
granular tools from the registry via `_CONSOLIDATED_REPLACED`.

## Consequences

**Positive:**

- **Token savings:** The LLM sees 9 consolidated tools instead of 46 individual
  ones, reducing the tool-catalog footprint by ~80% in the consolidated domain.
- **Cognitive simplicity:** The agent reasons about `otask_crm_company` with
  `action="create"` rather than remembering 5 different tool names.
- **Shared validation:** Input validation, WS slug resolution, body building,
  and error handling are shared within each consolidated function, reducing
  code duplication.
- **Bulk delete for CRM:** `company_ids`/`contact_ids` arrays on `action="delete"`
  enable bulk deletion that individual tools did not support.

**Negative:**

- **Parameter bloat:** A single consolidated function signature has every
  parameter from all sub-tools combined (name, email, phone, company_id,
  funnel_id, status_id, budget, etc.). Tools have ~15–20 parameters.
- **Schema discoverability:** `otask_tool_schema` shows all parameters for all
  actions; the agent must read the description to understand which parameters
  are relevant to which action.
- **Destructive gating complexity:** The destructive preview system
  (`_CONSOLIDATED_PREVIEW_ACTION`) must map `action="delete"` to a read-only
  preview action (e.g., `action="get"`) per tool, adding mapping maintenance.

**Alternatives considered:**

- **Single CRUD endpoint per resource:** Too many parameters, harder to
  validate mutually exclusive parameter groups.
- **Separate tools per action (status quo):** The 18+ tool approach, which we
  chose to deprecate with the consolidated profile.
