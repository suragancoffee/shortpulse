import time

from fastapi import APIRouter

from ..cache import link_cache
from ..events import broadcaster
from ..redis_conn import redis_conn
from ..schemas import HealthOut, MetricsOut

router = APIRouter(tags=["system"])
_STARTED = time.monotonic()


@router.get(
    "/api/v1/system/metrics",
    response_model=MetricsOut,
    summary="Runtime metrics",
    description=(
        "Redirect-cache hit/miss counters and hit rate, which cache backend is active (Redis, in-memory, or "
        "in-memory fallback during a Redis outage), open SSE connections and process uptime."
    ),
)
def metrics() -> MetricsOut:
    redis_conn.ping()  # refresh the connection state so the dashboard badge reflects reality
    return MetricsOut(
        cache=link_cache.stats(),
        cache_backend=redis_conn.mode,
        redis_connected=redis_conn.connected,
        sse_subscribers=broadcaster.subscriber_count,
        uptime_seconds=round(time.monotonic() - _STARTED, 1),
    )


@router.get(
    "/health",
    response_model=HealthOut,
    summary="Liveness probe",
    description=(
        "Always `200` while the process is up. A Redis outage only degrades the service (cache and rate "
        "limits fall back to in-memory), so it reports `degraded` instead of failing the probe and getting "
        "healthy instances restarted."
    ),
)
def health() -> HealthOut:
    if redis_conn.client is None:
        return HealthOut(status="ok", redis="disabled")
    up = redis_conn.ping()
    return HealthOut(status="ok" if up else "degraded", redis="connected" if up else "unavailable")
