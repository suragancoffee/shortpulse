import re
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import utcnow
from .validators import validate_alias, validate_target_url

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
Period = Literal["24h", "7d", "30d"]
LinkStatus = Literal["active", "inactive", "expired"]


def _email(v: str) -> str:
    v = v.strip().lower()
    if not _EMAIL_RE.fullmatch(v):
        raise ValueError("Invalid email address")
    return v


def _future(v: datetime | None) -> datetime | None:
    if v is None:
        return None
    if v.tzinfo is None:
        v = v.replace(tzinfo=UTC)  # naive datetimes are interpreted as UTC
    if v <= utcnow():
        raise ValueError("expires_at must be in the future")
    return v


# ---------- auth ----------
class RegisterIn(BaseModel):
    email: str = Field(max_length=254, examples=["jane@example.com"])
    password: str = Field(min_length=8, max_length=128, examples=["S3cure!pass"])
    name: str = Field(min_length=1, max_length=50, examples=["Jane"])

    v_email = field_validator("email")(_email)


class LoginIn(BaseModel):
    email: str = Field(examples=["demo@shortpulse.dev"])
    password: str = Field(examples=["Demo1234!"])

    v_email = field_validator("email")(lambda v: v.strip().lower())


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


# ---------- links ----------
class LinkCreate(BaseModel):
    url: str = Field(examples=["https://github.com/fastapi/fastapi"])
    alias: str | None = Field(None, description="Custom short code (3-32 chars)", examples=["fastapi"])
    title: str | None = Field(None, max_length=200, examples=["FastAPI repo"])
    expires_at: datetime | None = Field(None, description="Must be in the future; naive values are treated as UTC")

    v_url = field_validator("url")(validate_target_url)
    v_exp = field_validator("expires_at")(_future)

    @field_validator("alias")
    @classmethod
    def _v_alias(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return validate_alias(v) if v else None


class LinkUpdate(BaseModel):
    """Partial update: only fields present in the body are changed (`expires_at: null` clears expiry)."""

    url: str | None = None
    title: str | None = Field(None, max_length=200)
    is_active: bool | None = None
    expires_at: datetime | None = None

    v_exp = field_validator("expires_at")(_future)

    @field_validator("url")
    @classmethod
    def _v_url(cls, v: str | None) -> str | None:
        return None if v is None else validate_target_url(v)


class LinkOut(BaseModel):
    id: int
    short_code: str
    short_url: str
    original_url: str
    title: str | None
    is_active: bool
    is_custom: bool
    status: LinkStatus
    expires_at: datetime | None
    click_count: int
    created_at: datetime


# ---------- analytics ----------
class TimePoint(BaseModel):
    ts: datetime
    clicks: int


class NameCount(BaseModel):
    name: str
    count: int


class ClickOut(BaseModel):
    id: int
    link_id: int
    short_code: str
    clicked_at: datetime
    device_type: str
    browser: str
    os: str
    referrer_domain: str


class TopLink(BaseModel):
    id: int
    short_code: str
    title: str | None
    clicks: int


class AnalyticsSummary(BaseModel):
    period: Period
    total_clicks: int
    unique_visitors: int
    timeseries: list[TimePoint]
    referrers: list[NameCount]
    devices: list[NameCount]
    browsers: list[NameCount]
    os: list[NameCount]
    recent_clicks: list[ClickOut]


class OverviewOut(AnalyticsSummary):
    total_links: int
    active_links: int
    all_time_clicks: int
    avg_clicks_per_link: float
    top_links: list[TopLink]


class LinkAnalyticsOut(AnalyticsSummary):
    link: LinkOut


# ---------- system ----------
CacheMode = Literal["redis", "memory", "memory_fallback"]


class CacheStats(BaseModel):
    backend: str = Field(description="Implementation serving reads right now (RedisLinkCache / TTLLRUCache)")
    hits: int
    misses: int
    hit_rate: float = Field(description="hits / (hits + misses), 0..1")
    size: int | None = Field(description="Entries in the in-memory cache; null for Redis")
    max_size: int | None
    ttl_seconds: float
    evictions: int | None


class MetricsOut(BaseModel):
    cache: CacheStats
    cache_backend: CacheMode = Field(
        description="`redis`: shared Redis cache · `memory`: REDIS_URL not set · "
        "`memory_fallback`: Redis configured but unreachable, serving from the in-process LRU"
    )
    redis_connected: bool
    sse_subscribers: int
    uptime_seconds: float


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"] = Field(description="`degraded` = running on the in-memory fallback")
    redis: Literal["disabled", "connected", "unavailable"]


class ErrorOut(BaseModel):
    detail: str
