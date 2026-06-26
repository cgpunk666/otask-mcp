"""Client cache key isolation per bearer token."""

from __future__ import annotations

from otask_mcp.config import OtaskConfig
from otask_mcp.server import _client_cache_key, _get_client, _reset_shared_client


def test_client_cache_key_differs_by_api_token() -> None:
    base = OtaskConfig(api_token="token-a", base_url="https://api.test")
    other = OtaskConfig(api_token="token-b", base_url="https://api.test")
    assert _client_cache_key(base) != _client_cache_key(other)


def test_get_client_switches_when_token_changes() -> None:
    _reset_shared_client()
    first = _get_client(OtaskConfig(api_token="alpha", base_url="https://api.test"))
    second = _get_client(OtaskConfig(api_token="beta", base_url="https://api.test"))
    assert first is not second
    _reset_shared_client()
