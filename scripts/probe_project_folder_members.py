"""Probe oTask API for project folder_id and member_ids update paths."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from otask_mcp.client import OtaskAPIError, OtaskClient
from otask_mcp.config import OtaskConfig

WS = "866076a5-0711-4045-8b42-00d5b1e6f70c"
PROJ = "e77ec3b6-923a-420e-a814-5635db3101cc"


async def try_req(
    client: OtaskClient,
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> None:
    label = f"{method} {path} {json_body or params or ''}"
    try:
        data = await client.request(method, path, json=json_body, params=params)
        print("OK", label, json.dumps(data, ensure_ascii=False)[:500])
    except OtaskAPIError as exc:
        print("ERR", label, exc.status_code, (exc.body or exc.message or "")[:300])


async def main() -> None:
    cfg = OtaskConfig.from_env()
    client = OtaskClient(cfg)

    panel = await client.request(
        "GET",
        f"/api/v1/ws/{WS}/panel/projects",
        params={"per_page": 5, "page": 1},
    )
    inner = panel.get("data", panel) if isinstance(panel, dict) else panel
    if isinstance(inner, dict):
        print("PANEL_KEYS", sorted(inner.keys()))
        folders = inner.get("folders") or inner.get("projectFolders") or inner.get("foldersOptions")
        if folders is not None:
            print("FOLDERS_SAMPLE", json.dumps(folders, ensure_ascii=False)[:800])

    # Workspace bootstrap (POST) may expose folders
    await try_req(client, "POST", f"/api/v1/ws/{WS}", json_body={})

    bodies = [
        {"folder_id": 115},
        {"member_ids": [10117, 11431, 10977]},
        {"members": [10117, 11431, 10977]},
        {"folder_id": 115, "member_ids": [10117, 11431, 10977]},
    ]
    for body in bodies:
        await try_req(client, "PATCH", f"/api/v1/ws/{WS}/projects/{PROJ}", json_body=body)
        await try_req(client, "POST", f"/api/v1/ws/{WS}/projects/{PROJ}", json_body=body)

    for body in [{"position": 0, "folder_id": 115}, {"folder_id": 115}]:
        await try_req(
            client,
            "PUT",
            f"/api/v1/ws/{WS}/projects/{PROJ}/change-position",
            json_body=body,
        )

    create_bodies = [
        {"name": "[MCP-PROBE] folder+members", "folder_id": 115, "member_ids": [10117, 11431, 10977]},
        {"name": "[MCP-PROBE] folder only", "folder_id": 115},
    ]
    for body in create_bodies:
        await try_req(client, "POST", f"/api/v1/ws/{WS}/projects/create", json_body=body)


if __name__ == "__main__":
    asyncio.run(main())
