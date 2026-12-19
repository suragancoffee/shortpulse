import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import Base, SessionLocal, engine
from .redis_conn import redis_conn
from .routers import analytics, auth, links, redirect, system
from .seed import seed_demo

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # shortcut: create_all instead of migrations; add Alembic once the schema needs to evolve in production.
    Base.metadata.create_all(engine)
    if settings.seed_demo:
        with SessionLocal() as db:
            seed_demo(db)
    if redis_conn.client is not None:
        redis_conn.ping()  # sets the initial mode; a failure only logs a warning and starts in fallback
    yield


app = FastAPI(
    title="ShortPulse API",
    version="1.0.0",
    description=(
        "URL shortener with real-time traffic analytics.\n\n"
        "* **Redirects** are served from a thread-safe TTL LRU cache; clicks are logged after the response via "
        "`BackgroundTasks` and broadcast over **SSE**.\n"
        "* **Auth**: `POST /api/v1/auth/login` → paste the `access_token` into *Authorize*. "
        "Demo: `demo@shortpulse.dev` / `Demo1234!`."
    ),
    lifespan=lifespan,
    openapi_tags=[
        {"name": "auth", "description": "Registration, login (JWT) and the current user."},
        {"name": "links", "description": "Create, list, update and delete short links."},
        {"name": "redirect", "description": "Public short-link redirect with async click logging."},
        {"name": "analytics", "description": "Aggregated traffic analytics and the real-time SSE stream."},
        {"name": "system", "description": "Health check and runtime metrics."},
    ],
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-RateLimit-Limit", "X-RateLimit-Remaining", "Retry-After"],
)
for module in (auth, links, analytics, redirect, system):
    app.include_router(module.router)
