from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from otask_mcp import server
from otask_mcp.client import OtaskAPIError
from otask_mcp.config import OtaskConfig
from otask_mcp.tools._storage_helpers import (
    build_storage_upload_file_variants,
    normalize_optional_storage_slug,
)


class SequencedClient:
    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.requests: list[dict[str, Any]] = []

    async def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "path": path, "params": params, **kwargs})
        if not self.responses:
            return {"ok": True}
        current = self.responses.pop(0)
        if isinstance(current, Exception):
            raise current
        return current


@pytest.fixture()
def patch_server(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {
        "config": OtaskConfig(user="user", password="pw", base_url="https://api.test", default_ws_slug="00000000-0000-0000-0000-000000000001"),
        "responses": [],
        "clients": [],
    }

    def config_factory() -> OtaskConfig:
        return state["config"]

    def client_factory(config: OtaskConfig | None = None) -> SequencedClient:
        client = SequencedClient(state["responses"])
        state["clients"].append(client)
        return client

    monkeypatch.setattr(server, "_config_factory", config_factory)
    monkeypatch.setattr(server, "_client_factory", client_factory)
    return state


async def test_storage_browse_fallbacks_to_media_after_500_root(patch_server: dict[str, Any]) -> None:
    patch_server["responses"] = [
        OtaskAPIError(status_code=500, method="GET", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/storages", body="server"),
        {"data": [{"id": 1}]},
    ]

    result = await server.otask_storage_browse()

    assert result["ok"] is True
    assert result["endpoint"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media"
    reqs = patch_server["clients"][-1].requests
    assert reqs[0]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages"
    assert reqs[1]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media"


async def test_storage_upload_retries_file_field_variants_on_server_error(patch_server: dict[str, Any], tmp_path: Any) -> None:
    f = tmp_path / "x.txt"
    f.write_text("hello")
    patch_server["responses"] = [
        OtaskAPIError(status_code=500, method="POST", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/upload", body="server"),
        {"ok": True, "id": 99},
    ]

    result = await server.otask_storage_upload(file_path=str(f))

    assert result["ok"] is True
    reqs = patch_server["clients"][-1].requests
    assert reqs[0]["path"] == "/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/upload"
    assert list(reqs[0]["files"].keys()) == ["file"]
    assert list(reqs[1]["files"].keys()) == ["media"]


async def test_storage_upload_keeps_upstream_error_after_all_variants_fail(patch_server: dict[str, Any], tmp_path: Any) -> None:
    f = tmp_path / "x.txt"
    f.write_text("hello")
    patch_server["responses"] = [
        OtaskAPIError(status_code=500, method="POST", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/upload", body="server"),
        OtaskAPIError(status_code=500, method="POST", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/upload", body="server"),
        OtaskAPIError(status_code=500, method="POST", path="/api/v1/ws/00000000-0000-0000-0000-000000000001/storages/media/upload", body="server"),
    ]

    result = await server.otask_storage_upload(file_path=str(f))

    assert result["ok"] is False
    assert result["error_code"] == "upstream_error"


def test_storage_slug_normalization_and_upload_variants_helpers() -> None:
    assert normalize_optional_storage_slug("  ") is None
    assert normalize_optional_storage_slug(" folder-1 ") == "folder-1"
    variants = build_storage_upload_file_variants(filename="a.txt", file_bytes=b"x")
    assert [list(v.keys())[0] for v in variants] == ["file", "media", "files[]"]
