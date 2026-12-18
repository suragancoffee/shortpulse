import time

from fastapi import APIRouter

from ..cache import link_cache
from ..events import broadcaster
from ..schemas import MetricsOut

router = APIRouter(tags=["system"])
_STARTED = time.monotonic()


@router.get(
    "/api/v1/system/metrics",
    response_model=MetricsOut,
    summary="Runtime metrics",
    description="Redirect-cache hit/miss counters and hit rate, open SSE connections and process uptime.",
)
def metrics() -> MetricsOut:
    return MetricsOut(
        cache=link_cache.stats(),
        sse_subscribers=broadcaster.subscriber_count,
        uptime_seconds=round(time.monotonic() - _STARTED, 1),
    )


@router.get("/health", summary="Liveness probe", description="Returns `ok` when the process is up.")
def health() -> dict[str, str]:
    return {"status": "ok"}
