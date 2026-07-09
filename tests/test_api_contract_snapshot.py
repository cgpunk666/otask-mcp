"""Tests for the deterministic API contract snapshot (scripts/snapshot_api_contract.py).

Test scoping
------------
- All tests are offline — no live API calls, no credentials, no network.
- The committed ``docs/contracts/api-catalog-v1.json`` is read but never mutated.
- Deliberate-mismatch tests use a *temporary* snapshot (temp directory) and never
  alter the committed file.
- Determinism is asserted by calling ``_build_snapshot()`` twice and comparing.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# Module under test — imported as a plain module (not a script)
import scripts.snapshot_api_contract as snap  # type: ignore[import-untyped]

SNAPSHOT_PATH = ROOT / "docs" / "contracts" / "api-catalog-v1.json"


# ═══════════════════════════════════════════════════════════════════════════════
# Determinism
# ═══════════════════════════════════════════════════════════════════════════════


class TestDeterminism:
    """Two calls to ``_build_snapshot()`` must produce identical output."""

    def test_deterministic_output(self) -> None:
        """Same content on consecutive invocations."""
        a = json.dumps(snap._build_snapshot(), indent=2, sort_keys=True)
        b = json.dumps(snap._build_snapshot(), indent=2, sort_keys=True)
        assert a == b

    def test_no_timestamps(self) -> None:
        """Committed snapshot must not contain any temporal metadata fields."""
        snapshot = snap._build_snapshot()
        raw = json.dumps(snapshot)
        assert "timestamp" not in raw, "Found 'timestamp' in snapshot"
        assert "datetime" not in raw, "Found 'datetime' in snapshot"
        assert '"generated_at"' not in raw, "Found 'generated_at' in snapshot"
        assert '"created_at"' not in raw, "Found 'created_at' in snapshot"

    def test_sorted_catalog_endpoints(self) -> None:
        """Catalog endpoints are sorted by (method, path)."""
        snapshot = snap._build_snapshot()
        entries = snapshot["catalog_endpoints"]
        keys = [(e["method"], e["path"]) for e in entries]
        assert keys == sorted(keys), "catalog_endpoints not sorted"

    def test_sorted_tool_map_entries(self) -> None:
        """Tool-map entries are sorted by tool name."""
        snapshot = snap._build_snapshot()
        entries = snapshot["tool_map_entries"]
        names = [e["tool"] for e in entries]
        assert names == sorted(names), "tool_map_entries not sorted"


# ═══════════════════════════════════════════════════════════════════════════════
# Counts & Known Fields
# ═══════════════════════════════════════════════════════════════════════════════


class TestCountsAndFields:
    """Assert expected shapes, counts, and well-known entries."""

    def test_snapshot_structure(self) -> None:
        """Top-level keys are present and typed correctly."""
        snapshot = snap._build_snapshot()
        assert isinstance(snapshot["version"], str)
        assert isinstance(snapshot["schema"], str)
        assert isinstance(snapshot["counts"], dict)
        assert isinstance(snapshot["catalog_endpoints"], list)
        assert isinstance(snapshot["tool_map_entries"], list)
        assert isinstance(snapshot["cross_references"], list)
        assert isinstance(snapshot["unmapped_catalog_endpoints"], list)
        assert isinstance(snapshot["unmatched_tool_map_entries"], list)

    def test_version_is_1(self) -> None:
        """Snapshot version should be '1' (v1)."""
        assert snap._build_snapshot()["version"] == "1"

    def test_known_counts(self) -> None:
        """Sanity-check known endpoint/tool counts."""
        snapshot = snap._build_snapshot()
        c = snapshot["counts"]
        assert c["catalog_endpoints"] >= 200, "Expected ≥200 catalog endpoints"
        assert c["tool_map_entries"] >= 150, "Expected ≥150 tool-map entries"
        assert c["catalog_with_tool_match"] > 100, "Expected >100 cross-references"
        # Some are expected: auth, account, onboarding (out of scope)
        assert c["catalog_unmapped"] > 0, "Expected some unmapped catalog endpoints"

    def test_known_tool_entries(self) -> None:
        """Well-known tools appear in tool_map_entries."""
        snapshot = snap._build_snapshot()
        tool_names = {e["tool"] for e in snapshot["tool_map_entries"]}
        for expected in ("otask_health", "otask_task_get", "otask_projects_list"):
            assert expected in tool_names, f"Missing expected tool: {expected}"

    def test_known_catalog_endpoints(self) -> None:
        """Well-known catalog endpoints appear in catalog_endpoints."""
        snapshot = snap._build_snapshot()
        paths = {(e["method"], e["path"]) for e in snapshot["catalog_endpoints"]}
        assert ("POST", "/api/v1/ws/{ws_slug}/tasks/create") in paths
        assert ("GET", "/api/v1/ws/{ws_slug}/projects/{project_slug}/summary") in paths
        assert ("POST", "/api/v1/ws/{ws_slug}/projects/create") in paths

    def test_cross_reference_each_has_tool_or_empty(self) -> None:
        """Every cross-reference entry has a 'matched_tools' list (possibly empty)."""
        snapshot = snap._build_snapshot()
        for ref in snapshot["cross_references"]:
            assert "matched_tools" in ref
            assert isinstance(ref["matched_tools"], list)

    def test_cross_reference_minimal_keys(self) -> None:
        """Cross-reference entries contain the expected keys."""
        snapshot = snap._build_snapshot()
        for ref in snapshot["cross_references"]:
            assert "method" in ref
            assert "path" in ref
            assert "title" in ref
            assert "section" in ref

    def test_unmapped_matches_count(self) -> None:
        """unmapped_catalog_endpoints count == catalog_unmapped."""
        snapshot = snap._build_snapshot()
        assert len(snapshot["unmapped_catalog_endpoints"]) == snapshot["counts"]["catalog_unmapped"]

    def test_unmatched_matches_count(self) -> None:
        """unmatched_tool_map_entries count == tool_map_unmatched_in_catalog."""
        snapshot = snap._build_snapshot()
        assert len(snapshot["unmatched_tool_map_entries"]) == snapshot["counts"]["tool_map_unmatched_in_catalog"]


# ═══════════════════════════════════════════════════════════════════════════════
# Normalise path utility
# ═══════════════════════════════════════════════════════════════════════════════


class TestNormalisePath:
    """Verify the path-normalisation logic used for cross-referencing."""

    def test_basic_placeholder(self) -> None:
        assert snap._normalise_path("/api/v1/ws/{ws_slug}/tasks") == "/api/v1/ws/{?}/tasks"

    def test_multiple_placeholders(self) -> None:
        result = snap._normalise_path("/api/v1/ws/{ws_slug}/tasks/{task_slug}")
        assert result == "/api/v1/ws/{?}/tasks/{?}"

    def test_no_placeholders(self) -> None:
        assert snap._normalise_path("/api/v1/health") == "/api/v1/health"

    def test_mixed_path(self) -> None:
        result = snap._normalise_path("/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}")
        assert result == "/api/v1/ws/{?}/projects/{?}/boards/{?}"


# ═══════════════════════════════════════════════════════════════════════════════
# Snapshot generation & --check
# ═══════════════════════════════════════════════════════════════════════════════


class TestGenerateAndCheck:
    """Test the write-to-disk and --check modes via the main entry point.

    These tests use the script's ``main()`` function with overridden
    ``sys.argv`` to simulate CLI invocation.  They never mutate the
    committed snapshot file.
    """

    def test_generate_writes_file(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """``generate`` mode writes the snapshot to disk."""
        with tempfile.TemporaryDirectory() as tmp:
            alt_path = Path(tmp) / "api-catalog-v1.json"
            monkeypatch.setattr(snap, "SNAPSHOT_PATH", alt_path)

            exit_code = snap._generate()
            assert exit_code == 0
            assert alt_path.is_file(), "Snapshot was not written"

            data = json.loads(alt_path.read_text(encoding="utf-8"))
            assert data["version"] == "1"
            assert data["counts"]["catalog_endpoints"] > 0
            assert data["counts"]["tool_map_entries"] > 0

    def test_main_writes_explicit_output(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The CLI can generate an artifact without mutating the baseline."""
        with tempfile.TemporaryDirectory() as tmp:
            output_path = Path(tmp) / "artifact.json"
            monkeypatch.setattr(
                sys,
                "argv",
                ["snapshot_api_contract.py", "--output", str(output_path)],
            )

            assert snap.main() == 0
            assert output_path.is_file()
            assert SNAPSHOT_PATH.is_file()

    def test_check_passes_on_matching_snapshot(self) -> None:
        """``--check`` returns 0 when the committed snapshot matches."""
        exit_code = snap._check()
        assert exit_code == 0, "_check() returned nonzero — snapshot may be stale"

    def test_check_detects_mismatch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """``--check`` returns 1 and detects drift when snapshot differs.

        Uses a temp directory and writes a deliberately different snapshot,
        then points the module at that path and runs _check().
        """
        with tempfile.TemporaryDirectory() as tmp:
            # Write a deliberately wrong snapshot (different version)
            wrong = {
                "version": "9",
                "schema": snap.SNAPSHOT_SCHEMA,
                "counts": {},
                "catalog_endpoints": [],
                "tool_map_entries": [],
                "cross_references": [],
                "unmapped_catalog_endpoints": [],
                "unmatched_tool_map_entries": [],
            }
            alt_path = Path(tmp) / "api-catalog-v1.json"
            alt_path.write_text(
                json.dumps(wrong, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            monkeypatch.setattr(snap, "SNAPSHOT_PATH", alt_path)

            exit_code = snap._check()
            assert exit_code == 1, "_check() should return 1 on mismatch"

    def test_check_fails_on_missing_snapshot(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """``--check`` returns 1 when the snapshot file does not exist."""
        with tempfile.TemporaryDirectory() as tmp:
            alt_path = Path(tmp) / "does-not-exist.json"
            monkeypatch.setattr(snap, "SNAPSHOT_PATH", alt_path)

            exit_code = snap._check()
            assert exit_code == 1


# ═══════════════════════════════════════════════════════════════════════════════
# Cross-reference integrity
# ═══════════════════════════════════════════════════════════════════════════════


class TestCrossReferenceIntegrity:
    """Verify that cross-references are internally consistent."""

    def test_cross_reference_tools_exist_in_map(self) -> None:
        """Every tool name in cross_references.matched_tools exists in tool_map_entries."""
        snapshot = snap._build_snapshot()
        tool_names = {e["tool"] for e in snapshot["tool_map_entries"]}
        for ref in snapshot["cross_references"]:
            for tool_name in ref["matched_tools"]:
                assert tool_name in tool_names, (
                    f"Cross-reference tool '{tool_name}' not in tool_map_entries"
                )

    def test_cross_reference_paths_exist_in_catalog(self) -> None:
        """Every path in cross_references exists in catalog_endpoints."""
        snapshot = snap._build_snapshot()
        catalog_keys = {(e["method"], e["path"]) for e in snapshot["catalog_endpoints"]}
        for ref in snapshot["cross_references"]:
            assert (ref["method"], ref["path"]) in catalog_keys, (
                f"Cross-reference path '{ref['method']} {ref['path']}' not in catalog_endpoints"
            )

    def test_unmapped_are_subset_of_cross_references(self) -> None:
        """Every entry in unmapped_catalog_endpoints comes from cross_references where matched_tools is empty."""
        snapshot = snap._build_snapshot()
        unmapped_set = {(e["method"], e["path"]) for e in snapshot["unmapped_catalog_endpoints"]}
        for ref in snapshot["cross_references"]:
            ref_key = (ref["method"], ref["path"])
            if not ref["matched_tools"]:
                assert ref_key in unmapped_set, f"Unmapped ref {ref_key} missing from unmapped list"
            else:
                assert ref_key not in unmapped_set, f"Mapped ref {ref_key} should not be in unmapped list"


# ═══════════════════════════════════════════════════════════════════════════════
# Module-level helper: load tool map directly
# ═══════════════════════════════════════════════════════════════════════════════


def test_tool_map_has_all_local_methods() -> None:
    """The LOCAL method entries in the tool map are correctly recorded."""
    tool_map = snap._load_tool_map()
    local_entries = {k: v for k, v in tool_map.items() if v[0] == "LOCAL"}
    assert "otask_cache_invalidate" in local_entries
    assert "otask_workspace_cleanup" in local_entries
    assert local_entries["otask_cache_invalidate"][0] == "LOCAL"


def test_normalise_path_roundtrip() -> None:
    """Catalog paths with placeholders normalise to the same key as tool map paths."""
    catalog_path = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
    tool_map_path = "/api/v1/ws/{ws_slug}/tasks/{task_slug}/update"
    assert snap._normalise_path(catalog_path) == snap._normalise_path(tool_map_path)

    catalog_path2 = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
    tool_map_path2 = "/api/v1/ws/{ws_slug}/projects/{project_slug}/boards/{board_slug}"
    assert snap._normalise_path(catalog_path2) == snap._normalise_path(tool_map_path2)
