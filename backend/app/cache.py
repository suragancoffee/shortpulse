import json
import logging
import threading
import time
from abc import ABC, abstractmethod
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Generic, TypeVar

from .config import settings
from .redis_conn import RedisConnection, redis_conn

log = logging.getLogger(__name__)

V = TypeVar("V")

# 삭제한 키에 남기는 "방금 바뀜" 표시의 수명. 그동안 set()을 막아, 변경 전에 DB를 읽은 요청이 옛 값을 되살리지 못한다.
# shortcut: DB 읽기부터 set()까지 이 시간을 넘거나 그 사이 Redis 복구 flush가 겹치면 TTL까지 옛 값이 남을 수 있다. 그것도 막아야 하면 버전 비교로 교체.
TOMBSTONE_SECONDS = 10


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


def _hit_rate(hits: int, misses: int) -> float:
    total = hits + misses
    return round(hits / total, 4) if total else 0.0


class TTLLRUCache(CacheBackend[V]):
    """In-process LRU cache with per-entry TTL. O(1) get/set; a single lock makes it thread-safe
    (sync FastAPI endpoints run in a thread pool)."""

    def __init__(self, max_size: int = 1024, ttl_seconds: float = 300, clock: Callable[[], float] = time.monotonic):
        if max_size <= 0:
            raise ValueError("max_size must be positive")
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._data: OrderedDict[str, tuple[float, V | None]] = OrderedDict()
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
            if item[1] is None:  # 삭제 표시
                self.misses += 1
                return None
            self.hits += 1
            return item[1]

    def set(self, key: str, value: V) -> None:
        with self._lock:
            item = self._data.get(key)
            if item is not None and item[1] is None and item[0] > self._clock():
                return  # 방금 삭제된 키: 옛 값일 수 있으므로 저장하지 않는다
            self._put(key, value, self.ttl_seconds)

    def _put(self, key: str, value: V | None, ttl_seconds: float) -> None:
        self._data[key] = (self._clock() + ttl_seconds, value)
        self._data.move_to_end(key)
        while len(self._data) > self.max_size:
            self._data.popitem(last=False)
            self.evictions += 1

    def delete(self, key: str) -> None:
        with self._lock:
            self._put(key, None, TOMBSTONE_SECONDS)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self.hits = self.misses = self.evictions = 0

    def stats(self) -> dict:
        with self._lock:
            return {
                "backend": type(self).__name__,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": _hit_rate(self.hits, self.misses),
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


    def to_json(self) -> str:
        data = asdict(self)
        data["expires_at"] = self.expires_at.isoformat() if self.expires_at else None
        return json.dumps(data)

    @classmethod
    def from_json(cls, raw: str) -> "CachedLink":
        data = json.loads(raw)
        if data["expires_at"]:
            data["expires_at"] = datetime.fromisoformat(data["expires_at"])
        return cls(**data)


class RedisLinkCache(CacheBackend[CachedLink]):
    """Redis cache shared by every API instance: `shortpulse:link:{code}` -> JSON, expiring via Redis TTL.
    Raises redis.RedisError on failure; FallbackCache decides what to do about it.

    shortcut: hit/miss counters are per process; with several workers use Redis INCR for global numbers.
    """

    PREFIX = "shortpulse:link:"

    def __init__(self, conn: RedisConnection, ttl_seconds: float):
        self._conn = conn
        self.ttl_seconds = ttl_seconds
        self.hits = self.misses = 0

    @property
    def _redis(self):  # noqa: ANN202
        assert self._conn.client is not None, "RedisLinkCache needs a Redis client"
        return self._conn.client

    def get(self, key: str) -> CachedLink | None:
        raw = self._redis.get(self.PREFIX + key)
        if not raw:  # 없음 또는 삭제 표시(빈 문자열)
            self.misses += 1
            return None
        self.hits += 1
        return CachedLink.from_json(raw)

    def set(self, key: str, value: CachedLink) -> None:
        self._redis.set(self.PREFIX + key, value.to_json(), ex=max(1, round(self.ttl_seconds)), nx=True)

    def delete(self, key: str) -> None:
        self._redis.set(self.PREFIX + key, "", ex=TOMBSTONE_SECONDS)

    def clear(self) -> None:
        keys = list(self._redis.scan_iter(match=self.PREFIX + "*", count=500))
        if keys:
            self._redis.delete(*keys)
        self.hits = self.misses = 0

    def stats(self) -> dict:
        return {
            "backend": type(self).__name__,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": _hit_rate(self.hits, self.misses),
            "size": None,  # Redis manages memory/eviction itself (maxmemory policy)
            "max_size": None,
            "ttl_seconds": self.ttl_seconds,
            "evictions": None,
        }


class FallbackCache(CacheBackend[V]):
    """Uses Redis when it is configured and reachable, the in-process LRU otherwise.
    A Redis error never reaches the caller: the operation is served by the in-memory cache instead.

    Both caches are emptied whenever Redis goes down or comes back: entries written while the other side
    was active may have missed an invalidation (e.g. a link disabled during the outage), and serving a
    disabled link is worse than one extra DB read.
    """

    def __init__(self, primary: CacheBackend[V], memory: CacheBackend[V], conn: RedisConnection):
        self.primary = primary
        self.memory = memory
        self._conn = conn
        self.hits = self.misses = 0
        conn.on_change(self._on_redis_change)

    def _on_redis_change(self, up: bool) -> None:
        self.memory.clear()
        if up:
            self.primary.clear()

    def get(self, key: str) -> V | None:
        value = self._conn.run(lambda: self.primary.get(key), lambda: self.memory.get(key))
        if value is None:
            self.misses += 1
        else:
            self.hits += 1
        return value

    def set(self, key: str, value: V) -> None:
        self._conn.run(lambda: self.primary.set(key, value), lambda: self.memory.set(key, value))

    def delete(self, key: str) -> None:
        # force: even while this instance's retry window is open, other instances may still be reading Redis,
        # so a skipped invalidation would leave them serving the old link until the TTL. If it fails, the
        # recovery flush removes the entry before this instance uses Redis again.
        self._conn.run(lambda: self.primary.delete(key), lambda: None, force=True)
        self.memory.delete(key)  # 반드시 마지막: 위에서 Redis가 실패하면 memory.clear()가 표시까지 지운다

    def clear(self) -> None:
        self.memory.clear()
        self._conn.run(self.primary.clear, lambda: None)
        self.hits = self.misses = 0

    def stats(self) -> dict:
        active = self.primary if self._conn.mode == "redis" else self.memory
        # Counters span both backends so the hit rate does not jump when the mode switches.
        return active.stats() | {"hits": self.hits, "misses": self.misses, "hit_rate": _hit_rate(self.hits, self.misses)}


link_cache: CacheBackend[CachedLink] = FallbackCache(
    RedisLinkCache(redis_conn, settings.cache_ttl_seconds),
    TTLLRUCache(settings.cache_max_size, settings.cache_ttl_seconds),
    redis_conn,
)
