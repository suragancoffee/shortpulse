import logging
import os
import secrets

log = logging.getLogger(__name__)


def _secret_key() -> str:
    """Never fall back to a fixed default: this repo is public, so a known key would let anyone forge
    login tokens and reverse the stored IP hashes. Unset -> a random key for this process only."""
    key = os.getenv("SECRET_KEY", "").strip()
    if key:
        return key
    log.warning(
        "SECRET_KEY is not set: using a random key for this process. Logins reset on restart and "
        "instances will not accept each other's tokens; set SECRET_KEY for any shared or persistent deployment."
    )
    return secrets.token_urlsafe(32)


def _bool(name: str, default: str) -> bool:
    return os.getenv(name, default).lower() in {"1", "true", "yes"}


class Settings:
    """Environment-driven settings. Read once at import; tests set env vars before importing the app."""

    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./shortpulse.db")
    secret_key: str = _secret_key()
    access_token_minutes: int = int(os.getenv("ACCESS_TOKEN_MINUTES", "1440"))
    public_base_url: str = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")
    cors_origins: list[str] = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    seed_demo: bool = _bool("SEED_DEMO", "true")
    cache_max_size: int = int(os.getenv("CACHE_MAX_SIZE", "1024"))
    cache_ttl_seconds: float = float(os.getenv("CACHE_TTL_SECONDS", "300"))
    # Empty = in-memory cache and rate limiter only (single process). Set it to share them across instances.
    redis_url: str = os.getenv("REDIS_URL", "")


settings = Settings()
