"""Tests for ReadCache — TTL-based in-memory cache for read endpoints."""

from __future__ import annotations

import asyncio

from otask_mcp.utils.read_cache import (
    ReadCache,
    _make_cache_key,
    get_read_cache,
    reset_read_cache,
)


class TestReadCacheUnit:
    """Unit tests for the ReadCache class."""

    async def test_cache_hit(self) -> None:
        cache = ReadCache(ttl=30.0)
        await cache.set("key1", {"data": "value1"})
        result = await cache.get("key1")
        assert result is not None
        value, age = result
        assert value == {"data": "value1"}
        assert age >= 0

    async def test_cache_miss(self) -> None:
        cache = ReadCache(ttl=30.0)
        result = await cache.get("nonexistent")
        assert result is None

    async def test_cache_expiry(self) -> None:
        cache = ReadCache(ttl=0.1)  # 100ms TTL
        await cache.set("key1", {"data": "value1"})
        await asyncio.sleep(0.15)
        result = await cache.get("key1")
        assert result is None

    async def test_cache_not_expired(self) -> None:
        cache = ReadCache(ttl=5.0)  # 5s TTL
        await cache.set("key1", {"data": "value1"})
        result = await cache.get("key1")
        assert result is not None

    async def test_cache_invalidate_pattern(self) -> None:
        cache = ReadCache(ttl=30.0)
        await cache.set("otask_projects_list:slug1:hash1", {"data": "p1"})
        await cache.set("otask_members_list:slug1:hash2", {"data": "m1"})
        await cache.set("otask_crm_funnels_list:slug1:hash3", {"data": "f1"})

        count = await cache.invalidate("otask_projects_list")
        assert count == 1

        assert await cache.get("otask_projects_list:slug1:hash1") is None
        assert await cache.get("otask_members_list:slug1:hash2") is not None
        assert await cache.get("otask_crm_funnels_list:slug1:hash3") is not None

    async def test_cache_invalidate_all(self) -> None:
        cache = ReadCache(ttl=30.0)
        await cache.set("key1", {"data": "v1"})
        await cache.set("key2", {"data": "v2"})
        await cache.set("key3", {"data": "v3"})

        count = await cache.invalidate()
        assert count == 3
        assert await cache.size() == 0

    async def test_cache_lru_eviction(self) -> None:
        cache = ReadCache(ttl=30.0, max_entries=3)
        await cache.set("key1", {"data": "v1"})
        await cache.set("key2", {"data": "v2"})
        await cache.set("key3", {"data": "v3"})

        # Access key1 to make it most recently used
        await cache.get("key1")

        # Add key4 — should evict key2 (oldest)
        await cache.set("key4", {"data": "v4"})

        assert await cache.get("key1") is not None
        assert await cache.get("key2") is None  # evicted
        assert await cache.get("key3") is not None
        assert await cache.get("key4") is not None

    async def test_cache_size(self) -> None:
        cache = ReadCache(ttl=30.0)
        assert await cache.size() == 0
        await cache.set("key1", {"data": "v1"})
        assert await cache.size() == 1
        await cache.set("key2", {"data": "v2"})
        assert await cache.size() == 2

    async def test_cache_key_deterministic(self) -> None:
        key1 = _make_cache_key("otask_projects_list", "ws-1", {"page": 1, "limit": 10})
        key2 = _make_cache_key("otask_projects_list", "ws-1", {"limit": 10, "page": 1})
        assert key1 == key2  # sorted params should produce same key

    async def test_cache_key_different(self) -> None:
        key1 = _make_cache_key("otask_projects_list", "ws-1", {"page": 1})
        key2 = _make_cache_key("otask_projects_list", "ws-1", {"page": 2})
        assert key1 != key2

    async def test_cache_ttl_override(self) -> None:
        cache = ReadCache(ttl=30.0)
        await cache.set("key1", {"data": "v1"}, ttl_override=0.05)
        await asyncio.sleep(0.1)
        result = await cache.get("key1")
        assert result is None

    async def test_cache_clear_alias(self) -> None:
        cache = ReadCache(ttl=30.0)
        await cache.set("key1", {"data": "v1"})
        await cache.clear()
        assert await cache.size() == 0


class TestReadCacheSingleton:
    """Tests for the global singleton cache."""

    def setup_method(self) -> None:
        reset_read_cache()

    async def test_singleton_creation(self) -> None:
        cache = get_read_cache()
        assert cache is not None
        cache2 = get_read_cache()
        assert cache is cache2  # same instance

    async def test_singleton_basic_ops(self) -> None:
        cache = get_read_cache()
        await cache.set("test_key", {"data": "test"})
        result = await cache.get("test_key")
        assert result is not None
        value, _ = result
        assert value == {"data": "test"}


class TestCacheInvalidationAfterCreateDelete:
    """Verify cache invalidation on domain mutations."""

    def setup_method(self) -> None:
        reset_read_cache()

    async def test_invalidate_after_project_create(self) -> None:
        cache = get_read_cache()
        await cache.set("otask_projects_list:ws:hash1", {"data": "p1"})
        await cache.set("otask_members_list:ws:hash2", {"data": "m1"})

        # Simulate invalidation that would happen after project create
        from otask_mcp.server_core import _invalidate_cache_for_domain

        count = await _invalidate_cache_for_domain("project")
        assert count == 1

        assert await cache.get("otask_projects_list:ws:hash1") is None
        assert await cache.get("otask_members_list:ws:hash2") is not None

    async def test_invalidate_after_member_create(self) -> None:
        cache = get_read_cache()
        await cache.set("otask_members_list:ws:hash1", {"data": "m1"})
        await cache.set("otask_projects_list:ws:hash2", {"data": "p1"})

        from otask_mcp.server_core import _invalidate_cache_for_domain

        count = await _invalidate_cache_for_domain("member")
        assert count == 1

        assert await cache.get("otask_members_list:ws:hash1") is None
        assert await cache.get("otask_projects_list:ws:hash2") is not None
