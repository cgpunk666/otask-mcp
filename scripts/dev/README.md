# Development-only scripts (not shipped)

One-off helpers from the **v1.6.0 WP5 async migration** (Phase 1). Safe to delete after release; kept for audit/replay only.

| Script | Purpose |
|--------|---------|
| `async_migrate.py` | Bulk `def` → `async def` + `await client.request` in tool modules |
| `async_migrate_fix2.py` | Follow-up migration pass |
| `async_fix_helpers.py` | Helper/async signature fixes |
| `async_fix_test_fakes.py` | Test fake client async conversion |
| `fix_async_tests.py` | Test suite async call-site patches |

Do **not** reference these from CI, packaging, or client docs.
