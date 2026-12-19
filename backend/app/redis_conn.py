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
        self._failures = 0  # generation counter: bumped by every failure, under the lock
        self.connected = False
        self._listeners: list[Callable[[bool], None]] = []

    @property
    def mode(self) -> CacheMode:
        if self.client is None:
            return "memory"
        return "redis" if self.connected else "memory_fallback"

    def on_change(self, listener: Callable[[bool], None]) -> None:
        """`listener(up)` runs when Redis goes from up to down (False), and before Redis is used again after
        a failure (True). A first connect at start-up is not a recovery and triggers nothing."""
        self._listeners.append(listener)

    def run(self, redis_op: Callable[[], T], fallback: Callable[[], T], *, force: bool = False) -> T:
        """`force=True` tries Redis even inside the retry window: for rare writes that must not be lost
        (cache invalidation), paying one timeout is better than leaving a stale entry for other instances."""
        if self.client is not None and (force or self._clock() >= self._down_until):
            generation = self._failures
            try:
                if not self.connected and self._down_until > 0:
                    # Recovering: flush state that may have gone stale during the outage *before* Redis is
                    # used again. A RedisError here means the recovery failed and the fallback keeps serving.
                    self.client.ping()
                    for listener in self._listeners:
                        listener(True)
                    if not self._mark_up(generation, recovered=True):
                        return fallback()
                result = redis_op()
            except redis.RedisError as exc:
                self._mark_down(exc)
            else:
                if self._mark_up(generation):
                    return result
                # Another thread recorded a failure while this op ran: invalidations may have been dropped
                # meanwhile, so neither trust this result nor let it mark Redis healthy without a recovery.
        return fallback()

    def ping(self) -> bool:
        return self.run(lambda: bool(self.client and self.client.ping()), lambda: False)

    def reset(self) -> None:
        with self._lock:
            self._down_until = 0.0
            self.connected = False

    def _mark_up(self, generation: int, recovered: bool = False) -> bool:
        """Returns whether Redis may be used. After any failure, only a completed recovery (flush done)
        can bring it back; a plain successful call cannot."""
        with self._lock:
            if self._failures != generation:
                return False
            if self.connected:
                return True
            if self._down_until > 0 and not recovered:
                return False
            self.connected = True
        log.info("Redis is reachable: using Redis for cache and rate limiting")
        return True

    def _mark_down(self, exc: Exception) -> None:
        with self._lock:
            self._failures += 1
            self._down_until = self._clock() + self.retry_seconds
            was_up, self.connected = self.connected, False
        # Logged at most once per retry window, not once per request.
        log.warning("Redis unavailable (%s): falling back to in-memory for %ss", exc, self.retry_seconds)
        if was_up:
            for listener in self._listeners:
                listener(False)  # down-listeners only touch in-process state


def _client_from_settings() -> redis.Redis | None:
    if not settings.redis_url:
        return None
    # Short timeouts: a hung Redis must degrade to the fallback quickly, not stall redirects.
    return redis.Redis.from_url(
        settings.redis_url, decode_responses=True, socket_timeout=0.5, socket_connect_timeout=0.5
    )


redis_conn = RedisConnection(_client_from_settings())
