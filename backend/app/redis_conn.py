import logging
import threading
import time
from collections.abc import Callable
from typing import Literal, TypeVar

import redis

from .config import settings

log = logging.getLogger(__name__)
T = TypeVar("T")
CacheMode = Literal["redis", "memory", "memory_fallback"]


class RedisConnection:
    """One Redis client + its health, shared by the link cache and every rate limiter.

    `run()` tries Redis and, on any RedisError, returns the in-memory fallback instead of failing the
    request. After a failure Redis is skipped for `retry_seconds` (so an outage costs one timeout, not one
    per request) and then probed again by the next call.
    """

    def __init__(self, client: redis.Redis | None, retry_seconds: float = 30.0, clock: Callable[[], float] = time.monotonic):
        self.client = client
        self.retry_seconds = retry_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._down_until = 0.0
        self.connected = False
        self._listeners: list[Callable[[bool], None]] = []

    @property
    def mode(self) -> CacheMode:
        if self.client is None:
            return "memory"
        return "redis" if self.connected else "memory_fallback"

    def on_change(self, listener: Callable[[bool], None]) -> None:
        """`listener(up)` runs when Redis recovers after a failure (True) or goes from up to down (False)."""
        self._listeners.append(listener)

    def run(self, redis_op: Callable[[], T], fallback: Callable[[], T]) -> T:
        if self.client is not None and self._clock() >= self._down_until:
            try:
                if not self.connected and self._down_until > 0:
                    # Recovering: let listeners flush state that went stale during the outage *before*
                    # this operation reads it.
                    self.client.ping()
                    self._mark_up()
                result = redis_op()
            except redis.RedisError as exc:
                self._mark_down(exc)
            else:
                self._mark_up()
                return result
        return fallback()

    def ping(self) -> bool:
        return self.run(lambda: bool(self.client and self.client.ping()), lambda: False)

    def reset(self) -> None:
        with self._lock:
            self._down_until = 0.0
            self.connected = False

    def _mark_up(self) -> None:
        with self._lock:
            if self.connected:
                return
            self.connected = True
            recovered = self._down_until > 0  # first connect at start-up is not a recovery
        log.info("Redis is reachable: using Redis for cache and rate limiting")
        if recovered:
            self._notify(True)

    def _mark_down(self, exc: Exception) -> None:
        with self._lock:
            self._down_until = self._clock() + self.retry_seconds
            was_up, self.connected = self.connected, False
        # Logged at most once per retry window, not once per request.
        log.warning("Redis unavailable (%s): falling back to in-memory for %ss", exc, self.retry_seconds)
        if was_up:
            self._notify(False)

    def _notify(self, up: bool) -> None:
        for listener in self._listeners:
            try:
                listener(up)
            except redis.RedisError as exc:  # a listener's own Redis call must not break the request
                log.warning("Redis state listener failed: %s", exc)


def _client_from_settings() -> redis.Redis | None:
    if not settings.redis_url:
        return None
    # Short timeouts: a hung Redis must degrade to the fallback quickly, not stall redirects.
    return redis.Redis.from_url(
        settings.redis_url, decode_responses=True, socket_timeout=0.5, socket_connect_timeout=0.5
    )


redis_conn = RedisConnection(_client_from_settings())
