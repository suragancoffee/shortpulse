from tests.conftest import register


def test_register_login_me(client):
    headers = register(client, "Jane@Example.com")
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "jane@example.com"  # normalised

    r = client.post("/api/v1/auth/login", json={"email": "jane@example.com", "password": "Passw0rd!"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"


def test_duplicate_email_conflict(client):
    register(client)
    r = client.post("/api/v1/auth/register", json={"email": "jane@example.com", "password": "Passw0rd!", "name": "J"})
    assert r.status_code == 409


def test_wrong_password_and_unknown_user_same_error(client):
    register(client)
    a = client.post("/api/v1/auth/login", json={"email": "jane@example.com", "password": "nope-nope"})
    b = client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_register_validation(client):
    assert client.post("/api/v1/auth/register", json={"email": "bad", "password": "Passw0rd!", "name": "J"}).status_code == 422
    assert client.post("/api/v1/auth/register", json={"email": "a@b.co", "password": "short", "name": "J"}).status_code == 422


def test_protected_routes_require_token(client):
    assert client.get("/api/v1/links").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/api/v1/analytics/overview").status_code == 401
    assert client.get("/api/v1/analytics/stream", params={"token": "garbage"}).status_code == 401


def test_password_is_hashed(client):
    from app.database import SessionLocal
    from app.models import User

    register(client)
    with SessionLocal() as db:
        user = db.query(User).one()
    assert user.password_hash.startswith("pbkdf2_sha256$")
    assert "Passw0rd!" not in user.password_hash


def test_secret_key_has_no_public_default(monkeypatch):
    from app.config import _secret_key

    monkeypatch.delenv("SECRET_KEY", raising=False)
    a, b = _secret_key(), _secret_key()
    assert a != b and len(a) >= 32  # random per process, never a fixed value from the repo
    monkeypatch.setenv("SECRET_KEY", "   ")
    assert _secret_key() != "   "  # blank counts as unset (docker-compose passes "")
    monkeypatch.setenv("SECRET_KEY", "my-real-secret")
    assert _secret_key() == "my-real-secret"


def test_token_signed_with_old_public_default_is_rejected(client):
    import jwt

    register(client)  # user id 1 exists, so only the signature can reject the token
    forged = jwt.encode({"sub": "1"}, "dev-secret-change-me-in-production", algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
