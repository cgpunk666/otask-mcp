"""Shared pytest fixtures and constants."""

from __future__ import annotations

pytest_plugins = ["tests.conftest_tools"]

collect_ignore = ["test_meta_integration.py"]

# Valid workspace UUIDs used across unit tests (replaces legacy "main"/"other" slugs).
TEST_WS_SLUG = "00000000-0000-0000-0000-000000000001"
TEST_WS_SLUG_ALT = "00000000-0000-0000-0000-000000000002"
TEST_WS_SLUG_CUSTOM = "00000000-0000-0000-0000-000000000003"
TEST_WS_SLUG_OTHER = "00000000-0000-0000-0000-000000000004"
