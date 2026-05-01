from __future__ import annotations

from pathlib import Path
import subprocess

from otask_mcp.release_tagging import TaggingConfig, derive_expected_tag, run_release_tagging


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True)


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

    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test User")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "initial")
    return tmp_path


def test_derive_expected_tag() -> None:
    assert derive_expected_tag("1.2.3") == "v1.2.3"


def test_dry_run_would_create_tag(tmp_path: Path) -> None:
    root = _repo_fixture(tmp_path)
    report = tmp_path / "report.json"
    summary = run_release_tagging(TaggingConfig(root=root, output_path=report))

    assert summary["ok"] is True
    assert summary["action"]["mode"] == "dry-run"
    assert summary["action"]["status"] == "would_create"
    assert report.exists()


def test_fails_when_tag_mismatches_version(tmp_path: Path) -> None:
    root = _repo_fixture(tmp_path)
    summary = run_release_tagging(TaggingConfig(root=root, tag="v9.9.9"))

    assert summary["ok"] is False
    assert any(c["name"] == "tag_matches_version" and not c["ok"] for c in summary["checks"])


def test_fails_if_tag_exists_on_other_commit(tmp_path: Path) -> None:
    root = _repo_fixture(tmp_path)
    _git(root, "tag", "-a", "v1.2.3", "-m", "old release")

    _write(root / "notes.txt", "later\n")
    _git(root, "add", "notes.txt")
    _git(root, "commit", "-m", "later")

    summary = run_release_tagging(TaggingConfig(root=root, tag="v1.2.3"))

    assert summary["ok"] is False
    tag_check = next(c for c in summary["checks"] if c["name"] == "git_tag_state")
    assert tag_check["ok"] is False


def test_apply_creates_tag(tmp_path: Path) -> None:
    root = _repo_fixture(tmp_path)
    summary = run_release_tagging(TaggingConfig(root=root, apply=True))

    assert summary["ok"] is True
    assert summary["action"]["status"] == "created"

    proc = subprocess.run(["git", "rev-parse", "--verify", "refs/tags/v1.2.3"], cwd=root, check=False)
    assert proc.returncode == 0
