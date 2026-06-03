"""Mock tests closing coverage-gap issues (P1 mapping / alias regressions)."""

from __future__ import annotations

from typing import Any

from otask_mcp import server
from tests.conftest_tools import last_request


async def test_task_patch_performer_ids_alias_maps_to_performers(fake_setup: dict[str, Any]) -> None:
    """Issue #66 / coverage §5: performer_ids alias for performers."""
    result = await server.otask_task_patch(
        task_slug="task-1",
        performer_ids=[42, 99],
        merge=False,
    )

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {"performers": [42, 99]}


async def test_task_update_recurring_sends_flat_body(fake_setup: dict[str, Any]) -> None:
    """Issue #005-adjacent / coverage §3: recurring dict is flat API body."""
    recurring = {"type": "week", "interval": 2, "end_at": "2026-12-31"}
    result = await server.otask_task_update_recurring(task_slug="task-1", recurring=recurring)

    assert result["ok"] is True
    body = last_request(fake_setup)["json"]
    assert body == recurring
    assert "recurring" not in body


async def test_task_update_recurring_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_task_update_recurring(task_slug="task-1", recurring={})

    assert result["ok"] is False
    assert "must not be empty" in result["error"]
    assert fake_setup["clients"] == []


async def test_crm_contact_update_maps_position_to_post(fake_setup: dict[str, Any]) -> None:
    """Issue #31 / coverage §3: position → post in CRM contact update."""
    result = await server.otask_crm_contact_update("contact-1", position="QA Lead")

    assert result["ok"] is True
    assert last_request(fake_setup)["json"] == {"post": "QA Lead"}
