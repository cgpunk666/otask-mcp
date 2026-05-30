# Third-Party License Assessment — otask-mcp

> WP11 / §16 — dependency license inventory for commercial distribution due diligence.
> Generated from `pyproject.toml`, `uv.lock`, and `pip-licenses` scan of the synced venv.

## Summary

| Metric | Value |
|--------|-------|
| Lockfile packages (`uv.lock`) | 45 third-party + 1 project |
| Unique packages scanned | 45 |
| Runtime distribution set | 31 packages |
| Dev-only (not shipped) | 13 packages |
| Strong copyleft (GPL/AGPL) | **0** |
| Weak copyleft (MPL 2.0) | 2 |
| Project license | MIT (`LICENSE`) |

### License mix (runtime + transitive, excl. dev-only)

- **MIT**: 25
- **BSD-3-Clause**: 10
- **MPL-2.0**: 2
- **Apache-2.0**: 2
- **PSF-2.0**: 2
- **Apache-2.0 OR BSD-3-Clause**: 1
- **Apache-2.0 OR BSD-2-Clause**: 1
- **BSD-2-Clause**: 1

### Direct dependencies (`pyproject.toml`)

| Package | Role | Declared in |
|---------|------|-------------|
| `mcp` | Runtime | `[project.dependencies]` |
| `httpx` | Runtime | `[project.dependencies]` |
| `pydantic` | Runtime | `[project.dependencies]` |
| `pytest`, `pytest-cov`, `ruff`, `mypy` | Dev / CI only | `[project.optional-dependencies.dev]` |

All packages resolve from **PyPI** (`https://pypi.org/simple`). No git or local third-party deps in the lockfile.

## Risk flags

### Strong copyleft (GPL / AGPL / SSPL)

**None detected** in direct or transitive runtime/dev dependencies.

### Weak copyleft / notice-sensitive (review for distribution)

| Package | Version | SPDX | Risk | Notes |
|---------|---------|------|------|-------|
| certifi | 2026.5.20 | MPL-2.0 | LOW — file-level weak copyleft (MPL 2.0) | Bundled Mozilla CA root certificates; include MPL notices in `THIRD_PARTY_NOTICES` |
| pathspec | 1.1.1 | MPL-2.0 | LOW — file-level weak copyleft (MPL 2.0) | Gitignore-style path matching (mypy); dev-only; include MPL notices if redistributing dev tooling |

### Dual / compound licenses

| Package | Version | SPDX | Distribution choice |
|---------|---------|------|---------------------|
| cryptography | 48.0.0 | Apache-2.0 OR BSD-3-Clause | Either license applies; Apache-2.0 typical for notices |
| packaging | 26.2 | Apache-2.0 OR BSD-2-Clause | Dev-only; not shipped in runtime wheel |

### Unclear or custom metadata

- No third-party packages with missing license metadata.
- **`otask-mcp`** — editable install reports `UNKNOWN` to `pip-licenses`; project license is **MIT** per root `LICENSE`.
- **`cffi`** — PyPI reports MIT; upstream text is **MIT No Attribution** (permissive, no notice required).
- **`colorama`**, **`httpx`** — PyPI classifiers say `BSD License`; normalized to **BSD-3-Clause**.

## Full inventory

SPDX normalized where possible. **Attribution** column describes obligations when redistributing binaries or source.

### Runtime (shipped with MCP server install)

| Package | Version | Role | PyPI license | SPDX | Copyleft | Attribution |
|---------|---------|------|--------------|------|----------|-------------|
| annotated-types | 0.7.0 | transitive (runtime) | MIT License | MIT | NONE — permissive | Copyright + permission notice |
| anyio | 4.13.0 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| attrs | 26.1.0 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| certifi | 2026.5.20 | transitive (runtime) | Mozilla Public License 2.0 (MPL 2.0) | MPL-2.0 | LOW — file-level weak copyleft (MPL 2.0) | MPL 2.0 header for covered files; upstream notices |
| cffi | 2.0.0 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| click | 8.4.0 | transitive (runtime) | BSD-3-Clause | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| colorama | 0.4.6 | transitive (runtime) | BSD License | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| cryptography | 48.0.0 | transitive (runtime) | Apache-2.0 OR BSD-3-Clause | Apache-2.0 OR BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| h11 | 0.16.0 | transitive (runtime) | MIT License | MIT | NONE — permissive | Copyright + permission notice |
| httpcore | 1.0.9 | transitive (runtime) | BSD-3-Clause | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| httpx | 0.28.1 | direct (runtime) | BSD License | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| httpx-sse | 0.4.3 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| idna | 3.15 | transitive (runtime) | BSD-3-Clause | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| jsonschema | 4.26.0 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| jsonschema-specifications | 2025.9.1 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| mcp | 1.27.1 | direct (runtime) | MIT License | MIT | NONE — permissive | Copyright + permission notice |
| pycparser | 3.0 | transitive (runtime) | BSD-3-Clause | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| pydantic | 2.13.4 | direct (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| pydantic_core | 2.46.4 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| pydantic-settings | 2.14.1 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| PyJWT | 2.13.0 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| python-dotenv | 1.2.2 | transitive (runtime) | BSD-3-Clause | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| python-multipart | 0.0.29 | transitive (runtime) | Apache-2.0 | Apache-2.0 | NONE — permissive | Copyright + Apache-2.0 license text; NOTICE file if present |
| pywin32 | 311 | transitive (runtime) | Python Software Foundation License | PSF-2.0 | NONE — permissive | PSF license text + copyright notice |
| referencing | 0.37.0 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| rpds-py | 0.30.0 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| sse-starlette | 3.4.4 | transitive (runtime) | BSD-3-Clause | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| starlette | 1.0.0 | transitive (runtime) | BSD-3-Clause | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |
| typing_extensions | 4.15.0 | transitive (runtime) | PSF-2.0 | PSF-2.0 | NONE — permissive | PSF license text + copyright notice |
| typing-inspection | 0.4.2 | transitive (runtime) | MIT | MIT | NONE — permissive | Copyright + permission notice |
| uvicorn | 0.47.0 | transitive (runtime) | BSD-3-Clause | BSD-3-Clause | NONE — permissive | Copyright + conditions (redistribution) |

### Dev-only (CI / local quality gates — not runtime dependencies)

| Package | Version | Role | PyPI license | SPDX | Copyleft |
|---------|---------|------|--------------|------|----------|
| ast_serialize | 0.5.0 | transitive (dev) | MIT | MIT | NONE — permissive |
| coverage | 7.14.0 | transitive (dev) | Apache-2.0 | Apache-2.0 | NONE — permissive |
| iniconfig | 2.3.0 | transitive (dev) | MIT | MIT | NONE — permissive |
| librt | 0.11.0 | transitive (dev) | MIT | MIT | NONE — permissive |
| mypy | 2.1.0 | direct (dev) | MIT | MIT | NONE — permissive |
| mypy_extensions | 1.1.0 | transitive (dev) | MIT | MIT | NONE — permissive |
| packaging | 26.2 | transitive (dev) | Apache-2.0 OR BSD-2-Clause | Apache-2.0 OR BSD-2-Clause | NONE — permissive |
| pathspec | 1.1.1 | transitive (dev) | Mozilla Public License 2.0 (MPL 2.0) | MPL-2.0 | LOW — file-level weak copyleft (MPL 2.0) |
| pluggy | 1.6.0 | transitive (dev) | MIT License | MIT | NONE — permissive |
| Pygments | 2.20.0 | transitive (dev) | BSD-2-Clause | BSD-2-Clause | NONE — permissive |
| pytest | 9.0.3 | direct (dev) | MIT | MIT | NONE — permissive |
| pytest-cov | 7.1.0 | direct (dev) | MIT | MIT | NONE — permissive |
| ruff | 0.15.14 | direct (dev) | MIT | MIT | NONE — permissive |

### Platform-specific

| Package | Version | When | SPDX | Notes |
|---------|---------|------|------|-------|
| pywin32 | 311 | Windows only | PSF-2.0 | Transitive via MCP stack; not installed on Linux/macOS wheels |

`tomli` (MIT) appears in `uv.lock` for `python_full_version <= '3.11'` only; omitted from scan on Python 3.12+ (stdlib `tomllib` used instead).

## THIRD_PARTY_NOTICES

Include the following in commercial distributions (installer bundle, Docker image, or `THIRD_PARTY_NOTICES` file alongside the server):

1. **This document** (`docs/LICENSES.md`) or an exported PDF/Markdown copy.
2. **Full license texts** for: Apache-2.0 (`coverage`, `cryptography`, `python-multipart`), MPL-2.0 (`certifi`, `pathspec`), and BSD/MIT notices for all runtime packages listed above.
3. **Copyright lines** from each package's `LICENSE` / `COPYING` in `.venv/Lib/site-packages/*/dist-info/licenses/` (or regenerate via `pip-licenses --with-license-file --output-file THIRD_PARTY_NOTICES.txt`).

Minimal notice block (illustrative — regenerate from lockfile on each release):

```text
otask-mcp includes third-party open-source software.
See docs/LICENSES.md for the complete list.

Notable components:
- MCP SDK (Anthropic) — MIT
- httpx / httpcore (Encode) — BSD-3-Clause
- pydantic (Samuel Colvin et al.) — MIT
- certifi (Kenneth Reitz) — MPL-2.0
- cryptography (PyCA) — Apache-2.0 OR BSD-3-Clause
```

## CI automation (WP6 / §16.4 — suggested, not implemented)

Add a CI job on lockfile changes:

```yaml
# .github/workflows/licenses.yml (draft)
jobs:
  licenses:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv sync --extra dev
      - run: uv run --with pip-licenses pip-licenses --format=json --with-urls --output-file license-report.json
      - run: python scripts/check_licenses.py license-report.json  # fail on GPL/AGPL/UNKNOWN
```

Alternatives: [`pip-licenses`](https://pypi.org/project/pip-licenses/), [`licensecheck`](https://pypi.org/project/licensecheck/), or SPDX SBOM via `cyclonedx-bom`.
`uv pip licenses` is not available in current uv; use `uv run --with pip-licenses` instead.

## Regeneration

```powershell
uv sync --extra dev
$env:PYTHONIOENCODING='utf-8'
uv run --with pip-licenses pip-licenses --format=json --with-urls --with-authors --with-license-file --output-file docs/_license_scan.json
python scripts/generate_licenses_md.py
```

## Legal disclaimer

This assessment is an engineering inventory, not legal advice. Have counsel review before enterprise resale or OEM embedding.
