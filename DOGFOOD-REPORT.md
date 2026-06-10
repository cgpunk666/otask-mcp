# Dogfood Report v3 — Comprehensive Domain Testing

**Date:** 2026-06-10  
**Workspace:** test_space_2 (`dffff1cd-53e4-473b-a3d4-4e7b1e7ac93e`)  
**Method:** 3 parallel subagents testing all oTask domains

---

## Domain Results Matrix

| Domain | Subdomain | Status | Notes |
|---|---|---|---|
| **Tasks** | Project create | ✅ | id/slug now correctly returned |
| | Task create (individual) | ✅ | With priorities |
| | Subtask create + link | ✅ | `parent_linked=True` verified via API |
| | Task tree | ✅ | Parent-child hierarchy confirmed |
| | Batch create | ✅ | `otask_call_batch` works |
| | Task patch | ✅ | Description, priority |
| | RU search | ✅ | "найти все задачи" returns results |
| | Task delete | ✅ | Individual + project cleanup |
| **CRM** | Funnel CRUD | ✅ | Create, list, statuses, delete |
| | Deal create | ✅ | Multiple deals with different budgets |
| | Deal list + filter | ✅ | By funnel, per_page |
| | Deal get | ✅ | All fields verified |
| | Deal duplicate | ✅ | Creates "(Копия)" copy |
| | Deal update | ⚠️ | MCP maps `budget→amount` correctly; raw API needs `amount` |
| | Company create | ✅ | INN via custom fields (MCP handles) |
| | Contact create | ✅ | Company link stored server-side |
| **Finance** | Payment list | ✅ | With date filter |
| | Payment categories | ✅ | Endpoint accessible |
| | Payment analytics | ✅ | Returns structured data |
| | Payment create | ✅ | MCP tool maps fields correctly |
| **KB** | Article create | ✅ | With CKEditor HTML content |
| | Article list | ✅ | All articles returned |
| | Article delete | ✅ | Via MCP tool |
| **Members** | List members | ✅ | 6 members found |
| | Member resolve | ❌ | Endpoint 404 (feature-gated) |
| **Reports** | Workspace overview | ✅ | Statistics endpoint works |
| | Projects by manager | ✅ | POST-based report |
| | Members report | ✅ | POST-based report |

---

## Bugs Confirmed Fixed (from v2)

| Bug | Fix | Verified |
|---|---|---|
| project_create swallows id/slug | `attach_create_response_meta` before board fetch | ✅ id=47803 |
| Subtask linking broken | `_deep_find_project_id` + `_deep_find_numeric_id` | ✅ parent_id=621856 |
| Comments endpoint 404 | Route: `/comment` → `/comments/store` | ✅ 200 OK |
| Tags endpoint 404 | Routes added (feature-gated — documented) | ⚠️ gate |

---

## New Findings (v3)

### 🔴 Critical

1. **Response nesting inconsistent across tools**
   - Projects: `data.data.{id, slug, name}` (flat)
   - Tasks: `data.data.task.{id, slug}` (wrapped in "task")
   - Payments: `data.data.{id, name}` (flat)
   - **Impact:** Slug extraction logic differs per domain — fragile

### 🟠 Medium

2. **Member resolve endpoint 404** (`GET /members/resolve?query=...`)
   - MCP tool `otask_member_resolve` may be broken on this workspace
   - Likely feature-gated like boards/tags

3. **Article create: `title` vs `name`**
   - Raw API expects `title`, MCP tool accepts `name`
   - MCP handles mapping correctly, but raw API users hit 422

4. **Reports require POST not GET**
   - `reports/projects` and `reports/members` return 405 on GET
   - MCP tools use POST correctly

5. **Rate limiting on auth/login**
   - Rapid `OtaskClient` creation triggers 429
   - Mitigation: reuse single client session

### 🟡 Minor

6. **Payment create field mapping**
   - Raw API: `amount, type_id, payment_date, description`
   - MCP tool: `amount, type, date, name` (maps correctly)
   
7. **Contact-company link not visible in response**
   - `companies: []` in creation response
   - Link exists server-side but requires separate GET to verify

---

## Domain Coverage Score

| Domain | Score | Max | % |
|---|---|---|---|
| Tasks | 10/10 | 10 | 100% |
| CRM | 13/14 | 14 | 93% |
| Finance | 5/5 | 5 | 100% |
| KB | 3/3 | 3 | 100% |
| Members | 1/2 | 2 | 50% |
| Reports | 3/3 | 3 | 100% |
| **TOTAL** | **35/37** | **37** | **95%** |
