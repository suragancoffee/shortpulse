from app.rate_limit import SlidingWindowRateLimiter
from tests.conftest import register


def test_login_rate_limit_429_with_headers(client):
    register(client)
    body = {"email": "jane@example.com", "password": "Passw0rd!"}
    for i in range(10):
        r = client.post("/api/v1/auth/login", json=body)
        assert r.status_code == 200
        assert r.headers["X-RateLimit-Limit"] == "10"
        assert r.headers["X-RateLimit-Remaining"] == str(9 - i)
    r = client.post("/api/v1/auth/login", json=body)
    assert r.status_code == 429
    assert r.headers["X-RateLimit-Remaining"] == "0"
    assert 1 <= int(r.headers["Retry-After"]) <= 60


def test_create_link_rate_limited(client, auth):
    codes = [client.post("/api/v1/links", json={"url": "https://example.com"}, headers=auth).status_code for _ in range(31)]
    assert codes[:30] == [201] * 30 and codes[30] == 429


def test_sliding_window_expires_old_hits():
    now = [0.0]
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=10, clock=lambda: now[0])
    assert limiter.hit("ip").allowed
    now[0] = 5
    assert limiter.hit("ip").allowed
    now[0] = 9
    blocked = limiter.hit("ip")
    assert not blocked.allowed and blocked.retry_after == 1  # first hit (t=0) leaves the window at t=10
    now[0] = 10.01
    assert limiter.hit("ip").allowed  # sliding: only the t=0 hit expired
    assert not limiter.hit("ip").allowed
    assert limiter.hit("other-ip").allowed  # keys are independent


def test_failed_logins_count_towards_limit(client):
    body = {"email": "x@example.com", "password": "wrong-pass"}
    assert [client.post("/api/v1/auth/login", json=body).status_code for _ in range(11)] == [401] * 10 + [429]
