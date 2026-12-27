import asyncio
import threading

import pytest

from app.cache import TTLLRUCache
from app.events import EventBroadcaster
from app.ua import parse_user_agent, referrer_domain


def test_lru_evicts_least_recently_used():
    c = TTLLRUCache(max_size=2, ttl_seconds=60)
    c.set("a", 1)
    c.set("b", 2)
    assert c.get("a") == 1  # a is now most recent
    c.set("c", 3)
    assert c.get("b") is None and c.get("a") == 1 and c.get("c") == 3
    assert c.stats()["evictions"] == 1


def test_ttl_expiry():
    now = [0.0]
    c = TTLLRUCache(max_size=10, ttl_seconds=5, clock=lambda: now[0])
    c.set("k", "v")
    now[0] = 4.9
    assert c.get("k") == "v"
    now[0] = 5.0
    assert c.get("k") is None
    assert c.stats() | {"backend": ""} == {"backend": "", "hits": 1, "misses": 1, "hit_rate": 0.5, "size": 0,
                                            "max_size": 10, "ttl_seconds": 5, "evictions": 0}


def test_delete_blocks_writes_only_briefly():
    now = [0.0]
    c = TTLLRUCache(max_size=10, ttl_seconds=60, clock=lambda: now[0])
    c.set("k", "old")
    c.delete("k")
    c.set("k", "old")  # 삭제 전에 읽은 값이 늦게 도착
    assert c.get("k") is None
    now[0] = 10
    c.set("k", "new")
    assert c.get("k") == "new"


def test_cache_thread_safety():
    c = TTLLRUCache(max_size=50, ttl_seconds=60)

    def worker(n: int) -> None:
        for i in range(2000):
            c.set(f"{n}-{i % 80}", i)
            c.get(f"{n}-{(i * 7) % 80}")

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    s = c.stats()
    assert s["size"] <= 50
    assert s["hits"] + s["misses"] == 8 * 2000


@pytest.mark.parametrize(
    ("ua", "expected"),
    [
        ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0", ("Desktop", "Edge", "Windows")),
        ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15", ("Desktop", "Safari", "macOS")),
        ("Mozilla/5.0 (iPad; CPU OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1", ("Tablet", "Safari", "iOS")),
        ("Mozilla/5.0 (Linux; Android 13; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36", ("Tablet", "Chrome", "Android")),
        ("Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/26.0 Chrome/122.0.0.0 Mobile Safari/537.36", ("Mobile", "Samsung Internet", "Android")),
        ("Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0", ("Desktop", "Firefox", "Linux")),
        ("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", ("Bot", "Other", "Other")),
        ("curl/8.4.0", ("Bot", "Other", "Other")),
        (None, ("Bot", "Other", "Other")),
    ],
)
def test_user_agent_parsing(ua, expected):
    assert parse_user_agent(ua) == expected


def test_referrer_domain():
    assert referrer_domain("https://www.google.com/search?q=1") == "google.com"
    assert referrer_domain("https://t.co/abc") == "t.co"
    assert referrer_domain(None) == referrer_domain("") == referrer_domain("not a url") == "Direct"


def test_broadcaster_fanout_and_backpressure():
    b = EventBroadcaster(queue_size=1)
    q1, q2 = b.subscribe(1), b.subscribe(1)
    assert b.subscriber_count == 2
    b.publish(1, {"n": 1})
    b.publish(1, {"n": 2})  # queue full -> dropped, must not raise
    assert q1.get_nowait() == q2.get_nowait() == {"n": 1}
    b.unsubscribe(1, q1)
    b.unsubscribe(1, q2)
    assert b.subscriber_count == 0
    asyncio.run(asyncio.sleep(0))  # queues are usable outside a running loop
