from datetime import UTC, datetime, timedelta

import pytest

from app import base62
from tests.conftest import register


def test_create_generates_base62_code(make_link):
    link = make_link(title="Example")
    assert len(link["short_code"]) == base62.CODE_LENGTH
    assert all(c in base62.ALPHABET for c in link["short_code"])
    assert link["short_url"].endswith(f"/r/{link['short_code']}")
    assert link["status"] == "active" and link["click_count"] == 0 and not link["is_custom"]


def test_base62_roundtrip():
    for n in (0, 1, 61, 62, 3843, 10**12):
        assert base62.decode(base62.encode(n)) == n
    assert base62.encode(61) == "Z" and base62.encode(62) == "10"


def test_code_collision_is_retried(client, auth, make_link, monkeypatch):
    make_link(alias="taken01")
    codes = iter(["taken01", "taken01", "fresh01"])
    monkeypatch.setattr("app.routers.links.random_code", lambda: next(codes))
    r = client.post("/api/v1/links", json={"url": "https://example.com"}, headers=auth)
    assert r.status_code == 201
    assert r.json()["short_code"] == "fresh01"


def test_custom_alias_and_conflict(client, auth, make_link):
    assert make_link(alias="my-link")["is_custom"] is True
    r = client.post("/api/v1/links", json={"url": "https://example.com", "alias": "my-link"}, headers=auth)
    assert r.status_code == 409


@pytest.mark.parametrize("alias", ["api", "docs", "redoc", "health", "r", "auth", "API"])
def test_reserved_aliases_blocked(client, auth, alias):
    r = client.post("/api/v1/links", json={"url": "https://example.com", "alias": alias}, headers=auth)
    assert r.status_code == 422
    assert "reserved" in r.text


@pytest.mark.parametrize("alias", ["ab", "-start", "has space", "x" * 33, "slash/no", "한글별칭"])
def test_invalid_alias_format(client, auth, alias):
    r = client.post("/api/v1/links", json={"url": "https://example.com", "alias": alias}, headers=auth)
    assert r.status_code == 422


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "javascript:alert(1)",
        "example.com",
        "http://localhost:8000/admin",
        "http://api.localhost/",
        "http://127.0.0.1/",
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://172.16.0.1/",
        "http://169.254.169.254/latest/meta-data/",  # cloud metadata endpoint
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://2130706433/",  # decimal 127.0.0.1
        "http://0x7f000001/",
        "http://0.0.0.0/",
        "http://user:pass@example.com/",
        "http://intranet/",
        "https://printer.local/",
    ],
)
def test_ssrf_and_bad_urls_rejected(client, auth, url):
    r = client.post("/api/v1/links", json={"url": url}, headers=auth)
    assert r.status_code == 422, url


def test_public_ip_allowed(make_link):
    assert make_link(url="http://8.8.8.8/")["original_url"] == "http://8.8.8.8/"


def test_past_expiry_rejected(client, auth):
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    r = client.post("/api/v1/links", json={"url": "https://example.com", "expires_at": past}, headers=auth)
    assert r.status_code == 422


def test_list_search_filter_sort(client, auth, make_link):
    a = make_link(title="Alpha docs", alias="alpha")
    b = make_link(title="Beta", alias="beta")
    client.patch(f"/api/v1/links/{b['id']}", json={"is_active": False}, headers=auth)
    client.get("/r/alpha")

    def codes(**params):
        return [x["short_code"] for x in client.get("/api/v1/links", params=params, headers=auth).json()]

    assert codes() == ["beta", "alpha"]  # newest first
    assert codes(q="ALPHA") == ["alpha"]
    assert codes(status="active") == ["alpha"]
    assert codes(status="inactive") == ["beta"]
    assert codes(sort="clicks")[0] == "alpha"
    assert client.get(f"/api/v1/links/{a['id']}", headers=auth).json()["click_count"] == 1


def test_other_users_links_are_invisible(client, auth, make_link):
    link = make_link()
    other = register(client, "other@example.com")
    assert client.get(f"/api/v1/links/{link['id']}", headers=other).status_code == 404
    assert client.patch(f"/api/v1/links/{link['id']}", json={"title": "x"}, headers=other).status_code == 404
    assert client.delete(f"/api/v1/links/{link['id']}", headers=other).status_code == 404
    assert client.get("/api/v1/links", headers=other).json() == []


def test_update_and_delete(client, auth, make_link):
    link = make_link()
    r = client.patch(f"/api/v1/links/{link['id']}", json={"title": "New", "url": "https://example.org"}, headers=auth)
    assert r.json()["title"] == "New" and r.json()["original_url"] == "https://example.org"
    assert client.patch(f"/api/v1/links/{link['id']}", json={"url": "http://127.0.0.1"}, headers=auth).status_code == 422
    assert client.delete(f"/api/v1/links/{link['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/v1/links/{link['id']}", headers=auth).status_code == 404
