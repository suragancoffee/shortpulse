from datetime import timedelta

import pytest

from app.cache import link_cache
from app.events import broadcaster
from app.models import utcnow

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"


def cache_stats(client):
    return client.get("/api/v1/system/metrics").json()["cache"]


def test_redirect_and_click_logging(client, auth, make_link):
    link = make_link(alias="ghub", url="https://github.com/")
    r = client.get("/r/ghub", follow_redirects=False, headers={"User-Agent": IPHONE, "Referer": "https://www.google.com/search?q=x"})
    assert r.status_code == 302
    assert r.headers["location"] == "https://github.com/"
    assert "no-cache" in r.headers["cache-control"]

    recent = client.get(f"/api/v1/analytics/links/{link['id']}", headers=auth).json()["recent_clicks"]
    assert len(recent) == 1  # background task ran after the response
    assert recent[0] | {"id": 0, "clicked_at": ""} == {
        "id": 0, "clicked_at": "", "link_id": link["id"], "short_code": "ghub",
        "device_type": "Mobile", "browser": "Safari", "os": "iOS", "referrer_domain": "google.com",
    }


def test_ip_is_stored_hashed(client, make_link):
    from app.database import SessionLocal
    from app.models import Click

    make_link(alias="ghub")
    client.get("/r/ghub", follow_redirects=False)
    with SessionLocal() as db:
        click = db.query(Click).one()
    assert len(click.ip_hash) == 64 and "testclient" not in click.ip_hash


def test_cache_hit_miss_counts(client, make_link):
    make_link(alias="ghub")
    assert cache_stats(client)["misses"] == 0
    client.get("/r/ghub", follow_redirects=False)  # miss -> DB -> populate
    client.get("/r/ghub", follow_redirects=False)  # hit
    client.get("/r/ghub", follow_redirects=False)  # hit
    s = cache_stats(client)
    assert (s["hits"], s["misses"], s["size"]) == (2, 1, 1)
    assert s["hit_rate"] == round(2 / 3, 4)


def test_unknown_code_404(client):
    assert client.get("/r/nope123", follow_redirects=False).status_code == 404


def test_deactivate_invalidates_cache(client, auth, make_link):
    link = make_link(alias="ghub")
    assert client.get("/r/ghub", follow_redirects=False).status_code == 302
    assert link_cache.get("ghub") is not None
    client.patch(f"/api/v1/links/{link['id']}", json={"is_active": False}, headers=auth)
    assert link_cache.get("ghub") is None  # evicted immediately, not after TTL
    assert client.get("/r/ghub", follow_redirects=False).status_code == 404
    client.patch(f"/api/v1/links/{link['id']}", json={"is_active": True}, headers=auth)
    assert client.get("/r/ghub", follow_redirects=False).status_code == 302


@pytest.mark.parametrize("backend", ["memory", "redis", "redis_fails_on_delete"])
def test_disable_during_a_cache_miss_is_not_overwritten(client, auth, make_link, monkeypatch, request, backend):
    """미스 요청이 DB를 읽은 뒤 캐시에 쓰기 직전에 링크가 비활성화되는 순서를 강제로 만든다."""
    server = request.getfixturevalue("redis_server") if backend != "memory" else None
    link = make_link(alias="ghub")
    real_set = link_cache.set

    def disable_then_set(key, value):
        monkeypatch.setattr(link_cache, "set", real_set)
        if backend == "redis_fails_on_delete":
            server.connected = False
        client.patch(f"/api/v1/links/{link['id']}", json={"is_active": False}, headers=auth)
        real_set(key, value)

    monkeypatch.setattr(link_cache, "set", disable_then_set)
    assert client.get("/r/ghub", follow_redirects=False).status_code == 302  # 비활성화 전에 DB를 읽은 요청
    assert client.get("/r/ghub", follow_redirects=False).status_code == 404


def test_url_change_invalidates_cache(client, auth, make_link):
    link = make_link(alias="ghub", url="https://github.com/")
    client.get("/r/ghub", follow_redirects=False)
    client.patch(f"/api/v1/links/{link['id']}", json={"url": "https://gitlab.com/"}, headers=auth)
    assert client.get("/r/ghub", follow_redirects=False).headers["location"] == "https://gitlab.com/"


def test_delete_invalidates_cache(client, auth, make_link):
    link = make_link(alias="ghub")
    client.get("/r/ghub", follow_redirects=False)
    client.delete(f"/api/v1/links/{link['id']}", headers=auth)
    assert client.get("/r/ghub", follow_redirects=False).status_code == 404


def test_expired_link_returns_410_even_when_cached(client, make_link, monkeypatch):
    make_link(alias="soon", expires_at=(utcnow() + timedelta(hours=1)).isoformat())
    assert client.get("/r/soon", follow_redirects=False).status_code == 302  # now cached
    monkeypatch.setattr("app.routers.redirect.utcnow", lambda: utcnow() + timedelta(hours=2))
    assert client.get("/r/soon", follow_redirects=False).status_code == 410


def test_expired_status_in_list(client, auth, make_link, monkeypatch):
    make_link(alias="soon", expires_at=(utcnow() + timedelta(hours=1)).isoformat())
    monkeypatch.setattr("app.routers.links.utcnow", lambda: utcnow() + timedelta(hours=2))
    assert [x["short_code"] for x in client.get("/api/v1/links?status=expired", headers=auth).json()] == ["soon"]
    assert client.get("/api/v1/links?status=active", headers=auth).json() == []


def test_click_is_broadcast_to_owner(client, make_link):
    make_link(alias="ghub", title="GitHub")
    owner_id = 1
    queue = broadcaster.subscribe(owner_id)
    stranger = broadcaster.subscribe(999)
    try:
        client.get("/r/ghub", follow_redirects=False)
        event = queue.get_nowait()
        assert event["type"] == "click" and event["short_code"] == "ghub" and event["title"] == "GitHub"
        assert stranger.empty()
    finally:
        broadcaster.unsubscribe(owner_id, queue)
        broadcaster.unsubscribe(999, stranger)
