from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.config import OtaskConfig
from tests.conftest_tools import last_request

# ---------------------------------------------------------------------------
# Custom Fields CRUD tests
# ---------------------------------------------------------------------------


async def test_custom_fields_create_posts_name_and_type(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_fields_create(name="Priority Level", type="select")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields",
        "params": None,
        "json": {"name": "Priority Level", "type": "select"},
    }


@pytest.mark.parametrize("type_val", ["text", "number", "select", "multiselect", "date", "checkbox"])
async def test_custom_fields_create_accepts_all_valid_types(fake_setup: dict[str, Any], type_val: str) -> None:
    result = await server.otask_custom_fields_create(name=f"Field-{type_val}", type=type_val)

    assert result["ok"] is True
    assert last_request(fake_setup)["json"]["type"] == type_val


async def test_custom_fields_create_rejects_invalid_type(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_fields_create(name="Bad", type="invalid_type")

    assert result["ok"] is False
    assert "Invalid type" in result["error"]
    assert fake_setup["clients"] == []


@pytest.mark.parametrize("kwargs", [{}, {"name": ""}, {"name": " "}])
async def test_custom_fields_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_custom_fields_create(**kwargs, type="text") if "name" in kwargs else await server.otask_custom_fields_create(type="text")

    assert result["ok"] is False
    assert result["missing_fields"] == ["name"]
    assert fake_setup["clients"] == []


async def test_custom_fields_create_validates_type_is_required(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_fields_create(name="Field")

    assert result["ok"] is False
    assert result["missing_fields"] == ["type"]
    assert fake_setup["clients"] == []


async def test_custom_field_update_puts_name(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_field_update(field_id=42, name="Renamed Field")

    assert result["ok"] is True
    assert result["method"] == "PUT"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields/42"
    assert last_request(fake_setup) == {
        "method": "PUT",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields/42",
        "params": None,
        "json": {"name": "Renamed Field"},
    }


async def test_custom_field_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_field_update(field_id=42, ws_slug="00000000-0000-0000-0000-000000000015", name="X")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/tasks/custom-fields/42"


@pytest.mark.parametrize("body_kwargs", [{}, {"name": None}])
async def test_custom_field_update_rejects_empty_body(fake_setup: dict[str, Any], body_kwargs: dict[str, Any]) -> None:
    result = await server.otask_custom_field_update(field_id=42, **body_kwargs)

    assert result["ok"] is False
    assert result["error"] == "Custom field update body must not be empty"
    assert fake_setup["clients"] == []


async def test_custom_field_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_field_delete(field_id=42)

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields/42"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields/42",
        "params": None,
    }


async def test_custom_field_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_field_delete(field_id=42, ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/tasks/custom-fields/42"


async def test_custom_field_option_create_posts_value_and_color(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_field_option_create(field_id=5, value="High", color="#ff0000")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields/5/options"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields/5/options",
        "params": None,
        "json": {"value": "High", "color": "#ff0000"},
    }


async def test_custom_field_option_create_omits_none_color(fake_setup: dict[str, Any]) -> None:
    await server.otask_custom_field_option_create(field_id=5, value="Medium")

    assert last_request(fake_setup)["json"] == {"value": "Medium"}


@pytest.mark.parametrize("kwargs", [{}, {"value": ""}, {"value": " "}])
async def test_custom_field_option_create_validates_value_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_custom_field_option_create(field_id=5, **kwargs)

    assert result["ok"] is False
    assert result["missing_fields"] == ["value"]
    assert fake_setup["clients"] == []


async def test_custom_field_option_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_field_option_delete(field_id=5, option_id=99)

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields/5/options/99"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tasks/custom-fields/5/options/99",
        "params": None,
    }


async def test_custom_field_option_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_custom_field_option_delete(field_id=5, option_id=99, ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/tasks/custom-fields/5/options/99"


# ---------------------------------------------------------------------------
# Tags CRUD tests
# ---------------------------------------------------------------------------


async def test_tag_create_posts_name_and_color(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tag_create(name="bug", color="#ff0000", model_type="Task")

    assert result["ok"] is True
    assert result["method"] == "POST"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tags/create"
    assert last_request(fake_setup) == {
        "method": "POST",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tags/create",
        "params": None,
        "json": {"name": "bug", "color": "#ff0000", "model_type": "App\\Models\\Task"},
    }


async def test_tag_create_omits_none_color(fake_setup: dict[str, Any]) -> None:
    await server.otask_tag_create(name="feature", model_type="Project")

    assert last_request(fake_setup)["json"] == {
        "name": "feature",
        "color": "#338BFF",
        "model_type": "App\\Models\\Project",
    }


async def test_tag_create_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tag_create(name="test", ws_slug="00000000-0000-0000-0000-000000000014", model_type="Task")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tags/create"


@pytest.mark.parametrize("kwargs", [{"model_type": "task"}, {"name": "", "model_type": "task"}, {"name": " ", "model_type": "task"}, {"name": "bug", "model_type": ""}])
async def test_tag_create_validates_name_is_required(fake_setup: dict[str, Any], kwargs: dict[str, Any]) -> None:
    result = await server.otask_tag_create(**kwargs)

    assert result["ok"] is False
    # model_type is also required; missing_fields may list one or both
    assert "Missing required" in result["error"]
    assert fake_setup["clients"] == []


async def test_tag_update_puts_name_and_color(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tag_update(tag_id=7, name="enhancement", color="#00ff00")

    assert result["ok"] is True
    assert result["method"] == "PUT"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tags/7/update"
    assert last_request(fake_setup) == {
        "method": "PUT",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tags/7/update",
        "params": None,
        "json": {"name": "enhancement", "color": "#00ff00"},
    }


async def test_tag_update_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tag_update(tag_id=7, ws_slug="00000000-0000-0000-0000-000000000014", name="X")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000014/tags/7/update"


@pytest.mark.parametrize("body_kwargs", [{}, {"name": None, "color": None}])
async def test_tag_update_rejects_empty_body(fake_setup: dict[str, Any], body_kwargs: dict[str, Any]) -> None:
    result = await server.otask_tag_update(tag_id=7, **body_kwargs)

    assert result["ok"] is False
    assert result["error"] == "Tag update body must not be empty"
    assert fake_setup["clients"] == []


async def test_tag_delete_uses_expected_endpoint(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tag_delete(tag_id=7)

    assert result["ok"] is True
    assert result["method"] == "DELETE"
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/tags/7/destroy"
    assert last_request(fake_setup) == {
        "method": "DELETE",
        "path": "/api/v1/ws/00000000-0000-0000-0000-000000000001/tags/7/destroy",
        "params": None,
    }


async def test_tag_delete_uses_explicit_workspace(fake_setup: dict[str, Any]) -> None:
    result = await server.otask_tag_delete(tag_id=7, ws_slug="00000000-0000-0000-0000-000000000015")

    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000015/tags/7/destroy"


# ---------------------------------------------------------------------------
# Cross-cutting: new write tools return safe error when ws missing
# ---------------------------------------------------------------------------


async def test_v04_write_tools_return_safe_error_when_ws_missing(fake_setup: dict[str, Any]) -> None:
    fake_setup["config"] = OtaskConfig(user="user", password="pw", base_url="https://api.test")
    cases = [
        (server.otask_crm_funnel_create, {"name": "F"}, "/api/v1/ws/{ws_slug}/crm/funnels"),
        (server.otask_crm_funnel_update, {"funnel": 1, "name": "F"}, "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"),
        (server.otask_crm_funnel_delete, {"funnel": 1}, "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}"),
        (server.otask_crm_funnel_status_create, {"funnel": 1, "name": "S"}, "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses"),
        (server.otask_crm_funnel_status_update, {"funnel": 1, "status": 1, "name": "S"}, "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"),
        (server.otask_crm_funnel_status_delete, {"funnel": 1, "status": 1}, "/api/v1/ws/{ws_slug}/crm/funnels/{funnel}/statuses/{status}"),
        (server.otask_custom_fields_create, {"name": "CF", "type": "text"}, "/api/v1/ws/{ws_slug}/tasks/custom-fields"),
        (server.otask_custom_field_update, {"field_id": 1, "name": "CF"}, "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}"),
        (server.otask_custom_field_delete, {"field_id": 1}, "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}"),
        (server.otask_custom_field_option_create, {"field_id": 1, "value": "V"}, "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}/options"),
        (server.otask_custom_field_option_delete, {"field_id": 1, "option_id": 1}, "/api/v1/ws/{ws_slug}/tasks/custom-fields/{field_id}/options/{option_id}"),
        (server.otask_tag_create, {"name": "T", "model_type": "task"}, "/api/v1/ws/{ws_slug}/tags/create"),
        (server.otask_tag_update, {"tag_id": 1, "name": "T"}, "/api/v1/ws/{ws_slug}/tags/{tag_id}/update"),
        (server.otask_tag_delete, {"tag_id": 1}, "/api/v1/ws/{ws_slug}/tags/{tag_id}/destroy"),
    ]
    for tool, args, endpoint in cases:
        result = await tool(**args)
        assert result["ok"] is False
        assert result["error"] == "ws_slug is required when OTASK_DEFAULT_WS_SLUG is not configured"
        assert result["endpoint"] == endpoint
        assert fake_setup["clients"] == []


