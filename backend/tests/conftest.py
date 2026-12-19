import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SEED_DEMO"] = "false"
os.environ["REDIS_URL"] = ""  # tests opt in to Redis explicitly via fakeredis

import fakeredis  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.cache import link_cache  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import ALL_LIMITERS  # noqa: E402
from app.redis_conn import redis_conn  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_state():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    redis_conn.reset()
    link_cache.clear()
    for limiter in ALL_LIMITERS:
        limiter.reset()
    yield
    redis_conn.reset()


@pytest.fixture
def redis_server(monkeypatch) -> fakeredis.FakeServer:
    """Points the app's shared Redis connection at an in-process fake Redis.
    Set `server.connected = False` to simulate an outage."""
    server = fakeredis.FakeServer()
    monkeypatch.setattr(redis_conn, "client", fakeredis.FakeRedis(server=server, decode_responses=True))
    monkeypatch.setattr(redis_conn, "retry_seconds", 0)  # probe Redis again on the very next call
    return server


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def register(client: TestClient, email: str = "jane@example.com") -> dict[str, str]:
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "Passw0rd!", "name": "Jane"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client) -> dict[str, str]:
    return register(client)


@pytest.fixture
def make_link(client, auth):
    def _make(**body):
        body.setdefault("url", "https://example.com/page")
        r = client.post("/api/v1/links", json=body, headers=auth)
        assert r.status_code == 201, r.text
        return r.json()

    return _make
