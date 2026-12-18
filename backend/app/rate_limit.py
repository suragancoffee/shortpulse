import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, Response, status


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: float


class SlidingWindowRateLimiter:
    """Sliding-window log: exact count of hits in the trailing `window_seconds` per key
    (no fixed-window boundary bursts). Memory is O(limit) per active key.

    shortcut: per-process state; with multiple workers/instances use a Redis sorted set (ZADD/ZREMRANGEBYSCORE).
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


login_limiter = SlidingWindowRateLimiter(limit=10, window_seconds=60)
register_limiter = SlidingWindowRateLimiter(limit=5, window_seconds=60)
create_link_limiter = SlidingWindowRateLimiter(limit=30, window_seconds=60)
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


def rate_limit(limiter: SlidingWindowRateLimiter):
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
