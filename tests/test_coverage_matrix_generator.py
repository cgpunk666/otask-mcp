"""Unit tests for coverage matrix generator matching helpers."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate_coverage_matrix.py"


def _load_generator():
    spec = importlib.util.spec_from_file_location("generate_coverage_matrix", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_manual_mappings_cover_prior_unmapped_gaps() -> None:
    gen = _load_generator()
    keys = set(gen.MANUAL_MAPPINGS)
    assert ("GET", "/api/v1/ws/{ws_slug}/projects/all") in keys
    assert ("PUT", "/api/v1/ws/{ws_slug}/tasks/{task_slug}/files/get") in keys
    assert ("DELETE", "/api/v1/ws/{ws_slug}/articles/{article_slug}/delete") in keys


def test_path_param_canonicalization_role_slug() -> None:
    gen = _load_generator()
    a = gen._canonicalize_path("/api/v1/ws/{ws_slug}/roles/{roleSlug}/update")
    b = gen._canonicalize_path("/api/v1/ws/{ws_slug}/roles/{role_slug}/update")
    assert a == b


def test_match_endpoint_finds_panel_projects_for_catalog_all() -> None:
    gen = _load_generator()
    scanned = [
        ("GET", "/api/v1/ws/{ws_slug}/panel/projects", "otask_projects_list"),
    ]
    tools = gen._match_endpoint(
        "/api/v1/ws/{ws_slug}/projects/all",
        "GET",
        scanned,
    )
    assert "otask_projects_list" in tools


def test_intentionally_unmapped_includes_auth_and_account() -> None:
    gen = _load_generator()
    assert ("POST", "/api/v1/auth/login") in gen.INTENTIONALLY_UNMAPPED
    assert ("DELETE", "/api/v1/remove-account") in gen.INTENTIONALLY_UNMAPPED
