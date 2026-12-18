"""Idempotent demo data: safe to run on every start-up. Missing demo links are (re)created together with
their click history; existing ones are left untouched, so restarts never duplicate data."""

import random
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Click, Link, User, utcnow
from .security import hash_password
from .ua import hash_ip, parse_user_agent, referrer_domain

DEMO_EMAIL = "demo@shortpulse.dev"
DEMO_PASSWORD = "Demo1234!"

# (code, url, title, is_custom, weight, state)
DEMO_LINKS = [
    ("github", "https://github.com/", "GitHub 프로필", True, 0.30, "active"),
    ("portfolio", "https://www.notion.so/", "포트폴리오 노션", True, 0.24, "active"),
    ("aZ3kP9q", "https://fastapi.tiangolo.com/", "FastAPI 공식 문서", False, 0.18, "active"),
    ("blog", "https://velog.io/", "기술 블로그", True, 0.14, "active"),
    ("Rx7Lm2T", "https://react.dev/", "React 공식 문서", False, 0.08, "inactive"),
    ("launch", "https://www.producthunt.com/", "런칭 이벤트 (종료)", True, 0.06, "expired"),
]

_UAS = [  # (user agent, weight)
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", 30),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15", 12),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", 12),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1", 18),
    ("Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/26.0 Chrome/122.0.0.0 Mobile Safari/537.36", 10),
    ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36", 6),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0", 5),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0", 6),
    ("Mozilla/5.0 (iPad; CPU OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1", 4),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Whale/3.28.266.14 Safari/537.36", 3),
    ("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", 2),
]
_REFERERS = [
    (None, 26), ("https://www.google.com/", 20), ("https://www.linkedin.com/", 14), ("https://github.com/", 11),
    ("https://t.co/", 8), ("https://velog.io/", 7), ("https://www.instagram.com/", 6),
    ("https://news.ycombinator.com/", 4), ("https://search.naver.com/", 4),
]
TOTAL_CLICKS = 260
DAYS = 14


def _pick(rng: random.Random, pairs: list) -> str | None:  # noqa: ANN001
    return rng.choices([p[0] for p in pairs], weights=[p[1] for p in pairs])[0]


def seed_demo(db: Session) -> None:
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is None:
        user = User(email=DEMO_EMAIL, name="Demo User", password_hash=hash_password(DEMO_PASSWORD))
        db.add(user)
        db.flush()

    existing = set(db.scalars(select(Link.short_code).where(Link.short_code.in_([d[0] for d in DEMO_LINKS]))))
    rng = random.Random(42)
    now = utcnow()
    for code, url, title, is_custom, weight, state in DEMO_LINKS:
        if code in existing:
            continue
        link = Link(
            short_code=code, original_url=url, title=title, is_custom=is_custom, owner_id=user.id,
            is_active=state != "inactive", created_at=now - timedelta(days=DAYS + 1),
            expires_at=now - timedelta(days=3) if state == "expired" else None,
        )
        db.add(link)
        db.flush()
        # Clicks stop when the link was disabled/expired, so the history stays consistent.
        latest = now - timedelta(days=3 if state != "active" else 0)
        for _ in range(round(TOTAL_CLICKS * weight)):
            # Bias towards recent days (traffic growth) and daytime hours (KST 9-23 = UTC 0-14).
            days_ago = min(int(rng.expovariate(1 / 5)), DAYS - 1)
            hour = rng.choices(range(24), weights=[6 if h <= 14 else 2 for h in range(24)])[0]
            ts = (latest - timedelta(days=days_ago)).replace(hour=hour, minute=rng.randrange(60), second=rng.randrange(60))
            if ts > latest:
                ts -= timedelta(days=1)
            device, browser, os_name = parse_user_agent(_pick(rng, _UAS))
            db.add(Click(
                link_id=link.id, clicked_at=ts, device_type=device, browser=browser, os=os_name,
                ip_hash=hash_ip(f"203.0.113.{rng.randrange(1, 90)}", settings.secret_key),
                referrer_domain=referrer_domain(_pick(rng, _REFERERS)),
            ))
    db.commit()
