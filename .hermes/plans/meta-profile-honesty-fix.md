# oTask MCP: Meta-Profile Honesty Fix

> **For Hermes:** Use subagent-driven-development skill. DeepSeek-v4-flash subagents.

**Goal:** Make meta-profile discovery tools aware of the FULL tool inventory (178 tools) while keeping runtime MCP exposure lean (5 tools). Discovery tools serve the full catalog; `otask_call` gives actionable remediation.

**Architecture:** Discovery tools (`otask_tool_search`, `otask_tool_schema`, `otask_schema_summary`) gain access to the full tool_inventory (static, no runtime dependency). They mark which tools are currently `exposed` in the active profile. `otask_call` still blocks hidden tools but gives actionable errors with exact remediation. `otask_help` adds profile-awareness.

**Tech Stack:** Python 3.11, FastMCP, pytest

---

## Phase 1: Inventory-Backed Discovery (core fix)

### Task 1: Add `exposed` field to `otask_tool_search` results

**Objective:** Search results show which tools are callable in the current profile

**Files:**
- Modify: `src/otask_mcp/tools/discovery.py:508-573` (otask_tool_search function)
- Create: `tests/test_meta_profile_discovery.py`

**Implementation:** Each result in `otask_tool_search` gets `"exposed": bool` — True if the tool is in the current runtime `_tools`. This is the minimal change that fixes the core problem. Agents can now discover tools, see which are callable, and understand WHY some aren't.

### Task 2: Make `otask_tool_schema` and `otask_schema_summary` work for hidden tools

**Objective:** Schema/summary returns data for ALL known tools, with `exposed` flag

**Files:**
- Modify: `src/otask_mcp/tools/discovery.py:578-656` (otask_tool_schema, otask_schema_summary)

**Implementation:** When a tool is not in runtime `_tools`, fall back to returning schema from the tool_inventory (basic: just domain/action/name). Add `"exposed": false` and `"remediation"` field.

### Task 3: Fix `otask_call` error messages with actionable remediation

**Objective:** When `otask_call` fails because tool is hidden, return exact remediation

**Files:**
- Modify: `src/otask_mcp/tools/discovery.py:660-736` (otask_call function)

**Implementation:** Replace generic "Tool not found" with: `"Tool 'X' is hidden by profile=meta. Remediation: set OTASK_TOOL_INCLUDE=X or switch profile=full/core."` Keep the allow-list checks (dangerous suffixes, destructiveHint).

### Task 4: Add profile-awareness to `otask_help`

**Objective:** Help responses show which referenced tools are callable, and flag `next_tool`

**Files:**
- Modify: `src/otask_mcp/tools/discovery.py:430-487` (otask_help function)

**Implementation:** For each help topic, check if `next_tool` and referenced tools exist in runtime `_tools`. Add `"callable": bool` to `next_tool` and `"tools_status"` dict mapping each referenced tool to its callability. Add `"profile_warning"` string when none of the tools are callable.

---

## Phase 2: Integration Tests

### Task 5: Add end-to-end meta-profile test

**Objective:** Test the full flow: meta profile → search → schema → call (expect actionable error)

**Files:**
- Create: `tests/test_meta_profile_discovery.py`

**Implementation:** New test file with:
- `test_search_in_meta_shows_full_inventory` — verify search returns tools with `exposed=False`
- `test_schema_for_hidden_tool_returns_basic_info` — verify schema returns `exposed=false` + `remediation`
- `test_call_hidden_tool_gives_actionable_error` — verify error message includes profile remediation
- `test_help_in_meta_shows_callability` — verify help response includes `callable` flags
- `test_exposed_tools_searchable_and_callable` — verify the 5 discovery tools have `exposed=true` and work

### Task 6: Update existing meta integration test

**Objective:** Update `test_meta_integration.py` to account for new fields

**Files:**
- Modify: `tests/test_meta_integration.py`

**Implementation:** Add assertions for `exposed` field in search results. Verify `otask_call` for hidden tools returns actionable error. Add test for profile remediation message.

---

## Phase 3: Cleanup & Documentation

### Task 7: Regenerate tool inventory

**Objective:** Run `scripts/generate_tool_inventory.py` to update docs/tool-inventory.md

**Files:**
- Run: `scripts/generate_tool_inventory.py`

**Implementation:** Regenerate inventory, verify tool count matches. Update CHANGELOG.

### Task 8: Run full test suite and QA

**Objective:** All tests pass, ruff/mypy clean

**Implementation:** `pytest -q`, `ruff check .`, `mypy src/otask_mcp`
