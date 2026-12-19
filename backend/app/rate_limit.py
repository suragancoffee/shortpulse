import math
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, Response, status

from .redis_conn import RedisConnection, redis_conn


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: float


class SlidingWindowRateLimiter:
    """Sliding-window log: exact count of hits in the trailing `window_seconds` per key
    (no fixed-window boundary bursts). Memory is O(limit) per active key. Per-process: used alone when
    Redis is not configured, and as the fallback when it is unreachable.
    """

    def __init__(self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0

    def hit(self, key: str) -> RateLimitResult:
        now = self._clock()
        with self._lock:
            self._calls += 1
            if self._calls % 1000 == 0:
                self._sweep(now)
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return RateLimitResult(False, self.limit, 0, q[0] + self.window - now)
            q.append(now)
            return RateLimitResult(True, self.limit, self.limit - len(q), 0.0)

    def _sweep(self, now: float) -> None:
        stale = [k for k, q in self._hits.items() if not q or q[-1] <= now - self.window]
        for k in stale:
            del self._hits[k]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class RedisSlidingWindowRateLimiter:
    """The same sliding-window log, shared by every instance: one sorted set per key, scored by timestamp.
    ZREMRANGEBYSCORE + ZADD + ZCARD + EXPIRE run in one MULTI/EXEC pipeline (one round trip, atomic).

    shortcut: timestamps come from each instance's wall clock, so instances need NTP-synced clocks;
    use a Lua script with Redis TIME if that cannot be guaranteed.
    """

    def __init__(self, conn: RedisConnection, name: str, limit: int, window_seconds: float,
                 clock: Callable[[], float] = time.time):
        self._conn = conn
        self.prefix = f"shortpulse:ratelimit:{name}:"
        self.limit = limit
        self.window = window_seconds
        self._clock = clock

    def hit(self, key: str) -> RateLimitResult:
        client = self._conn.client
        assert client is not None, "RedisSlidingWindowRateLimiter needs a Redis client"
        now = self._clock()
        redis_key = self.prefix + key
        member = f"{now}:{secrets.token_hex(4)}"  # unique even for two hits in the same microsecond
        pipe = client.pipeline(transaction=True)
        pipe.zremrangebyscore(redis_key, 0, now - self.window)
        pipe.zadd(redis_key, {member: now})
        pipe.zcard(redis_key)
        pipe.zrange(redis_key, 0, 0, withscores=True)
        pipe.expire(redis_key, math.ceil(self.window))
        _, _, count, oldest, _ = pipe.execute()
        if count > self.limit:
            client.zrem(redis_key, member)  # rejected hits don't use up quota (same as the in-memory limiter)
            return RateLimitResult(False, self.limit, 0, oldest[0][1] + self.window - now)
        return RateLimitResult(True, self.limit, self.limit - count, 0.0)

    def reset(self) -> None:
        client = self._conn.client
        assert client is not None
        keys = list(client.scan_iter(match=self.prefix + "*", count=500))
        if keys:
            client.delete(*keys)


class FallbackRateLimiter:
    """Redis limiter when Redis is configured and reachable, the in-memory one otherwise.
    During an outage limits are enforced per instance instead of globally, but requests keep working."""

    def __init__(self, name: str, limit: int, window_seconds: float, conn: RedisConnection = redis_conn):
        self._conn = conn
        self.redis = RedisSlidingWindowRateLimiter(conn, name, limit, window_seconds)
        self.memory = SlidingWindowRateLimiter(limit, window_seconds)

    def hit(self, key: str) -> RateLimitResult:
        return self._conn.run(lambda: self.redis.hit(key), lambda: self.memory.hit(key))

    def reset(self) -> None:
        self.memory.reset()
        self._conn.run(self.redis.reset, lambda: None)


login_limiter = FallbackRateLimiter("login", limit=10, window_seconds=60)
register_limiter = FallbackRateLimiter("register", limit=5, window_seconds=60)
create_link_limiter = FallbackRateLimiter("create_link", limit=30, window_seconds=60)
ALL_LIMITERS = (login_limiter, register_limiter, create_link_limiter)

RATE_LIMIT_RESPONSE = {
    429: {
        "description": "Rate limit exceeded",
        "content": {"application/json": {"example": {"detail": "Too many requests. Retry in 42 seconds."}}},
        "headers": {
            "X-RateLimit-Limit": {"schema": {"type": "integer"}},
            "X-RateLimit-Remaining": {"schema": {"type": "integer"}},
            "Retry-After": {"schema": {"type": "integer"}},
        },
    }
}


def rate_limit(limiter: FallbackRateLimiter):
    """FastAPI dependency keyed by client IP (run uvicorn with --proxy-headers behind a trusted proxy)."""

    def dependency(request: Request, response: Response) -> None:
        key = request.client.host if request.client else "unknown"
        result = limiter.hit(key)
        headers = {"X-RateLimit-Limit": str(result.limit), "X-RateLimit-Remaining": str(result.remaining)}
        if not result.allowed:
            retry = max(1, math.ceil(result.retry_after))
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Too many requests. Retry in {retry} seconds.",
                headers={**headers, "Retry-After": str(retry)},
            )
        response.headers.update(headers)

    return Depends(dependency)
