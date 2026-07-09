"""Contract-ledger regression tests — Wave 1A risk-priority seed.

Tests verify the observed-and-expected behaviour of 12 risk-priority oTask
MCP tools, covering method/path/body/query/envelope shape and fallback chains.

Every assertion is sourced from the actual tool implementation, not from
endpoint_routes.py alone. Tests would fail if a route, body shape, envelope
key, or fallback path changed.
"""

from __future__ import annotations

from typing import Any

import pytest

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from tests.conftest_tools import TEST_WS_SLUG, FakeClient, last_request

# ── Contract helpers ──────────────────────────────────────────────────────────


def _assert_success_envelope(result: dict[str, Any], *, method: str, endpoint: str) -> None:
    """Verify the canonical success envelope that EVERY tool must produce."""
    assert result["ok"] is True
    assert result["method"] == method
    assert result["endpoint"] == endpoint
    assert "data" in result


def _assert_validation_failure(result: dict[str, Any], *, substring: str | None = None) -> None:
    """Verify a validation error envelope."""
    assert result["ok"] is False
    assert isinstance(result.get("error"), str)
    assert "method" in result
    assert "endpoint" in result
    if substring:
        assert substring.lower() in result["error"].lower()


# ── Direct-style fallback helper using a mutable state hack ──────────────────

class _FallbackClient(FakeClient):
    """FakeClient that fails on request N (0-indexed) then returns normally.

    Default: fail_idx=0 → first request fails, rest succeed.
    """
    def __init__(self, *, fail_idx: int = 0, fail_status: int = 500, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._fail_idx = fail_idx
        self._call_count = 0
        self._fail_status = fail_status

    async def request(
        self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any
    ) -> Any:
        idx = self._call_count
        self._call_count += 1
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if idx == self._fail_idx:
            raise OtaskAPIError(
                status_code=self._fail_status,
                method=method,
                path=path,
                body="Simulated error for fallback test",
            )
        return self.response


def _install_fallback_client(fake_setup: dict[str, Any], *, fail_status: int, fail_idx: int = 0) -> None:
    """Install a _FallbackClient and monkeypatch the server's client factory."""
    resp = fake_setup.get("response") or fake_setup["default_response"]
    client = _FallbackClient(
        response=resp,
        default_response=fake_setup["default_response"],
        fail_status=fail_status,
        fail_idx=fail_idx,
    )
    fake_setup["clients"].append(client)

    # Patch the server module's _client_factory
    import otask_mcp.server as _srv
    _srv._client_factory = lambda config=None: client


# ═══════════════════════════════════════════════════════════════════════════════
# 1. Task list — otask_task_list_get_children
# ═══════════════════════════════════════════════════════════════════════════════


async def test_get_children_sends_json_body(fake_setup: dict[str, Any]) -> None:
    """POST /tasks/list/get-children with JSON body ``{"task_slug": ...}``."""
    result = await server.otask_task_list_get_children(task_slug="task-abc")

    _assert_success_envelope(
        result, method="POST",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/tasks/list/get-children",
    )
    req = last_request(fake_setup)
    assert req == {
        "method": "POST",
        "path": f"/api/v1/ws/{TEST_WS_SLUG}/tasks/list/get-children",
        "params": None,
        "json": {"task_slug": "task-abc"},
    }


async def test_get_children_rejects_empty_slug(fake_setup: dict[str, Any]) -> None:
    """Validation: empty task_slug returns error."""
    result = await server.otask_task_list_get_children(task_slug="")

    _assert_validation_failure(result, substring="task_slug")


# ═══════════════════════════════════════════════════════════════════════════════
# 2. CRM Tasks — otask_crm_tasks_list
# ═══════════════════════════════════════════════════════════════════════════════


async def test_crm_tasks_list_sends_json_body(fake_setup: dict[str, Any]) -> None:
    """POST /crm/tasks with JSON body ``{funnel_id, page, per_page}``."""
    result = await server.otask_crm_tasks_list(funnel_id=7, page=1, per_page=25)

    _assert_success_envelope(
        result, method="POST",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/crm/tasks",
    )
    assert result["params"] == {"funnel_id": 7, "page": 1, "per_page": 25}
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"].endswith("/crm/tasks")
    assert req.get("json") == {"funnel_id": 7, "page": 1, "per_page": 25}


async def test_crm_tasks_list_rejects_empty_funnel_id(fake_setup: dict[str, Any]) -> None:
    """Validation: empty-string funnel_id returns validation error."""
    result = await server.otask_crm_tasks_list(funnel_id="")

    _assert_validation_failure(result)


# ═══════════════════════════════════════════════════════════════════════════════
# 3. CRM Tasks — otask_crm_tasks_list_view
# ═══════════════════════════════════════════════════════════════════════════════


async def test_crm_tasks_list_view_sends_json_body(fake_setup: dict[str, Any]) -> None:
    """POST /crm/tasks/list with JSON body (flat list view)."""
    result = await server.otask_crm_tasks_list_view(funnel_id=3, per_page=50)

    _assert_success_envelope(
        result, method="POST",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/crm/tasks/list",
    )
    assert result["params"]["funnel_id"] == 3
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"].endswith("/crm/tasks/list")
    assert req.get("json", {}).get("funnel_id") == 3


async def test_crm_tasks_list_view_supports_funnel_none(fake_setup: dict[str, Any]) -> None:
    """Workspace-wide query with no funnel_id is valid."""
    result = await server.otask_crm_tasks_list_view()

    _assert_success_envelope(
        result, method="POST",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/crm/tasks/list",
    )
    req = last_request(fake_setup)
    assert "funnel_id" not in req.get("json", {})


# ═══════════════════════════════════════════════════════════════════════════════
# 4. CRM Tasks — otask_crm_task_update
# ═══════════════════════════════════════════════════════════════════════════════


async def test_crm_task_update_sends_patch_body(fake_setup: dict[str, Any]) -> None:
    """PATCH /crm/tasks/{task} with JSON body ``{name, description, priority_id}``."""
    result = await server.otask_crm_task_update(
        task_slug_or_id="crm-task-42",
        name="Updated CRM Task",
        description="New description",
        priority_id=2,
    )

    _assert_success_envelope(
        result, method="PATCH",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/crm/tasks/crm-task-42",
    )
    req = last_request(fake_setup)
    assert req["method"] == "PATCH"
    assert req["path"].endswith("/crm/tasks/crm-task-42")
    assert req.get("json") == {
        "name": "Updated CRM Task",
        "description": "New description",
        "priority_id": 2,
    }


async def test_crm_task_update_rejects_empty_body(fake_setup: dict[str, Any]) -> None:
    """Validation: update with no fields returns error."""
    result = await server.otask_crm_task_update(task_slug_or_id="crm-task-42")

    _assert_validation_failure(result, substring="body must not be empty")


# ═══════════════════════════════════════════════════════════════════════════════
# 5. CRM Tasks — otask_crm_tasks_bulk_delete
# ═══════════════════════════════════════════════════════════════════════════════


async def test_crm_tasks_bulk_delete_sends_lists_payload(fake_setup: dict[str, Any]) -> None:
    """DELETE /crm/tasks with JSON body ``{"lists": [10, 20]}``."""
    result = await server.otask_crm_tasks_bulk_delete(task_ids=[10, 20])

    _assert_success_envelope(
        result, method="DELETE",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/crm/tasks",
    )
    req = last_request(fake_setup)
    assert req["method"] == "DELETE"
    assert req["path"].endswith("/crm/tasks")
    assert req.get("json") == {"lists": [10, 20]}


async def test_crm_tasks_bulk_delete_accepts_slug_or_ids(fake_setup: dict[str, Any]) -> None:
    """``task_slugs_or_ids`` alias works identically."""
    result = await server.otask_crm_tasks_bulk_delete(task_slugs_or_ids=["abc", "def"])

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req.get("json") == {"lists": ["abc", "def"]}


async def test_crm_tasks_bulk_delete_rejects_empty_ids(fake_setup: dict[str, Any]) -> None:
    """Validation: empty task_ids returns error."""
    result = await server.otask_crm_tasks_bulk_delete(task_ids=[])

    _assert_validation_failure(result)


# ═══════════════════════════════════════════════════════════════════════════════
# 6. Comments — otask_comments_list
# ═══════════════════════════════════════════════════════════════════════════════


async def test_comments_list_sends_post_body(fake_setup: dict[str, Any]) -> None:
    """POST /tasks/{slug}/comments/get with JSON body."""
    result = await server.otask_comments_list(task_slug="task-7")

    _assert_success_envelope(
        result, method="POST",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/tasks/task-7/comments/get",
    )
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"].endswith("/tasks/task-7/comments/get")
    # _compact_params strips None values
    assert req.get("json", {}) == {}


async def test_comments_list_passes_excepit_ids(fake_setup: dict[str, Any]) -> None:
    """Filters: excepit_ids and comment_id are forwarded."""
    result = await server.otask_comments_list(
        task_slug="task-7", excepit_ids="1,2,3", comment_id=5,
    )

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req.get("json") == {"excepit_ids": "1,2,3", "comment_id": 5}


# ═══════════════════════════════════════════════════════════════════════════════
# 7. Comments — otask_comment_add
# ═══════════════════════════════════════════════════════════════════════════════


async def test_comment_add_sends_comment_body(fake_setup: dict[str, Any]) -> None:
    """POST /tasks/{slug}/comments/store with JSON body ``{comment, parent_id}``."""
    result = await server.otask_comment_add(
        task_slug="task-7", comment="Hello world",
    )

    _assert_success_envelope(
        result, method="POST",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/tasks/task-7/comments/store",
    )
    req = last_request(fake_setup)
    assert req["method"] == "POST"
    assert req["path"].endswith("/tasks/task-7/comments/store")
    assert req.get("json", {}).get("comment") == "Hello world"
    assert "parent_id" not in req.get("json", {})


async def test_comment_add_uses_text_alias(fake_setup: dict[str, Any]) -> None:
    """``text`` param alias is used when ``comment`` is not provided."""
    result = await server.otask_comment_add(task_slug="task-7", text="via text alias")

    assert result["ok"] is True
    req = last_request(fake_setup)
    assert req.get("json", {}).get("comment") == "via text alias"


async def test_comment_add_rejects_empty(fake_setup: dict[str, Any]) -> None:
    """Validation: empty comment returns error."""
    result = await server.otask_comment_add(task_slug="task-7")

    _assert_validation_failure(result)


# ═══════════════════════════════════════════════════════════════════════════════
# 8. Comments — otask_task_comment_update
# ═══════════════════════════════════════════════════════════════════════════════


async def test_comment_update_sends_patch_body(fake_setup: dict[str, Any]) -> None:
    """PATCH /tasks/{slug}/comments/{slug}/update with JSON body ``{comment}``."""
    result = await server.otask_task_comment_update(
        task_slug="task-7", comment_slug="comment-42", comment="Updated text",
    )

    _assert_success_envelope(
        result, method="PATCH",
        endpoint=(
            f"/api/v1/ws/{TEST_WS_SLUG}/tasks/task-7/comments/comment-42/update"
        ),
    )
    req = last_request(fake_setup)
    assert req["method"] == "PATCH"
    assert req["path"].endswith("/comments/comment-42/update")
    assert req.get("json") == {"comment": "Updated text"}


async def test_comment_update_fallback_on_405(fake_setup: dict[str, Any]) -> None:
    """Bug #79: PATCH 405 -> delete-and-recreate fallback chain.

    Uses a one-shot error: first request (PATCH) fails with 405,
    then fallback (POST + DELETE) succeeds.
    """
    _install_fallback_client(fake_setup, fail_status=405, fail_idx=0)

    result = await server.otask_task_comment_update(
        task_slug="task-7", comment_slug="comment-42", comment="Recreated text",
    )

    assert result["ok"] is True
    assert result.get("_method") == "delete-and-recreate"

    requests = fake_setup["clients"][-1].requests
    assert len(requests) == 3  # original PATCH + POST create + DELETE old
    assert requests[1]["method"] == "POST"
    assert requests[1]["path"].endswith("/comments/store")
    assert requests[2]["method"] == "DELETE"
    assert requests[2]["path"].endswith("/comments/comment-42/destroy")


async def test_comment_update_rejects_empty_text(fake_setup: dict[str, Any]) -> None:
    """Validation: empty comment text returns error."""
    result = await server.otask_task_comment_update(
        task_slug="task-7", comment_slug="c-1",
    )

    _assert_validation_failure(result)


# ═══════════════════════════════════════════════════════════════════════════════
# 9. Members — otask_members_list
# ═══════════════════════════════════════════════════════════════════════════════


async def test_members_list_uses_get_query(fake_setup: dict[str, Any]) -> None:
    """GET /members with query params."""
    result = await server.otask_members_list(page=1, per_page=50)

    _assert_success_envelope(
        result, method="GET",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/members",
    )
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"].endswith("/members")
    assert req.get("params", {}).get("per_page") == 50


async def test_members_list_404_fallback(fake_setup: dict[str, Any]) -> None:
    """404 on /members -> fallback to GET /members/list.

    Uses a one-shot error: first request fails with 404,
    fallback to /members/list succeeds.
    """
    _install_fallback_client(fake_setup, fail_status=404, fail_idx=0)

    result = await server.otask_members_list()

    assert result["ok"] is True
    assert "/members/list" in result["endpoint"]

    requests = fake_setup["clients"][-1].requests
    assert requests[0]["path"].endswith("/members")
    assert requests[1]["path"].endswith("/members/list")


# ═══════════════════════════════════════════════════════════════════════════════
# 10. Members — otask_member_cancel (cancel invite fallback)
# ═══════════════════════════════════════════════════════════════════════════════


async def test_member_cancel_deletes_cancel_endpoint(fake_setup: dict[str, Any]) -> None:
    """DELETE /members/{id}/cancel when no error."""
    result = await server.otask_member_cancel(member_id=42)

    _assert_success_envelope(
        result, method="DELETE",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/members/42/cancel",
    )
    req = last_request(fake_setup)
    assert req["method"] == "DELETE"
    assert req["path"].endswith("/members/42/cancel")


async def test_member_cancel_404_fallback_to_invite(fake_setup: dict[str, Any]) -> None:
    """404 on /members/{id}/cancel -> fallback to DELETE /members/{id}/invite."""
    _install_fallback_client(fake_setup, fail_status=404, fail_idx=0)

    result = await server.otask_member_cancel(member_id=42)

    assert result["ok"] is True
    assert result.get("fallback") is True
    assert "/members/42/invite" in result["endpoint"]

    requests = fake_setup["clients"][-1].requests
    assert len(requests) == 2
    assert requests[0]["path"].endswith("/members/42/cancel")
    assert requests[1]["path"].endswith("/members/42/invite")


async def test_member_cancel_invite_uses_same_fallback(fake_setup: dict[str, Any]) -> None:
    """otask_member_cancel_invite has identical fallback behaviour."""
    _install_fallback_client(fake_setup, fail_status=404, fail_idx=0)

    result = await server.otask_member_cancel_invite(member_id=99)

    assert result["ok"] is True
    assert result.get("fallback") is True
    requests = fake_setup["clients"][-1].requests
    assert len(requests) == 2
    assert requests[1]["path"].endswith("/members/99/invite")


# ═══════════════════════════════════════════════════════════════════════════════
# 11. Storage — otask_storage_browse
# ═══════════════════════════════════════════════════════════════════════════════


async def test_storage_browse_root_uses_storages_endpoint(fake_setup: dict[str, Any]) -> None:
    """GET /storages for root browse."""
    result = await server.otask_storage_browse()

    _assert_success_envelope(
        result, method="GET",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/storages",
    )
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"].endswith("/storages")


async def test_storage_browse_folder_uses_folder_endpoint(fake_setup: dict[str, Any]) -> None:
    """GET /storages/{folder_slug} for folder browse."""
    result = await server.otask_storage_browse(folder_slug="folder-abc")

    _assert_success_envelope(
        result, method="GET",
        endpoint=f"/api/v1/ws/{TEST_WS_SLUG}/storages/folder-abc",
    )
    req = last_request(fake_setup)
    assert req["method"] == "GET"
    assert req["path"].endswith("/storages/folder-abc")


async def test_storage_browse_500_fallback(fake_setup: dict[str, Any]) -> None:
    """500 on root /storages -> fallback to GET /storages/media.

    Uses a one-shot error: first request fails with 500,
    fallback to /storages/media succeeds.
    """
    _install_fallback_client(fake_setup, fail_status=500, fail_idx=0)

    result = await server.otask_storage_browse()

    assert result["ok"] is True
    assert "/storages/media" in result["endpoint"]

    requests = fake_setup["clients"][-1].requests
    assert len(requests) == 2
    assert requests[0]["path"].endswith("/storages")
    assert requests[1]["path"].endswith("/storages/media")


async def test_storage_browse_fallback_itself_500(fake_setup: dict[str, Any]) -> None:
    """When both /storages AND /storages/media return 500, the fallback error is returned.

    Uses a two-shot error: first two requests both fail with 500.
    """
    _install_fallback_client(fake_setup, fail_status=500, fail_idx=0)
    # Need second call to also fail; make the default response also raise
    fake_setup["clients"][-1]._fail_idx = 0
    fake_setup["clients"][-1]._call_count = 0
    # The fallback is the second call (idx 1), so fail both 0 and 1
    # Actually, let's just make first 2 calls fail
    client = fake_setup["clients"][-1]
    async def fail_twice(method, path, *, params=None, **kwargs):
        idx = client._call_count
        client._call_count += 1
        client.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if idx <= 1:  # fail both first and second call
            raise OtaskAPIError(
                status_code=500,
                method=method,
                path=path,
                body="Simulated 500",
            )
        return client.response

    client.request = fail_twice  # type: ignore[assignment]

    result = await server.otask_storage_browse()

    assert result["ok"] is False
    assert "/storages/media" in result.get("endpoint", "")


# ═══════════════════════════════════════════════════════════════════════════════
# 12. Storage — otask_storage_create_folder (mutation)
# ═══════════════════════════════════════════════════════════════════════════════


async def test_storage_create_folder_sends_post(fake_setup: dict[str, Any]) -> None:
    """POST /storages/media/create-folder with JSON body when parent_slug is provided.

    The body uses ``folderNew`` and ``currentFolder`` keys (not ``name``/``parent_slug``).
    """
    result = await server.otask_storage_create_folder(
        name="My New Folder", parent_slug="parent-42",
    )

    assert result["ok"] is True
    # The tool performs a post-create browse to recover a folder slug, so its
    # final request is GET. Select the mutation request explicitly.
    requests = fake_setup["clients"][-1].requests
    req = next(request for request in requests if request["method"] == "POST")
    assert req["path"].endswith("/storages/media/create-folder")
    # Body keys: folderNew and currentFolder (per build_storage_create_folder_body)
    assert req.get("json", {}).get("folderNew") == "My New Folder"
    assert req.get("json", {}).get("currentFolder") == "parent-42"


async def test_storage_create_folder_rejects_missing_name(fake_setup: dict[str, Any]) -> None:
    """Validation: missing name returns error."""
    result = await server.otask_storage_create_folder()

    _assert_validation_failure(result, substring="name")


async def test_storage_create_folder_resolves_parent_via_browse(
    fake_setup: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Root creation resolves a slug, posts, then browses the parent folder."""

    class CreateFolderClient(FakeClient):
        async def request(
            self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any
        ) -> Any:
            self.requests.append({"method": method, "path": path, "params": params, **kwargs})
            if path.endswith("/storages"):
                return {"meta": {"folder": {"slug": "root-1"}}}
            if path.endswith("/storages/media/create-folder"):
                return {"data": None}
            if path.endswith("/storages/root-1"):
                return {"data": [{"slug": "new-folder", "name": "Test Folder"}]}
            raise AssertionError(f"Unexpected storage request: {method} {path}")

    client = CreateFolderClient(default_response=fake_setup["default_response"])
    monkeypatch.setattr(server, "_get_client", lambda config=None: client)
    result = await server.otask_storage_create_folder(name="Test Folder")

    requests = client.requests
    assert len(requests) == 3
    assert requests[0]["method"] == "GET"
    assert requests[0]["path"].endswith("/storages")
    assert requests[1]["method"] == "POST"
    body = requests[1].get("json", {})
    assert body == {"folderNew": "Test Folder", "currentFolder": "root-1"}
    assert requests[2]["method"] == "GET"
    assert requests[2]["path"].endswith("/storages/root-1")
    assert result["data"] == {"slug": "new-folder", "name": "Test Folder"}


# ═══════════════════════════════════════════════════════════════════════════════
# Cross-cutting: success envelope invariants
# ═══════════════════════════════════════════════════════════════════════════════


async def test_all_12_contract_tools_return_success_envelope(fake_setup: dict[str, Any]) -> None:
    """Every contracted tool returns the canonical success envelope.

    Calls all 12 tools sequentially and verifies ok=True + required keys.
    """
    calls: list[tuple[str, Any]] = [
        ("get_children", await server.otask_task_list_get_children(task_slug="t1")),
        ("crm_tasks_list", await server.otask_crm_tasks_list(funnel_id=1)),
        ("crm_tasks_list_view", await server.otask_crm_tasks_list_view()),
        ("crm_task_update", await server.otask_crm_task_update(task_slug_or_id="t1", name="n")),
        ("crm_bulk_delete", await server.otask_crm_tasks_bulk_delete(task_ids=[1])),
        ("comments_list", await server.otask_comments_list(task_slug="t1")),
        ("comment_add", await server.otask_comment_add(task_slug="t1", comment="c")),
        ("comment_update", await server.otask_task_comment_update(task_slug="t1", comment_slug="c1", comment="c")),
        ("members_list", await server.otask_members_list()),
        ("member_cancel", await server.otask_member_cancel(member_id=1)),
        ("storage_browse", await server.otask_storage_browse()),
        ("storage_create_folder", await server.otask_storage_create_folder(name="x", parent_slug="p")),
    ]

    for name, result in calls:
        assert isinstance(result, dict), f"{name}: expected dict, got {type(result)}"
        assert result["ok"] is True, f"{name}: expected ok=True, got {result.get('ok')}"
        assert "method" in result, f"{name}: missing 'method'"
        assert "endpoint" in result, f"{name}: missing 'endpoint'"
        assert "data" in result, f"{name}: missing 'data'"
