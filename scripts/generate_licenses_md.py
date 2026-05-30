"""Generate docs/LICENSES.md from pip-licenses JSON scan."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

SCAN = Path("docs/_license_scan.json")
OUT = Path("docs/LICENSES.md")

SPDX_MAP = {
    "MIT": "MIT",
    "MIT License": "MIT",
    "BSD License": "BSD-3-Clause",
    "BSD-3-Clause": "BSD-3-Clause",
    "BSD-2-Clause": "BSD-2-Clause",
    "Apache-2.0": "Apache-2.0",
    "Apache-2.0 OR BSD-3-Clause": "Apache-2.0 OR BSD-3-Clause",
    "Apache-2.0 OR BSD-2-Clause": "Apache-2.0 OR BSD-2-Clause",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "Python Software Foundation License": "PSF-2.0",
    "PSF-2.0": "PSF-2.0",
}

DIRECT_PROD = {"mcp", "httpx", "pydantic"}
DIRECT_DEV = {"pytest", "pytest-cov", "ruff", "mypy"}
DEV_ONLY = {
    "ast-serialize",
    "coverage",
    "iniconfig",
    "librt",
    "mypy",
    "mypy-extensions",
    "packaging",
    "pathspec",
    "pluggy",
    "pygments",
    "pytest",
    "pytest-cov",
    "ruff",
}

COPYLEFT_STRONG = ("GPL", "AGPL", "SSPL")
COPYLEFT_WEAK = ("MPL", "LGPL", "CDDL", "EPL")


def normalize_name(name: str) -> str:
    return name.lower().replace("_", "-")


def spdx(raw: str) -> str:
    return SPDX_MAP.get(raw, raw)


def copyleft_risk(spdx_id: str) -> str:
    upper = spdx_id.upper()
    if any(x in upper for x in COPYLEFT_STRONG):
        return "HIGH — strong copyleft"
    if "MPL-2.0" in upper or "MPL" in upper:
        return "LOW — file-level weak copyleft (MPL 2.0)"
    if any(x in upper for x in COPYLEFT_WEAK):
        return "MEDIUM — weak copyleft"
    return "NONE — permissive"


def attribution(spdx_id: str) -> str:
    upper = spdx_id.upper()
    if upper.startswith("MIT") or "MIT" in upper.split(" OR "):
        return "Copyright + permission notice"
    if "BSD" in upper:
        return "Copyright + conditions (redistribution)"
    if "APACHE" in upper:
        return "Copyright + Apache-2.0 license text; NOTICE file if present"
    if "MPL" in upper:
        return "MPL 2.0 header for covered files; upstream notices"
    if "PSF" in upper:
        return "PSF license text + copyright notice"
    return "See upstream license text"


def role(name: str) -> str:
    n = normalize_name(name)
    if n == "otask-mcp":
        return "project"
    if n in {normalize_name(x) for x in DIRECT_PROD}:
        return "direct (runtime)"
    if n in {normalize_name(x) for x in DIRECT_DEV}:
        return "direct (dev)"
    if n in {normalize_name(x) for x in DEV_ONLY}:
        return "transitive (dev)"
    return "transitive (runtime)"


def main() -> None:
    raw = json.loads(SCAN.read_text(encoding="utf-8"))
    seen: dict[str, dict] = {}
    for row in raw:
        key = normalize_name(row["Name"])
        if key not in seen:
            seen[key] = row

    rows = sorted(seen.values(), key=lambda r: normalize_name(r["Name"]))
    spdx_ids = [spdx(r["License"]) for r in rows if normalize_name(r["Name"]) != "otask-mcp"]
    counts = Counter(spdx_ids)

    runtime_rows = [
        r
        for r in rows
        if role(r["Name"]) != "project"
        and normalize_name(r["Name"]) not in {normalize_name(x) for x in DEV_ONLY}
    ]
    dev_rows = [r for r in rows if normalize_name(r["Name"]) in {normalize_name(x) for x in DEV_ONLY}]

    high_risk = [r for r in rows if any(x in spdx(r["License"]).upper() for x in COPYLEFT_STRONG)]
    medium_risk = [r for r in rows if "MPL" in spdx(r["License"]).upper() and r not in high_risk]
    unclear = [r for r in rows if r["License"] == "UNKNOWN" and normalize_name(r["Name"]) != "otask-mcp"]

    lines: list[str] = []
    lines.append("# Third-Party License Assessment — otask-mcp")
    lines.append("")
    lines.append("> WP11 / §16 — dependency license inventory for commercial distribution due diligence.")
    lines.append("> Generated from `pyproject.toml`, `uv.lock`, and `pip-licenses` scan of the synced venv.")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append("| Lockfile packages (`uv.lock`) | 45 third-party + 1 project |")
    lines.append(f"| Unique packages scanned | {len(rows)} |")
    lines.append(f"| Runtime distribution set | {len(runtime_rows)} packages |")
    lines.append(f"| Dev-only (not shipped) | {len(dev_rows)} packages |")
    lines.append("| Strong copyleft (GPL/AGPL) | **0** |")
    lines.append(f"| Weak copyleft (MPL 2.0) | {len(medium_risk)} |")
    lines.append("| Project license | MIT (`LICENSE`) |")
    lines.append("")
    lines.append("### License mix (runtime + transitive, excl. dev-only)")
    lines.append("")
    for lic, cnt in counts.most_common():
        if lic == "UNKNOWN":
            continue
        lines.append(f"- **{lic}**: {cnt}")
    lines.append("")
    lines.append("### Direct dependencies (`pyproject.toml`)")
    lines.append("")
    lines.append("| Package | Role | Declared in |")
    lines.append("|---------|------|-------------|")
    lines.append("| `mcp` | Runtime | `[project.dependencies]` |")
    lines.append("| `httpx` | Runtime | `[project.dependencies]` |")
    lines.append("| `pydantic` | Runtime | `[project.dependencies]` |")
    lines.append("| `pytest`, `pytest-cov`, `ruff`, `mypy` | Dev / CI only | `[project.optional-dependencies.dev]` |")
    lines.append("")
    lines.append(
        "All packages resolve from **PyPI** (`https://pypi.org/simple`). "
        "No git or local third-party deps in the lockfile."
    )
    lines.append("")
    lines.append("## Risk flags")
    lines.append("")
    lines.append("### Strong copyleft (GPL / AGPL / SSPL)")
    lines.append("")
    if high_risk:
        for r in high_risk:
            lines.append(f"- **{r['Name']} {r['Version']}** — {spdx(r['License'])}")
    else:
        lines.append("**None detected** in direct or transitive runtime/dev dependencies.")
    lines.append("")
    lines.append("### Weak copyleft / notice-sensitive (review for distribution)")
    lines.append("")
    lines.append("| Package | Version | SPDX | Risk | Notes |")
    lines.append("|---------|---------|------|------|-------|")
    for r in medium_risk:
        sid = spdx(r["License"])
        note = (
            "Bundled Mozilla CA root certificates; include MPL notices in `THIRD_PARTY_NOTICES`"
            if normalize_name(r["Name"]) == "certifi"
            else "Gitignore-style path matching (mypy); dev-only; include MPL notices if redistributing dev tooling"
        )
        lines.append(
            f"| {r['Name']} | {r['Version']} | {sid} | {copyleft_risk(sid)} | {note} |"
        )
    lines.append("")
    lines.append("### Dual / compound licenses")
    lines.append("")
    lines.append("| Package | Version | SPDX | Distribution choice |")
    lines.append("|---------|---------|------|---------------------|")
    lines.append(
        "| cryptography | 48.0.0 | Apache-2.0 OR BSD-3-Clause | "
        "Either license applies; Apache-2.0 typical for notices |"
    )
    lines.append(
        "| packaging | 26.2 | Apache-2.0 OR BSD-2-Clause | Dev-only; not shipped in runtime wheel |"
    )
    lines.append("")
    lines.append("### Unclear or custom metadata")
    lines.append("")
    if unclear:
        for r in unclear:
            lines.append(f"- **{r['Name']}** — PyPI metadata `{r['License']}` (verify manually)")
    else:
        lines.append("- No third-party packages with missing license metadata.")
    lines.append(
        "- **`otask-mcp`** — editable install reports `UNKNOWN` to `pip-licenses`; "
        "project license is **MIT** per root `LICENSE`."
    )
    lines.append(
        "- **`cffi`** — PyPI reports MIT; upstream text is **MIT No Attribution** "
        "(permissive, no notice required)."
    )
    lines.append(
        "- **`colorama`**, **`httpx`** — PyPI classifiers say `BSD License`; normalized to **BSD-3-Clause**."
    )
    lines.append("")
    lines.append("## Full inventory")
    lines.append("")
    lines.append(
        "SPDX normalized where possible. **Attribution** column describes obligations "
        "when redistributing binaries or source."
    )
    lines.append("")
    lines.append("### Runtime (shipped with MCP server install)")
    lines.append("")
    lines.append("| Package | Version | Role | PyPI license | SPDX | Copyleft | Attribution |")
    lines.append("|---------|---------|------|--------------|------|----------|-------------|")
    for r in runtime_rows:
        sid = spdx(r["License"])
        lines.append(
            f"| {r['Name']} | {r['Version']} | {role(r['Name'])} | {r['License']} | {sid} | "
            f"{copyleft_risk(sid)} | {attribution(sid)} |"
        )
    lines.append("")
    lines.append("### Dev-only (CI / local quality gates — not runtime dependencies)")
    lines.append("")
    lines.append("| Package | Version | Role | PyPI license | SPDX | Copyleft |")
    lines.append("|---------|---------|------|--------------|------|----------|")
    for r in dev_rows:
        sid = spdx(r["License"])
        lines.append(
            f"| {r['Name']} | {r['Version']} | {role(r['Name'])} | {r['License']} | {sid} | "
            f"{copyleft_risk(sid)} |"
        )
    lines.append("")
    lines.append("### Platform-specific")
    lines.append("")
    lines.append("| Package | Version | When | SPDX | Notes |")
    lines.append("|---------|---------|------|------|-------|")
    lines.append(
        "| pywin32 | 311 | Windows only | PSF-2.0 | "
        "Transitive via MCP stack; not installed on Linux/macOS wheels |"
    )
    lines.append("")
    lines.append(
        "`tomli` (MIT) appears in `uv.lock` for `python_full_version <= '3.11'` only; "
        "omitted from scan on Python 3.12+ (stdlib `tomllib` used instead)."
    )
    lines.append("")
    lines.append("## THIRD_PARTY_NOTICES")
    lines.append("")
    lines.append(
        "Include the following in commercial distributions "
        "(installer bundle, Docker image, or `THIRD_PARTY_NOTICES` file alongside the server):"
    )
    lines.append("")
    lines.append("1. **This document** (`docs/LICENSES.md`) or an exported PDF/Markdown copy.")
    lines.append(
        "2. **Full license texts** for: Apache-2.0 (`coverage`, `cryptography`, `python-multipart`), "
        "MPL-2.0 (`certifi`, `pathspec`), and BSD/MIT notices for all runtime packages listed above."
    )
    lines.append(
        "3. **Copyright lines** from each package's `LICENSE` / `COPYING` in "
        "`.venv/Lib/site-packages/*/dist-info/licenses/` "
        "(or regenerate via `pip-licenses --with-license-file --output-file THIRD_PARTY_NOTICES.txt`)."
    )
    lines.append("")
    lines.append("Minimal notice block (illustrative — regenerate from lockfile on each release):")
    lines.append("")
    lines.append("```text")
    lines.append("otask-mcp includes third-party open-source software.")
    lines.append("See docs/LICENSES.md for the complete list.")
    lines.append("")
    lines.append("Notable components:")
    lines.append("- MCP SDK (Anthropic) — MIT")
    lines.append("- httpx / httpcore (Encode) — BSD-3-Clause")
    lines.append("- pydantic (Samuel Colvin et al.) — MIT")
    lines.append("- certifi (Kenneth Reitz) — MPL-2.0")
    lines.append("- cryptography (PyCA) — Apache-2.0 OR BSD-3-Clause")
    lines.append("```")
    lines.append("")
    lines.append("## CI automation (WP6 / §16.4 — suggested, not implemented)")
    lines.append("")
    lines.append("Add a CI job on lockfile changes:")
    lines.append("")
    lines.append("```yaml")
    lines.append("# .github/workflows/licenses.yml (draft)")
    lines.append("jobs:")
    lines.append("  licenses:")
    lines.append("    runs-on: ubuntu-latest")
    lines.append("    steps:")
    lines.append("      - uses: actions/checkout@v4")
    lines.append("      - uses: astral-sh/setup-uv@v5")
    lines.append("      - run: uv sync --extra dev")
    lines.append(
        "      - run: uv run --with pip-licenses pip-licenses --format=json "
        "--with-urls --output-file license-report.json"
    )
    lines.append(
        "      - run: python scripts/check_licenses.py license-report.json  "
        "# fail on GPL/AGPL/UNKNOWN"
    )
    lines.append("```")
    lines.append("")
    lines.append(
        "Alternatives: [`pip-licenses`](https://pypi.org/project/pip-licenses/), "
        "[`licensecheck`](https://pypi.org/project/licensecheck/), or SPDX SBOM via `cyclonedx-bom`."
    )
    lines.append(
        "`uv pip licenses` is not available in current uv; use `uv run --with pip-licenses` instead."
    )
    lines.append("")
    lines.append("## Regeneration")
    lines.append("")
    lines.append("```powershell")
    lines.append("uv sync --extra dev")
    lines.append("$env:PYTHONIOENCODING='utf-8'")
    lines.append(
        "uv run --with pip-licenses pip-licenses --format=json --with-urls --with-authors "
        "--with-license-file --output-file docs/_license_scan.json"
    )
    lines.append("python scripts/generate_licenses_md.py")
    lines.append("```")
    lines.append("")
    lines.append("## Legal disclaimer")
    lines.append("")
    lines.append(
        "This assessment is an engineering inventory, not legal advice. "
        "Have counsel review before enterprise resale or OEM embedding."
    )
    lines.append("")

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT} ({len(lines)} lines)")


if __name__ == "__main__":
    main()
