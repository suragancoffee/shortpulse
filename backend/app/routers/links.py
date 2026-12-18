from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..base62 import random_code
from ..cache import link_cache
from ..config import settings
from ..database import get_db
from ..models import Click, Link, User, utcnow
from ..rate_limit import RATE_LIMIT_RESPONSE, create_link_limiter, rate_limit
from ..schemas import ErrorOut, LinkCreate, LinkOut, LinkUpdate
from ..security import AUTH_RESPONSES, current_user

router = APIRouter(prefix="/api/v1/links", tags=["links"])

_NOT_FOUND = {404: {"model": ErrorOut, "content": {"application/json": {"example": {"detail": "Link not found"}}}}}
_MAX_CODE_ATTEMPTS = 5


def link_to_out(link: Link, clicks: int) -> LinkOut:
    return LinkOut(
        id=link.id,
        short_code=link.short_code,
        short_url=f"{settings.public_base_url}/r/{link.short_code}",
        original_url=link.original_url,
        title=link.title,
        is_active=link.is_active,
        is_custom=link.is_custom,
        status=link.status(),
        expires_at=link.expires_at,
        click_count=clicks,
        created_at=link.created_at,
    )


def _with_clicks(owner_id: int) -> Select:
    clicks = func.count(Click.id).label("clicks")
    return select(Link, clicks).outerjoin(Click).where(Link.owner_id == owner_id).group_by(Link.id)


def get_owned_link(db: Session, link_id: int, user: User) -> tuple[Link, int]:
    row = db.execute(_with_clicks(user.id).where(Link.id == link_id)).first()
    if row is None:  # 404 (not 403) for other users' links: don't leak existence
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    return row[0], row[1]


@router.post(
    "",
    response_model=LinkOut,
    status_code=status.HTTP_201_CREATED,
    summary="Shorten a URL",
    description=(
        "Creates a short link. Without `alias` a random 7-char Base62 code is generated; uniqueness is enforced "
        "by the DB unique constraint and the insert is retried on collision. Only public http(s) URLs are accepted "
        "(localhost, private/loopback IPs and credentials in the URL are rejected)."
    ),
    dependencies=[rate_limit(create_link_limiter)],
    responses={
        409: {"model": ErrorOut, "content": {"application/json": {"example": {"detail": "Alias 'github' is already taken"}}}},
        422: {"description": "Invalid URL, reserved alias or past expiry"},
        **AUTH_RESPONSES,
        **RATE_LIMIT_RESPONSE,
    },
)
def create_link(body: LinkCreate, user: User = Depends(current_user), db: Session = Depends(get_db)) -> LinkOut:
    for _ in range(_MAX_CODE_ATTEMPTS):
        link = Link(
            short_code=body.alias or random_code(),
            original_url=body.url,
            title=body.title,
            is_custom=body.alias is not None,
            expires_at=body.expires_at,
            owner_id=user.id,
        )
        db.add(link)
        try:
            db.commit()
            return link_to_out(link, 0)
        except IntegrityError:
            db.rollback()
            if body.alias:
                raise HTTPException(status.HTTP_409_CONFLICT, f"Alias '{body.alias}' is already taken") from None
    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not allocate a unique short code, try again")


@router.get(
    "",
    response_model=list[LinkOut],
    summary="List my links",
    description="Search (title / URL / code), filter by status and sort by recency or click count.",
    responses=AUTH_RESPONSES,
)
def list_links(
    q: str | None = Query(None, max_length=200, description="Case-insensitive search"),
    status_: Literal["all", "active", "inactive", "expired"] = Query("all", alias="status"),
    sort: Literal["recent", "clicks"] = "recent",
    limit: int = Query(100, ge=1, le=500),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[LinkOut]:
    now = utcnow()
    stmt = _with_clicks(user.id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Link.title.ilike(like), Link.original_url.ilike(like), Link.short_code.ilike(like)))
    not_expired = or_(Link.expires_at.is_(None), Link.expires_at > now)
    if status_ == "active":
        stmt = stmt.where(and_(Link.is_active.is_(True), not_expired))
    elif status_ == "inactive":
        stmt = stmt.where(and_(Link.is_active.is_(False), not_expired))
    elif status_ == "expired":
        stmt = stmt.where(Link.expires_at <= now)
    order = func.count(Click.id).desc() if sort == "clicks" else Link.created_at.desc()
    rows = db.execute(stmt.order_by(order, Link.id.desc()).limit(limit)).all()
    return [link_to_out(link, clicks) for link, clicks in rows]


@router.get("/{link_id}", response_model=LinkOut, summary="Get one link", responses={**_NOT_FOUND, **AUTH_RESPONSES})
def get_link(link_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> LinkOut:
    return link_to_out(*get_owned_link(db, link_id, user))


@router.patch(
    "/{link_id}",
    response_model=LinkOut,
    summary="Update a link",
    description="Partial update. The redirect cache entry is invalidated immediately so changes apply on the next click.",
    responses={**_NOT_FOUND, **AUTH_RESPONSES},
)
def update_link(
    link_id: int, body: LinkUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> LinkOut:
    link, clicks = get_owned_link(db, link_id, user)
    fields = body.model_fields_set
    if "url" in fields and body.url is not None:
        link.original_url = body.url
    if "title" in fields:
        link.title = body.title
    if "is_active" in fields and body.is_active is not None:
        link.is_active = body.is_active
    if "expires_at" in fields:
        link.expires_at = body.expires_at
    db.commit()
    link_cache.delete(link.short_code)
    return link_to_out(link, clicks)


@router.delete(
    "/{link_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a link",
    description="Deletes the link and its click logs, and evicts it from the redirect cache.",
    responses={**_NOT_FOUND, **AUTH_RESPONSES},
)
def delete_link(link_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    link, _ = get_owned_link(db, link_id, user)
    db.delete(link)
    db.commit()
    link_cache.delete(link.short_code)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
