import threading
import time
from abc import ABC, abstractmethod
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Generic, TypeVar

from .config import settings

V = TypeVar("V")


class CacheBackend(ABC, Generic[V]):
    """Cache contract. Swap TTLLRUCache for a Redis-backed implementation without touching callers."""

    @abstractmethod
    def get(self, key: str) -> V | None: ...

    @abstractmethod
    def set(self, key: str, value: V) -> None: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def clear(self) -> None: ...

    @abstractmethod
    def stats(self) -> dict: ...


class TTLLRUCache(CacheBackend[V]):
    """In-process LRU cache with per-entry TTL. O(1) get/set; a single lock makes it thread-safe
    (sync FastAPI endpoints run in a thread pool)."""

    def __init__(self, max_size: int = 1024, ttl_seconds: float = 300, clock: Callable[[], float] = time.monotonic):
        if max_size <= 0:
            raise ValueError("max_size must be positive")
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._data: OrderedDict[str, tuple[float, V]] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = self.misses = self.evictions = 0

    def get(self, key: str) -> V | None:
        with self._lock:
            item = self._data.get(key)
            if item is None or item[0] <= self._clock():
                if item is not None:
                    del self._data[key]  # lazily drop expired entry
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return item[1]

    def set(self, key: str, value: V) -> None:
        with self._lock:
            self._data[key] = (self._clock() + self.ttl_seconds, value)
            self._data.move_to_end(key)
            while len(self._data) > self.max_size:
                self._data.popitem(last=False)
                self.evictions += 1

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self.hits = self.misses = self.evictions = 0

    def stats(self) -> dict:
        with self._lock:
            total = self.hits + self.misses
            return {
                "backend": type(self).__name__,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": round(self.hits / total, 4) if total else 0.0,
                "size": len(self._data),
                "max_size": self.max_size,
                "ttl_seconds": self.ttl_seconds,
                "evictions": self.evictions,
            }


@dataclass(frozen=True, slots=True)
class CachedLink:
    """Immutable snapshot of what a redirect needs — never cache live ORM objects across sessions."""

    id: int
    owner_id: int
    short_code: str
    original_url: str
    title: str | None
    is_active: bool
    expires_at: datetime | None


link_cache: CacheBackend[CachedLink] = TTLLRUCache(settings.cache_max_size, settings.cache_ttl_seconds)
