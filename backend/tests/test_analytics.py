from datetime import timedelta

from app.database import SessionLocal
from app.models import Click, Link, User, utcnow
from app.seed import DEMO_EMAIL, DEMO_LINKS, TOTAL_CLICKS, seed_demo

CHROME_WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"


def _old_click(link_id: int, days: int) -> None:
    with SessionLocal() as db:
        db.add(Click(link_id=link_id, clicked_at=utcnow() - timedelta(days=days), ip_hash="x" * 64,
                     device_type="Desktop", browser="Firefox", os="Linux", referrer_domain="old.example"))
        db.commit()


def test_overview_aggregates(client, auth, make_link):
    a = make_link(alias="aaa")
    make_link(alias="bbb")
    for ua, ref in [(CHROME_WIN, "https://t.co/x"), (CHROME_WIN, None), (ANDROID, "https://t.co/y")]:
        client.get("/r/aaa", follow_redirects=False, headers={"User-Agent": ua, **({"Referer": ref} if ref else {})})
    client.get("/r/bbb", follow_redirects=False, headers={"User-Agent": ANDROID})
    _old_click(a["id"], days=10)  # outside 7d, inside 30d

    o = client.get("/api/v1/analytics/overview", params={"period": "7d"}, headers=auth).json()
    assert o["total_clicks"] == 4
    assert o["all_time_clicks"] == 5
    assert o["unique_visitors"] == 1  # same client IP for all test requests
    assert (o["total_links"], o["active_links"], o["avg_clicks_per_link"]) == (2, 2, 2.5)
    assert {d["name"]: d["count"] for d in o["devices"]} == {"Desktop": 2, "Mobile": 2}
    assert {d["name"]: d["count"] for d in o["referrers"]} == {"t.co": 2, "Direct": 2}
    assert o["top_links"][0] == {"id": a["id"], "short_code": "aaa", "title": None, "clicks": 3}
    assert len(o["timeseries"]) == 7 and sum(p["clicks"] for p in o["timeseries"]) == 4
    assert o["timeseries"][-1]["clicks"] == 4  # all live clicks land in today's bucket
    assert len(o["recent_clicks"]) == 4

    o30 = client.get("/api/v1/analytics/overview", params={"period": "30d"}, headers=auth).json()
    assert o30["total_clicks"] == 5 and len(o30["timeseries"]) == 30

    o24 = client.get("/api/v1/analytics/overview", params={"period": "24h"}, headers=auth).json()
    assert o24["total_clicks"] == 4 and len(o24["timeseries"]) == 24


def test_link_analytics_scoped_to_link(client, auth, make_link):
    a = make_link(alias="aaa")
    make_link(alias="bbb")
    client.get("/r/aaa", follow_redirects=False)
    client.get("/r/bbb", follow_redirects=False)
    client.get("/r/bbb", follow_redirects=False)
    r = client.get(f"/api/v1/analytics/links/{a['id']}", params={"period": "24h"}, headers=auth).json()
    assert r["total_clicks"] == 1 and r["link"]["short_code"] == "aaa" and r["link"]["click_count"] == 1


def test_invalid_period_rejected(client, auth):
    assert client.get("/api/v1/analytics/overview", params={"period": "1y"}, headers=auth).status_code == 422


def test_seed_is_idempotent():
    with SessionLocal() as db:
        seed_demo(db)
        seed_demo(db)
        assert db.query(User).filter_by(email=DEMO_EMAIL).count() == 1
        assert db.query(Link).count() == len(DEMO_LINKS)
        clicks = db.query(Click).count()
        assert abs(clicks - TOTAL_CLICKS) <= len(DEMO_LINKS)  # per-link rounding


def test_demo_login_works(client):
    with SessionLocal() as db:
        seed_demo(db)
    r = client.post("/api/v1/auth/login", json={"email": "demo@shortpulse.dev", "password": "Demo1234!"})
    assert r.status_code == 200
