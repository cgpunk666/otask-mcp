from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def test_package_imports() -> None:
    import otask_mcp

    assert otask_mcp.__version__ == "0.2.0"


def test_server_imports() -> None:
    from otask_mcp.server import main, mcp, otask_health

    assert callable(main)
    assert mcp.name == "otask"
    assert otask_health() == {"ok": True, "status": "ok", "service": "otask-mcp"}
