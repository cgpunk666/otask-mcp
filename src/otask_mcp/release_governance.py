from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
import re
import subprocess
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]

DEFAULT_REQUIRED_ARTIFACTS = (
    "docs/coverage-report.json",
    "docs/coverage-report.md",
    "docs/observability-report.json",
    "docs/observability-report.md",
    "docs/live-contract-smoke-report.json",
    "docs/slo-evaluation-report.json",
)


@dataclass
class CheckResult:
    name: str
    ok: bool
    severity: str
    details: str
    data: dict[str, Any]


@dataclass
class PreflightConfig:
    root: Path
    release_version: str | None = None
    max_artifact_age_hours: int = 72
    required_artifacts: tuple[str, ...] = DEFAULT_REQUIRED_ARTIFACTS
    fail_on_dirty_git: bool = True


def _read_pyproject_version(root: Path) -> str:
    pyproject_path = root / "pyproject.toml"
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def _read_init_version(root: Path) -> str:
    init_path = root / "src" / "otask_mcp" / "__init__.py"
    content = init_path.read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', content)
    if not match:
        raise ValueError("Could not parse __version__ from src/otask_mcp/__init__.py")
    return match.group(1)


def _read_test_version(root: Path) -> str | None:
    test_path = root / "tests" / "test_imports.py"
    if not test_path.exists():
        return None
    content = test_path.read_text(encoding="utf-8")
    match = re.search(r'__version__\s*==\s*"([^"]+)"', content)
    if not match:
        return None
    return match.group(1)


def check_version_consistency(config: PreflightConfig) -> CheckResult:
    pyproject_version = _read_pyproject_version(config.root)
    init_version = _read_init_version(config.root)
    test_version = _read_test_version(config.root)

    values: dict[str, Any] = {
        "pyproject": pyproject_version,
        "package_init": init_version,
        "test_expected": test_version,
    }

    candidates = [pyproject_version, init_version]
    if test_version is not None:
        candidates.append(test_version)

    unique = sorted(set(candidates))
    ok = len(unique) == 1
    details = "All version declarations are consistent." if ok else f"Version mismatch: {values}"

    if config.release_version is not None:
        matches_release = pyproject_version == config.release_version
        values["requested_release_version"] = config.release_version
        ok = ok and matches_release
        if not matches_release:
            details = f"Release version mismatch: pyproject={pyproject_version} requested={config.release_version}"

    return CheckResult(
        name="version_consistency",
        ok=ok,
        severity="error",
        details=details,
        data=values,
    )


def check_changelog_sanity(config: PreflightConfig) -> CheckResult:
    changelog_path = config.root / "CHANGELOG.md"
    content = changelog_path.read_text(encoding="utf-8")
    headings = re.findall(r"^## \[(.+?)\](?: - (\d{4}-\d{2}-\d{2}))?$", content, flags=re.MULTILINE)

    has_unreleased = any(name == "Unreleased" for name, _ in headings)
    release_version = config.release_version or _read_pyproject_version(config.root)
    release_heading = next(((name, date) for name, date in headings if name == release_version), None)

    unreleased_has_placeholder = "- No unreleased changes yet." in content
    unreleased_section_ok = has_unreleased

    date_ok = False
    if release_heading is not None:
        _, release_date = release_heading
        if release_date:
            dt.date.fromisoformat(release_date)
            date_ok = True

    ok = unreleased_section_ok and release_heading is not None and date_ok
    details = "Changelog contains Unreleased and dated release section."
    if not ok:
        details = (
            f"Changelog sanity failed: has_unreleased={has_unreleased}, "
            f"release_section_found={release_heading is not None}, release_date_valid={date_ok}"
        )

    return CheckResult(
        name="changelog_sanity",
        ok=ok,
        severity="error",
        details=details,
        data={
            "release_version": release_version,
            "has_unreleased": has_unreleased,
            "unreleased_has_placeholder": unreleased_has_placeholder,
            "release_section": release_heading,
        },
    )


def check_artifacts(config: PreflightConfig, now: dt.datetime | None = None) -> CheckResult:
    now_ts = now or dt.datetime.now(dt.timezone.utc)
    missing: list[str] = []
    stale: list[dict[str, Any]] = []
    present: list[dict[str, Any]] = []

    for rel in config.required_artifacts:
        path = config.root / rel
        if not path.exists():
            missing.append(rel)
            continue

        mtime = dt.datetime.fromtimestamp(path.stat().st_mtime, tz=dt.timezone.utc)
        age_hours = (now_ts - mtime).total_seconds() / 3600
        item = {
            "path": rel,
            "modified_at": mtime.isoformat(),
            "age_hours": round(age_hours, 2),
        }
        present.append(item)
        if age_hours > config.max_artifact_age_hours:
            stale.append(item)

    ok = not missing and not stale
    details = "Required artifacts are present and fresh." if ok else "Missing or stale release artifacts detected."

    return CheckResult(
        name="artifact_freshness",
        ok=ok,
        severity="error",
        details=details,
        data={
            "max_age_hours": config.max_artifact_age_hours,
            "required": list(config.required_artifacts),
            "missing": missing,
            "stale": stale,
            "present": present,
        },
    )


def check_git_state(config: PreflightConfig) -> CheckResult:
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=config.root,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        return CheckResult(
            name="git_state",
            ok=False,
            severity="warning",
            details=f"Unable to run git status: {exc}",
            data={"enforced": False},
        )

    changed = [line for line in proc.stdout.splitlines() if line.strip()]
    in_ci = os.getenv("CI", "").lower() in {"1", "true", "yes"}

    enforced = config.fail_on_dirty_git and not in_ci
    ok = (not changed) if enforced else True
    details = "Git working tree is clean." if not changed else "Working tree has uncommitted changes."
    if in_ci and changed:
        details += " CI mode detected: marking advisory-only."

    return CheckResult(
        name="git_state",
        ok=ok,
        severity="error" if enforced else "warning",
        details=details,
        data={
            "changed_count": len(changed),
            "changed_preview": changed[:20],
            "ci": in_ci,
            "enforced": enforced,
            "guidance": "Run `git status --short` locally and release only from a clean tree.",
        },
    )


def run_release_preflight(config: PreflightConfig) -> dict[str, Any]:
    checks = [
        check_version_consistency(config),
        check_changelog_sanity(config),
        check_artifacts(config),
        check_git_state(config),
    ]

    failed = [c for c in checks if not c.ok and c.severity == "error"]
    warnings = [c for c in checks if not c.ok and c.severity != "error"]
    exit_code = 0 if not failed else 1

    summary = {
        "ok": exit_code == 0,
        "exit_code": exit_code,
        "release_version": config.release_version or _read_pyproject_version(config.root),
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "checks": [asdict(c) for c in checks],
        "counts": {
            "total": len(checks),
            "failed": len(failed),
            "warnings": len(warnings),
            "passed": len(checks) - len(failed) - len(warnings),
        },
    }
    return summary


def render_human_summary(summary: dict[str, Any]) -> str:
    lines = [
        f"release-preflight {'PASS' if summary['ok'] else 'FAIL'} (exit_code={summary['exit_code']})",
        f"release_version={summary['release_version']}",
    ]
    for check in summary["checks"]:
        status = "ok" if check["ok"] else check["severity"]
        lines.append(f"- {check['name']}: {status}; {check['details']}")
    return "\n".join(lines)


def write_summary(path: Path, summary: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
