import time
from datetime import UTC, datetime

import fakeredis
import pytest
import redis

from app.cache import CachedLink, RedisLinkCache, link_cache
from app.rate_limit import FallbackRateLimiter
from app.redis_conn import RedisConnection, redis_conn

LINK = CachedLink(7, 1, "ghub", "https://github.com/", "GitHub", True, datetime(2030, 1, 2, 3, 4, tzinfo=UTC))


@pytest.fixture
def fake():
    return fakeredis.FakeRedis(decode_responses=True)


def metrics(client):
    return client.get("/api/v1/system/metrics").json()


# ---------- 1. RedisLinkCache ----------
def test_redis_cache_hit_miss_delete_and_metrics(fake):
    cache = RedisLinkCache(RedisConnection(fake), ttl_seconds=300)
    assert cache.get("ghub") is None  # miss
    cache.set("ghub", LINK)
    assert fake.get("shortpulse:link:ghub") is not None  # namespaced key
    assert 0 < fake.ttl("shortpulse:link:ghub") <= 300
    assert cache.get("ghub") == LINK  # hit, JSON round-trip keeps the aware datetime
    assert cache.get("ghub") == LINK
    cache.delete("ghub")
    assert cache.get("ghub") is None
    s = cache.stats()
    assert (s["hits"], s["misses"], s["hit_rate"]) == (2, 2, 0.5)
    assert s["size"] is None and s["backend"] == "RedisLinkCache"


def test_redis_cache_entries_expire(fake):
    cache = RedisLinkCache(RedisConnection(fake), ttl_seconds=1)
    cache.set("ghub", LINK)
    time.sleep(1.1)
    assert cache.get("ghub") is None


def test_redis_cache_clear_only_touches_its_namespace(fake):
    cache = RedisLinkCache(RedisConnection(fake), ttl_seconds=300)
    fake.set("other:key", "keep")
    cache.set("a", LINK)
    cache.set("b", LINK)
    cache.clear()
    assert fake.keys("shortpulse:link:*") == [] and fake.get("other:key") == "keep"


def test_redirects_use_redis_and_invalidate_it(client, auth, make_link, redis_server):
    link = make_link(alias="ghub")
    client.get("/r/ghub", follow_redirects=False)  # miss -> DB -> Redis
    client.get("/r/ghub", follow_redirects=False)  # hit from Redis
    m = metrics(client)
    assert (m["cache_backend"], m["redis_connected"]) == ("redis", True)
    assert (m["cache"]["backend"], m["cache"]["hits"], m["cache"]["misses"]) == ("RedisLinkCache", 1, 1)
    assert redis_conn.client.exists("shortpulse:link:ghub")

    client.patch(f"/api/v1/links/{link['id']}", json={"is_active": False}, headers=auth)
    assert not redis_conn.client.exists("shortpulse:link:ghub")  # DEL on update
    assert client.get("/r/ghub", follow_redirects=False).status_code == 404


# ---------- 2. Graceful fallback ----------
def test_redis_outage_falls_back_to_memory_without_errors(client, auth, make_link, redis_server):
    link = make_link(alias="ghub")
    assert client.get("/r/ghub", follow_redirects=False).status_code == 302  # cached in Redis

    redis_server.connected = False  # Redis goes down
    assert client.get("/r/ghub", follow_redirects=False).status_code == 302  # served via DB + memory, no 500
    assert client.get("/r/ghub", follow_redirects=False).status_code == 302
    m = metrics(client)
    assert (m["cache_backend"], m["redis_connected"]) == ("memory_fallback", False)
    assert m["cache"]["backend"] == "TTLLRUCache"
    assert client.get("/health").json() == {"status": "degraded", "redis": "unavailable"}

    # Disable the link during the outage: Redis still holds the stale "active" entry.
    client.patch(f"/api/v1/links/{link['id']}", json={"is_active": False}, headers=auth)
    assert client.get("/r/ghub", follow_redirects=False).status_code == 404

    redis_server.connected = True  # recovery must flush entries that missed the invalidation
    assert client.get("/r/ghub", follow_redirects=False).status_code == 404
    assert metrics(client)["cache_backend"] == "redis"
    assert client.get("/health").json() == {"status": "ok", "redis": "connected"}


def test_outage_costs_one_attempt_per_retry_window():
    calls = []
    now = [0.0]
    conn = RedisConnection(fakeredis.FakeRedis(), retry_seconds=30, clock=lambda: now[0])

    def failing():
        calls.append(1)
        raise redis.ConnectionError("down")

    assert conn.run(failing, lambda: "memory") == "memory"
    assert conn.run(failing, lambda: "memory") == "memory"
    assert len(calls) == 1  # second call skipped Redis entirely
    now[0] = 30
    assert conn.run(lambda: "redis", lambda: "memory") == "redis"
    assert conn.mode == "redis"


def test_memory_mode_without_redis_url(client):
    m = metrics(client)
    assert (m["cache_backend"], m["redis_connected"]) == ("memory", False)
    assert client.get("/health").json() == {"status": "ok", "redis": "disabled"}


# ---------- 3. Distributed rate limiter ----------
def test_redis_rate_limit_429_with_headers(client, redis_server):
    body = {"email": "x@example.com", "password": "wrong-pass"}
    for i in range(10):
        r = client.post("/api/v1/auth/login", json=body)
        assert r.status_code == 401
    assert redis_conn.client.zcard("shortpulse:ratelimit:login:testclient") == 10  # state lives in Redis
    r = client.post("/api/v1/auth/login", json=body)
    assert r.status_code == 429
    assert r.headers["X-RateLimit-Limit"] == "10"
    assert r.headers["X-RateLimit-Remaining"] == "0"
    assert 1 <= int(r.headers["Retry-After"]) <= 60
    assert redis_conn.client.zcard("shortpulse:ratelimit:login:testclient") == 10  # rejected hit not stored


def test_redis_rate_limit_success_headers(client, auth, redis_server):
    r = client.post("/api/v1/links", json={"url": "https://example.com"}, headers=auth)
    assert r.status_code == 201
    assert (r.headers["X-RateLimit-Limit"], r.headers["X-RateLimit-Remaining"]) == ("30", "29")


def test_limit_is_shared_between_instances(fake):
    conn = RedisConnection(fake)
    instance_a = FallbackRateLimiter("shared", limit=3, window_seconds=60, conn=conn)
    instance_b = FallbackRateLimiter("shared", limit=3, window_seconds=60, conn=conn)  # e.g. another worker
    assert [instance_a.hit("1.2.3.4").allowed, instance_b.hit("1.2.3.4").allowed, instance_a.hit("1.2.3.4").allowed] == [True] * 3
    blocked = instance_b.hit("1.2.3.4")
    assert not blocked.allowed and 0 < blocked.retry_after <= 60


def test_rate_limiter_falls_back_when_redis_is_down():
    server = fakeredis.FakeServer()
    server.connected = False
    limiter = FallbackRateLimiter("x", limit=2, window_seconds=60,
                                  conn=RedisConnection(fakeredis.FakeRedis(server=server)))
    assert [limiter.hit("ip").allowed for _ in range(3)] == [True, True, False]  # in-memory limits still apply
