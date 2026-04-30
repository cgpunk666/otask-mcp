from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

from otask_mcp.release_governance import PreflightConfig, check_artifacts, check_git_state, run_release_preflight


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _repo_fixture(tmp_path: Path) -> Path:
    _write(
        tmp_path / "pyproject.toml",
        """
[project]
name = "otask-mcp"
version = "1.2.3"
""".strip()
        + "\n",
    )
    _write(tmp_path / "src" / "otask_mcp" / "__init__.py", '__version__ = "1.2.3"\n')
    _write(tmp_path / "tests" / "test_imports.py", 'assert otask_mcp.__version__ == "1.2.3"\n')
    _write(
        tmp_path / "CHANGELOG.md",
        """
# Changelog

## [Unreleased]

- No unreleased changes yet.

## [1.2.3] - 2026-05-21

### Added
- Test release.
""".strip()
        + "\n",
    )
    return tmp_path


def test_run_release_preflight_happy_path(tmp_path: Path) -> None:
    root = _repo_fixture(tmp_path)
    artifact = root / "docs" / "coverage-report.json"
    _write(artifact, "{}\n")

    config = PreflightConfig(
        root=root,
        release_version="1.2.3",
        required_artifacts=("docs/coverage-report.json",),
        fail_on_dirty_git=False,
    )

    summary = run_release_preflight(config)
    assert summary["ok"] is True
    assert summary["exit_code"] == 0
    assert summary["counts"]["failed"] == 0


def test_check_artifacts_detects_stale_files(tmp_path: Path) -> None:
    root = _repo_fixture(tmp_path)
    artifact = root / "docs" / "coverage-report.json"
    _write(artifact, "{}\n")

    old = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc).timestamp()
    os.utime(artifact, (old, old))

    config = PreflightConfig(root=root, required_artifacts=("docs/coverage-report.json",), max_artifact_age_hours=1)
    now = dt.datetime(2026, 1, 3, tzinfo=dt.timezone.utc)
    result = check_artifacts(config, now=now)

    assert result.ok is False
    assert result.data["stale"]


def test_git_state_is_advisory_in_ci_when_dirty(tmp_path: Path, monkeypatch) -> None:
    root = _repo_fixture(tmp_path)
    monkeypatch.setenv("CI", "true")

    config = PreflightConfig(root=root, fail_on_dirty_git=True)
    result = check_git_state(config)

    assert result.ok is True
    assert result.severity == "warning"
    assert result.data["ci"] is True


def test_run_release_preflight_fails_on_version_mismatch(tmp_path: Path) -> None:
    root = _repo_fixture(tmp_path)
    _write(root / "src" / "otask_mcp" / "__init__.py", '__version__ = "9.9.9"\n')
    _write(root / "docs" / "coverage-report.json", "{}\n")

    config = PreflightConfig(
        root=root,
        required_artifacts=("docs/coverage-report.json",),
        fail_on_dirty_git=False,
    )
    summary = run_release_preflight(config)

    assert summary["ok"] is False
    assert summary["exit_code"] == 1
    assert any(check["name"] == "version_consistency" and not check["ok"] for check in summary["checks"])
