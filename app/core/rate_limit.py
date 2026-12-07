"""Fixed-limit, sliding-window rate limiting for the authentication endpoints.

State lives in process memory: simple and dependency-free, but each container keeps its own
counters, so with N containers behind a load balancer the effective limit is up to N times
higher. A shared store (Redis) is the upgrade path; see ADR-0006.
"""

import math
import time
from collections import deque
from functools import lru_cache

from fastapi import HTTPException, Request, status
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_ENVIRONMENTS = {"local", "test"}
_SWEEP_THRESHOLD = 10_000


class RateLimitSettings(BaseSettings):
    """Read from environment variables (RATE_LIMIT_*)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_prefix="RATE_LIMIT_")

    # Where the app runs. Shares the app's ENVIRONMENT variable (no RATE_LIMIT_ prefix).
    environment: str = Field(
        default="local", validation_alias=AliasChoices("ENVIRONMENT", "RATE_LIMIT_ENVIRONMENT")
    )
    # None = decide from the environment: on everywhere except local development and tests.
    enabled: bool | None = None
    auth_requests: int = 10
    window_seconds: int = 60
    # Only enable behind a proxy you control (e.g. an AWS ALB): the client address is then the
    # last X-Forwarded-For entry, which that proxy appended. Otherwise the header is spoofable.
    trust_proxy: bool = False

    @property
    def is_enabled(self) -> bool:
        if self.enabled is not None:
            return self.enabled
        return self.environment not in LOCAL_ENVIRONMENTS


@lru_cache
def get_rate_limit_settings() -> RateLimitSettings:
    return RateLimitSettings()


_hits: dict[str, deque[float]] = {}


def reset() -> None:
    """Forget all counters (used by tests)."""
    _hits.clear()


def client_ip(request: Request, *, trust_proxy: bool) -> str:
    if trust_proxy:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _sweep(now: float, window: float) -> None:
    for key in [k for k, q in _hits.items() if not q or now - q[-1] >= window]:
        del _hits[key]


async def rate_limit_auth(request: Request) -> None:
    """FastAPI dependency: at most ``auth_requests`` calls per window per client and path."""
    settings = get_rate_limit_settings()
    if not settings.is_enabled:
        return
    now = time.monotonic()
    window = float(settings.window_seconds)
    if len(_hits) > _SWEEP_THRESHOLD:
        _sweep(now, window)
    key = f"{client_ip(request, trust_proxy=settings.trust_proxy)}:{request.url.path}"
    hits = _hits.setdefault(key, deque())
    while hits and now - hits[0] >= window:
        hits.popleft()
    if len(hits) >= settings.auth_requests:
        retry_after = max(1, math.ceil(window - (now - hits[0])))
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )
    hits.append(now)
