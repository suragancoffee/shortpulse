import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..cache import CachedLink, link_cache
from ..config import settings
from ..database import SessionLocal, get_db
from ..events import broadcaster
from ..models import Click, Link, utcnow
from ..schemas import ErrorOut
from ..ua import hash_ip, parse_user_agent, referrer_domain

router = APIRouter(tags=["redirect"])
log = logging.getLogger(__name__)


def resolve_link(db: Session, short_code: str) -> CachedLink | None:
    """Cache-aside lookup: LRU cache first, DB on miss (then populate)."""
    cached = link_cache.get(short_code)
    if cached is not None:
        return cached
    link = db.scalar(select(Link).where(Link.short_code == short_code))
    if link is None:
        return None
    cached = CachedLink(link.id, link.owner_id, link.short_code, link.original_url, link.title, link.is_active, link.expires_at)
    link_cache.set(short_code, cached)
    return cached


def _insert_click(link_id: int, ip: str, ua: str | None, referer: str | None) -> Click | None:
    device, browser, os_name = parse_user_agent(ua)
    click = Click(
        link_id=link_id,
        clicked_at=utcnow(),
        ip_hash=hash_ip(ip, settings.secret_key),
        device_type=device,
        browser=browser,
        os=os_name,
        referrer_domain=referrer_domain(referer),
    )
    with SessionLocal() as db:
        db.add(click)
        try:
            db.commit()
        except IntegrityError:  # link deleted between redirect and logging
            log.info("dropping click for deleted link %s", link_id)
            return None
    return click


async def record_click(link: CachedLink, ip: str, ua: str | None, referer: str | None) -> None:
    """Runs after the redirect response is sent. DB write in the thread pool, then SSE fan-out on the loop."""
    click = await run_in_threadpool(_insert_click, link.id, ip, ua, referer)
    if click is None:
        return
    broadcaster.publish(
        link.owner_id,
        {
            "type": "click",
            "link_id": link.id,
            "short_code": link.short_code,
            "title": link.title,
            "click": {
                "id": click.id,
                "link_id": link.id,
                "short_code": link.short_code,
                "clicked_at": click.clicked_at.isoformat(),
                "device_type": click.device_type,
                "browser": click.browser,
                "os": click.os,
                "referrer_domain": click.referrer_domain,
            },
        },
    )


@router.get(
    "/r/{short_code}",
    status_code=status.HTTP_302_FOUND,
    summary="Follow a short link",
    description=(
        "Resolves the code through the LRU cache and answers `302` immediately; the click (device, browser, OS, "
        "referrer domain, HMAC-SHA256 IP hash) is stored afterwards via `BackgroundTasks` and pushed to the owner's "
        "SSE stream. `302` (not `301`) so browsers don't cache the redirect and every click is counted."
    ),
    response_class=RedirectResponse,
    responses={
        302: {"description": "Redirect to the original URL"},
        404: {"model": ErrorOut, "content": {"application/json": {"example": {"detail": "Link not found"}}}},
        410: {"model": ErrorOut, "content": {"application/json": {"example": {"detail": "Link has expired"}}}},
    },
)
def follow(short_code: str, request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    link = resolve_link(db, short_code)
    if link is None or not link.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    if link.expires_at is not None and link.expires_at <= utcnow():
        raise HTTPException(status.HTTP_410_GONE, "Link has expired")
    background_tasks.add_task(
        record_click,
        link,
        request.client.host if request.client else "unknown",
        request.headers.get("user-agent"),
        request.headers.get("referer"),
    )
    return RedirectResponse(
        link.original_url, status_code=status.HTTP_302_FOUND, headers={"Cache-Control": "private, no-cache"}
    )
