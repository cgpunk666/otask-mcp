"""TTL-based in-memory read cache for frequently-accessed list endpoints.

Used to reduce latency for agent workflows that call projects_list, members_list,
crm_funnels_list, and teams_list on nearly every interaction.

Cache TTL is configurable via the ``OTASK_CACHE_TTL`` environment variable
 (integer seconds, range 30-600, default 120).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from collections import OrderedDict
from typing import Any

# ── Cache TTL from environment ──────────────────────────────────────────────
_CACHE_TTL_DEFAULT = 120.0
_CACHE_TTL_MIN = 30.0
_CACHE_TTL_MAX = 600.0


def _resolve_cache_ttl() -> float:
    """Read OTASK_CACHE_TTL env var, clamped to [30, 600], default 120."""
    raw = os.getenv("OTASK_CACHE_TTL")
    if raw is None:
        return _CACHE_TTL_DEFAULT
    try:
        val = float(raw)
    except (ValueError, TypeError):
        return _CACHE_TTL_DEFAULT
    if val < _CACHE_TTL_MIN:
        return _CACHE_TTL_MIN
    if val > _CACHE_TTL_MAX:
        return _CACHE_TTL_MAX
    return val


def _make_cache_key(tool_name: str, ws_slug: str, params: dict[str, Any] | None = None) -> str:
    """Build a deterministic cache key from tool name + workspace + sorted params."""
    sorted_params = dict(sorted((params or {}).items()))
    params_json = json.dumps(sorted_params, sort_keys=True, default=str)
    digest = hashlib.sha256(params_json.encode()).hexdigest()[:16]
    return f"{tool_name}:{ws_slug}:{digest}"


class ReadCache:
    """Thread-safe, TTL-based in-memory cache with LRU eviction.

    Default TTL is 120 seconds. Max entries is 200.
    """

    def __init__(self, ttl: float = 120.0, max_entries: int = 200) -> None:
        self._ttl = ttl
        self._max_entries = max_entries
        self._store: OrderedDict[str, tuple[float, Any, float]] = OrderedDict()
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> tuple[Any, float] | None:
        """Return (value, age_seconds) if cached and not expired, else None."""
        async with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            stored_at, value, entry_ttl = entry
            age = time.monotonic() - stored_at
            if age > entry_ttl:
                del self._store[key]
                return None
            # Move to end for LRU
            self._store.move_to_end(key)
            return value, age

    async def set(self, key: str, value: Any, ttl_override: float | None = None) -> None:
        """Store a value with optional per-entry TTL override."""
        effective_ttl = ttl_override if ttl_override is not None else self._ttl
        async with self._lock:
            if key in self._store:
                del self._store[key]
            elif len(self._store) >= self._max_entries:
                self._store.popitem(last=False)  # LRU eviction
            self._store[key] = (time.monotonic(), value, effective_ttl)

    async def invalidate(self, pattern: str | None = None) -> int:
        """Remove entries matching *pattern* (substring match). Clears all if None."""
        async with self._lock:
            if pattern is None:
                count = len(self._store)
                self._store.clear()
                return count
            keys_to_remove = [k for k in self._store if pattern in k]
            for k in keys_to_remove:
                del self._store[k]
            return len(keys_to_remove)

    async def size(self) -> int:
        """Return current number of cached entries."""
        async with self._lock:
            return len(self._store)

    async def clear(self) -> None:
        """Alias for invalidate(None)."""
        await self.invalidate()


# Singleton cache instance
_read_cache: ReadCache | None = None


def get_read_cache() -> ReadCache:
    """Return the global ReadCache singleton, creating it if necessary.

    The cache TTL is read from the ``OTASK_CACHE_TTL`` env var on first
    creation (range 30-600 seconds, default 120).
    """
    global _read_cache
    if _read_cache is None:
        _read_cache = ReadCache(ttl=_resolve_cache_ttl())
    return _read_cache


def reset_read_cache() -> None:
    """Reset the global cache (for testing)."""
    global _read_cache
    _read_cache = None


# Domain mapping: which cache to invalidate when a create/delete happens
_CACHE_DOMAIN_MAP: dict[str, list[str]] = {
    "project": ["otask_projects_list"],
    "member": ["otask_members_list"],
    "crm_funnel": ["otask_crm_funnels_list"],
    "team": ["otask_teams_list"],
}
