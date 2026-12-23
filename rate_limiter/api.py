import os
from contextlib import asynccontextmanager
from math import ceil
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from redis import Redis

from .policies import POLICIES
from .storage import MemoryStore, RedisStore, StorageUnavailable


def create_app(limit=None, window_seconds=None, redis_url=None):
    limit = int(os.getenv("RATE_LIMIT", "5")) if limit is None else limit
    seconds = int(os.getenv("WINDOW_SECONDS", "10")) if window_seconds is None else window_seconds
    if not 1 <= limit <= 10000 or not 1 <= seconds <= 86400:
        raise ValueError("RATE_LIMIT must be 1–10000 and WINDOW_SECONDS 1–86400")
    url = os.getenv("REDIS_URL") if redis_url is None else redis_url
    client = Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1) if url else None
    store = RedisStore(client, limit, seconds * 1000) if client else MemoryStore(limit, seconds * 1000)

    @asynccontextmanager
    async def lifespan(app):
        yield
        if client:
            client.close()

    app = FastAPI(title="API Rate Limiter", lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"status": "healthy"}

    @app.get("/config")
    def config():
        return {"limit": limit, "window_seconds": seconds, "policies": list(POLICIES),
                "storage": "redis" if client else "memory"}

    @app.post("/check/{policy}", responses={429: {"description": "Quota exhausted"},
                                           503: {"description": "Quota storage unavailable"}})
    def check(
        request: Request,
        policy: Literal["fixed-window", "sliding-log", "sliding-counter", "token-bucket", "leaky-bucket"],
        scope: Literal["ip", "user"] = "ip",
        x_user_id: Annotated[str | None, Header(pattern=r"^[A-Za-z0-9_-]{1,64}$")] = None,
    ):
        """Consume one request. For user scope, provide a demo identity in X-User-ID."""
        if scope == "user" and not x_user_id:
            raise HTTPException(422, "Provide X-User-ID for user scope")
        identity = x_user_id if scope == "user" else request.client.host
        try:
            result = store.check(policy, f"{scope}:{identity}")
        except StorageUnavailable as exc:
            raise HTTPException(503, "Quota storage unavailable") from exc

        headers = {"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": str(result.remaining),
                   "Cache-Control": "no-store"}
        if not result.allowed:
            headers["Retry-After"] = str(ceil(result.retry_ms / 1000))
        return JSONResponse(
            {"allowed": result.allowed, "remaining": result.remaining,
             "retry_after_ms": result.retry_ms, "policy": policy, "scope": scope},
            status_code=200 if result.allowed else 429, headers=headers,
        )

    return app
