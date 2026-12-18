import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import Select, and_, distinct, func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..events import broadcaster
from ..models import Click, Link, User, utcnow
from ..schemas import AnalyticsSummary, ClickOut, LinkAnalyticsOut, NameCount, OverviewOut, Period, TimePoint, TopLink
from ..security import AUTH_RESPONSES, current_user, decode_token
from .links import get_owned_link, link_to_out

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])

_PERIOD_DESC = "`24h` → 24 hourly buckets, `7d` / `30d` → daily buckets (UTC)"


def _window(period: str, now: datetime) -> tuple[datetime, timedelta, int]:
    """Returns (start, bucket size, bucket count). The window is aligned to bucket boundaries."""
    if period == "24h":
        step, n = timedelta(hours=1), 24
        anchor = now.replace(minute=0, second=0, microsecond=0)
    else:
        step, n = timedelta(days=1), int(period.removesuffix("d"))
        anchor = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return anchor - step * (n - 1), step, n


def summarize(db: Session, owner_id: int, period: str, link_id: int | None = None) -> dict:
    start, step, n = _window(period, utcnow())
    conds = [Link.owner_id == owner_id, Click.clicked_at >= start]
    if link_id is not None:
        conds.append(Click.link_id == link_id)
    where = and_(*conds)

    def base(*cols) -> Select:  # noqa: ANN002
        return select(*cols).select_from(Click).join(Link).where(where)

    def top(col, limit: int = 8) -> list[NameCount]:  # noqa: ANN001
        cnt = func.count(Click.id)
        rows = db.execute(base(col, cnt).group_by(col).order_by(cnt.desc(), col).limit(limit)).all()
        return [NameCount(name=name, count=c) for name, c in rows]

    # shortcut: buckets timestamps in Python (portable across SQLite/PostgreSQL); use date_trunc + GROUP BY at scale.
    counts = [0] * n
    for (ts,) in db.execute(base(Click.clicked_at)):
        idx = int((ts - start) / step)
        if 0 <= idx < n:
            counts[idx] += 1

    recent = db.execute(base(Click, Link.short_code).order_by(Click.clicked_at.desc(), Click.id.desc()).limit(20)).all()
    return {
        "period": period,
        "total_clicks": sum(counts),
        "unique_visitors": db.scalar(base(func.count(distinct(Click.ip_hash)))) or 0,
        "timeseries": [TimePoint(ts=start + step * i, clicks=c) for i, c in enumerate(counts)],
        "referrers": top(Click.referrer_domain),
        "devices": top(Click.device_type),
        "browsers": top(Click.browser),
        "os": top(Click.os),
        "recent_clicks": [
            ClickOut(
                id=c.id, link_id=c.link_id, short_code=code, clicked_at=c.clicked_at, device_type=c.device_type,
                browser=c.browser, os=c.os, referrer_domain=c.referrer_domain,
            )
            for c, code in recent
        ],
    }


@router.get(
    "/overview",
    response_model=OverviewOut,
    summary="Account-wide traffic overview",
    description=f"KPIs, click time series, referrer/device/browser/OS breakdowns, top links and recent clicks. {_PERIOD_DESC}.",
    responses=AUTH_RESPONSES,
)
def overview(
    period: Period = Query("7d", description=_PERIOD_DESC),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> OverviewOut:
    now = utcnow()
    total_links = db.scalar(select(func.count(Link.id)).where(Link.owner_id == user.id)) or 0
    active_links = db.scalar(
        select(func.count(Link.id)).where(
            Link.owner_id == user.id, Link.is_active.is_(True), or_(Link.expires_at.is_(None), Link.expires_at > now)
        )
    ) or 0
    all_time = db.scalar(select(func.count(Click.id)).join(Link).where(Link.owner_id == user.id)) or 0
    summary = summarize(db, user.id, period)
    start, _, _ = _window(period, now)
    cnt = func.count(Click.id)
    top_rows = db.execute(
        select(Link.id, Link.short_code, Link.title, cnt)
        .join(Click)
        .where(Link.owner_id == user.id, Click.clicked_at >= start)
        .group_by(Link.id, Link.short_code, Link.title)
        .order_by(cnt.desc())
        .limit(5)
    ).all()
    return OverviewOut(
        **summary,
        total_links=total_links,
        active_links=active_links,
        all_time_clicks=all_time,
        avg_clicks_per_link=round(all_time / total_links, 1) if total_links else 0.0,
        top_links=[TopLink(id=i, short_code=c, title=t, clicks=n) for i, c, t, n in top_rows],
    )


@router.get(
    "/links/{link_id}",
    response_model=LinkAnalyticsOut,
    summary="Per-link analytics",
    description=f"Same breakdowns as the overview, scoped to one link you own. {_PERIOD_DESC}.",
    responses={404: {"description": "Link not found"}, **AUTH_RESPONSES},
)
def link_analytics(
    link_id: int,
    period: Period = Query("7d", description=_PERIOD_DESC),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> LinkAnalyticsOut:
    link, clicks = get_owned_link(db, link_id, user)
    return LinkAnalyticsOut(**summarize(db, user.id, period, link_id), link=link_to_out(link, clicks))


@router.get(
    "/stream",
    summary="Real-time click stream (SSE)",
    description=(
        "`text/event-stream` of `click` events for links you own. `EventSource` cannot send headers, so the JWT is "
        "passed as `?token=`. A `: ping` comment is sent every 15 s to keep proxies from closing the connection."
    ),
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {"example": 'event: click\ndata: {"type":"click","short_code":"github"}\n\n'}}},
               401: {"description": "Invalid token"}},
)
async def stream(request: Request, token: str = Query(..., description="JWT access token")) -> StreamingResponse:
    user_id = decode_token(token)
    queue = broadcaster.subscribe(user_id)

    async def events() -> AsyncIterator[str]:
        try:
            yield "retry: 3000\nevent: ready\ndata: {}\n\n"
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield f"event: click\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
        finally:
            broadcaster.unsubscribe(user_id, queue)

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
