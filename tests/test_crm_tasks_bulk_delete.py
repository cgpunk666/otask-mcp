"""Mock test for CRM tasks bulk delete."""

from __future__ import annotations

from typing import Any

from otask_mcp import server
from tests.conftest_tools import last_request


async def test_crm_tasks_bulk_delete_sends_lists_payload(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_crm_tasks_bulk_delete(task_ids=[10, 20])

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req["method"] == "DELETE"
    assert req["path"].endswith("/crm/tasks")
    assert req["json"] == {"lists": [10, 20]}
