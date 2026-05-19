from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_smoke_script_missing_credentials_fails_without_secret_values() -> None:
    env = os.environ.copy()
    env.pop("OTASK_USER", None)
    env.pop("OTASK_PASSWORD", None)
    env["OTASK_BASE_URL"] = "https://api.otask.ru"
    fake_secret = "super-secret-value-that-must-not-appear"
    env["UNRELATED_SECRET_VALUE"] = fake_secret

    result = subprocess.run(
        [sys.executable, "scripts/smoke_otask.py"],
        cwd=REPO_ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    combined_output = result.stdout + result.stderr
    assert result.returncode == 2
    assert "Missing required environment variable(s): OTASK_USER, OTASK_PASSWORD" in combined_output
    assert "OTASK_USER" in combined_output
    assert "OTASK_PASSWORD" in combined_output
    assert fake_secret not in combined_output
