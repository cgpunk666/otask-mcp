# ADR-004: Destructive preview gate

Date: 2026-06-10
Status: accepted

## Context

otask-mcp tools can delete tasks, payments, CRM records, workspace members, and
storage files. An LLM agent might issue a destructive call based on a
hallucinated slug or misunderstood intent. We needed a safety mechanism that
prevents accidental data loss without adding friction to legitimate deletes.

## Decision

**Implement a two-step confirmation gate: read-only preview → explicit
`confirm_destructive=True`.**

The flow, implemented in `tools/_destructive_preview.py`:

1. **Classification:** A tool call is classified as destructive if:
   - The tool name ends with `_delete`, `_destroy`, `_remove`, or `_archive`
   - The tool has `destructiveHint=True` in its MCP annotations
   - For consolidated tools, the `action` parameter is `delete`, `destroy`,
     `remove`, or `archive`

2. **Preview:** When `confirm_destructive` is not `True`, the system runs a
   read-only preview instead of the destructive call:
   - `otask_payments_delete` → `otask_payments_list` (to show which payments)
   - `otask_member_remove` → `otask_member_get` (to show member details)
   - `otask_article(action="delete")` → `otask_article(action="get")` (per
     `_CONSOLIDATED_PREVIEW_ACTION`)
   - Other `_delete` tools → `_get` variant by suffix substitution

3. **Confirmation envelope:** Returns `error_code: "confirmation_required"` with:
   - `entities`: list of affected entities (extracted from preview response)
   - `impact`: human-readable warnings about consequences
   - `retry.tool_name`, `retry.args`, `retry.confirm_destructive: true`

4. **Execution:** When `confirm_destructive=True`, the actual destructive call
   proceeds. The `otask_raw_request` tool is permanently blocked even with
   confirmation.

## Consequences

**Positive:**

- **No accidental deletes:** The LLM must explicitly signal intent by setting
  `confirm_destructive=True` after reviewing the preview.
- **Entity visibility:** The preview shows *what* will be deleted (slug, name,
  id), reducing the risk of deleting the wrong entity.
- **Impact warnings:** Domain-specific warnings ("this affects financial
  records", "deletion is permanent") help the agent communicate consequences
  to the user.
- **Consistent UX:** The same two-step pattern works across tasks, payments,
  CRM, storage, members, and articles.

**Negative:**

- **Two round-trips per delete:** Every destructive operation requires the
  preview call + the confirmed call, doubling latency.
- **Preview failures:** If the preview tool fails (404, 403), the entity list
  falls back to parameter-derived fallbacks (slug/ids from kwargs), which may
  be incomplete.
- **Maintenance overhead:** Adding a new destructive tool requires updating
  `_PREVIEW_TOOL_OVERRIDES`, `_CONSOLIDATED_PREVIEW_ACTION`, `_DANGEROUS_SUFFIXES`,
  and `build_impact_warnings`.

**Alternatives considered:**

- **Single-step with `--force` flag:** No preview; relies entirely on the LLM
  to judge safety. Rejected — LLMs hallucinate slugs and ids.
- **Undo/trash model:** oTask API does not support undo, so we cannot offer
  soft-delete with recovery. The gate is the best safety net available.
