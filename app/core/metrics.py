"""Prometheus metrics and the endpoint that exposes them. See ADR-0010."""

import secrets
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import LOCAL_ENVIRONMENTS, Settings, get_settings

REQUESTS = Counter("http_requests_total", "HTTP requests handled.", ["method", "route", "status"])
DURATION = Histogram(
    "http_request_duration_seconds", "Time to handle an HTTP request.", ["method", "route"]
)

# Probes and scrapes arrive constantly and would flatter latency and error ratios.
_IGNORED_PATHS = {"/health", "/metrics"}
_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}

router = APIRouter()


class MetricsMiddleware:
    """Count requests and time them, labelled by route template, never by raw path."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in _IGNORED_PATHS:
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        status_code = 500

        async def capture_status(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        finally:
            # Labels must have few possible values: ids and made-up paths or methods from
            # clients would otherwise create a new time series each.
            method = scope["method"] if scope["method"] in _METHODS else "OTHER"
            route = getattr(scope.get("route"), "path", "unmatched")
            REQUESTS.labels(method, route, str(status_code)).inc()
            DURATION.labels(method, route).observe(time.perf_counter() - started)


@router.get("/metrics", include_in_schema=False)
async def metrics(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str, Header()] = "",
) -> Response:
    """Open in local development. Elsewhere it needs METRICS_TOKEN, and is hidden without one."""
    if settings.environment not in LOCAL_ENVIRONMENTS:
        if not settings.metrics_token:
            raise HTTPException(status.HTTP_404_NOT_FOUND)
        expected = f"Bearer {settings.metrics_token}"
        if not secrets.compare_digest(authorization.encode(), expected.encode()):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, headers={"WWW-Authenticate": "Bearer"}
            )
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
