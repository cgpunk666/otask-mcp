from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass
from pathlib import Path
import re
import subprocess
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]


@dataclass
class TaggingConfig:
    root: Path
    tag: str | None = None
    apply: bool = False
    output_path: Path | None = None


@dataclass
class TaggingCheck:
    name: str
    ok: bool
    details: str
    data: dict[str, Any]


def _run_git(root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=root, check=False, capture_output=True, text=True)


def read_pyproject_version(root: Path) -> str:
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def read_init_version(root: Path) -> str:
    content = (root / "src" / "otask_mcp" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', content)
    if not match:
        raise ValueError("Could not parse __version__ from src/otask_mcp/__init__.py")
    return match.group(1)


def changelog_has_release(root: Path, version: str) -> tuple[bool, str | None]:
    content = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(rf"^## \[{re.escape(version)}\](?: - (\d{{4}}-\d{{2}}-\d{{2}}))?$", content, flags=re.MULTILINE)
    if not match:
        return False, None
    return True, match.group(1)


def derive_expected_tag(version: str) -> str:
    return f"v{version}"


def _check_version_and_tag(root: Path, tag: str | None) -> tuple[list[TaggingCheck], str, str]:
    pyproject_version = read_pyproject_version(root)
    init_version = read_init_version(root)
    expected_tag = derive_expected_tag(pyproject_version)
    effective_tag = tag or expected_tag

    checks: list[TaggingCheck] = []

    versions_ok = pyproject_version == init_version
    checks.append(
        TaggingCheck(
            name="version_consistency",
            ok=versions_ok,
            details="pyproject and package __version__ are consistent" if versions_ok else "pyproject and package __version__ mismatch",
            data={"pyproject": pyproject_version, "package_init": init_version},
        )
    )

    release_exists, release_date = changelog_has_release(root, pyproject_version)
    checks.append(
        TaggingCheck(
            name="changelog_release_section",
            ok=release_exists,
            details="changelog contains release section for current version"
            if release_exists
            else "changelog missing release section for current version",
            data={"version": pyproject_version, "release_date": release_date},
        )
    )

    tag_matches = effective_tag == expected_tag
    checks.append(
        TaggingCheck(
            name="tag_matches_version",
            ok=tag_matches,
            details="tag matches expected version-derived tag" if tag_matches else "tag does not match version-derived expected tag",
            data={"expected_tag": expected_tag, "provided_tag": effective_tag},
        )
    )

    return checks, pyproject_version, effective_tag


def _check_tag_state(root: Path, tag: str) -> tuple[TaggingCheck, str, str, bool]:
    head_proc = _run_git(root, ["rev-parse", "HEAD"])
    if head_proc.returncode != 0:
        raise RuntimeError(head_proc.stderr.strip() or "Unable to read HEAD commit")
    head_commit = head_proc.stdout.strip()

    tag_proc = _run_git(root, ["rev-parse", "--verify", f"refs/tags/{tag}"])
    if tag_proc.returncode != 0:
        return (
            TaggingCheck(
                name="git_tag_state",
                ok=True,
                details="tag does not exist yet",
                data={"tag": tag, "head_commit": head_commit, "tag_exists": False},
            ),
            head_commit,
            "",
            False,
        )

    tag_commit_proc = _run_git(root, ["rev-list", "-n", "1", tag])
    if tag_commit_proc.returncode != 0:
        raise RuntimeError(tag_commit_proc.stderr.strip() or f"Unable to resolve commit for tag {tag}")

    tag_commit = tag_commit_proc.stdout.strip()
    same_commit = tag_commit == head_commit

    return (
        TaggingCheck(
            name="git_tag_state",
            ok=same_commit,
            details="tag already exists on HEAD" if same_commit else "tag already exists on a different commit",
            data={"tag": tag, "head_commit": head_commit, "tag_exists": True, "tag_commit": tag_commit},
        ),
        head_commit,
        tag_commit,
        True,
    )


def run_release_tagging(config: TaggingConfig) -> dict[str, Any]:
    checks, version, tag = _check_version_and_tag(config.root, config.tag)

    tag_check, head_commit, tag_commit, tag_exists = _check_tag_state(config.root, tag)
    checks.append(tag_check)

    failed = [c for c in checks if not c.ok]

    action: dict[str, Any] = {
        "mode": "apply" if config.apply else "dry-run",
        "tag": tag,
        "head_commit": head_commit,
        "created": False,
        "status": "blocked" if failed else "ready",
    }

    if not failed:
        if tag_exists:
            action["status"] = "noop"
            action["reason"] = "tag already exists on HEAD"
        elif config.apply:
            msg = f"Release {tag}"
            create = _run_git(config.root, ["tag", "-a", tag, "-m", msg, head_commit])
            if create.returncode != 0:
                checks.append(
                    TaggingCheck(
                        name="tag_creation",
                        ok=False,
                        details="failed to create tag",
                        data={"stderr": create.stderr.strip()},
                    )
                )
                failed.append(checks[-1])
                action["status"] = "failed"
            else:
                action["created"] = True
                action["status"] = "created"
                action["message"] = msg
        else:
            action["status"] = "would_create"

    summary = {
        "ok": len(failed) == 0,
        "exit_code": 0 if len(failed) == 0 else 1,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "version": version,
        "expected_tag": derive_expected_tag(version),
        "tag": tag,
        "checks": [asdict(c) for c in checks],
        "action": action,
    }

    if config.output_path is not None:
        config.output_path.parent.mkdir(parents=True, exist_ok=True)
        config.output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return summary


def render_human_summary(summary: dict[str, Any]) -> str:
    lines = [
        f"release-tagging {'PASS' if summary['ok'] else 'FAIL'} (exit_code={summary['exit_code']})",
        f"version={summary['version']} tag={summary['tag']} expected_tag={summary['expected_tag']}",
    ]
    for check in summary["checks"]:
        lines.append(f"- {check['name']}: {'ok' if check['ok'] else 'error'}; {check['details']}")
    action = summary["action"]
    lines.append(f"action: mode={action['mode']} status={action['status']} created={action['created']}")
    return "\n".join(lines)
