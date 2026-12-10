import json
import logging
from collections.abc import Iterator
from io import StringIO

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.logging import JsonFormatter, RequestLoggingMiddleware
from app.main import app


@pytest.fixture
def log_output() -> Iterator[StringIO]:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app")
    logger.addHandler(handler)
    yield stream
    logger.removeHandler(handler)


def entries(stream: StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def client_for(target: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=target), base_url="http://test")


async def test_request_is_logged_with_the_id_returned_to_the_client(
    log_output: StringIO,
) -> None:
    async with client_for(app) as client:
        response = await client.get("/openapi.json")

    [entry] = entries(log_output)
    assert entry["request_id"] == response.headers["X-Request-ID"]
    assert (entry["method"], entry["path"], entry["status"]) == ("GET", "/openapi.json", 200)
    assert isinstance(entry["duration_ms"], float)


async def test_valid_client_id_is_kept() -> None:
    async with client_for(app) as client:
        response = await client.get("/health", headers={"X-Request-ID": "abc-123"})

    assert response.headers["X-Request-ID"] == "abc-123"


@pytest.mark.parametrize("bad", ["has space", "x" * 65, '{"injected": true}'])
async def test_unsafe_client_id_is_replaced(bad: str) -> None:
    async with client_for(app) as client:
        response = await client.get("/health", headers={"X-Request-ID": bad})

    assert response.headers["X-Request-ID"] != bad


async def test_query_string_and_authorization_are_not_logged(log_output: StringIO) -> None:
    async with client_for(app) as client:
        await client.get(
            "/nowhere?token=secret-in-query", headers={"Authorization": "Bearer secret-header"}
        )

    assert "/nowhere" in log_output.getvalue()
    assert "secret" not in log_output.getvalue()


async def test_successful_health_checks_are_not_logged(log_output: StringIO) -> None:
    async with client_for(app) as client:
        await client.get("/health")

    assert log_output.getvalue() == ""


async def test_unhandled_error_is_logged_and_answers_500_with_the_id(
    log_output: StringIO,
) -> None:
    failing = FastAPI()
    failing.add_middleware(RequestLoggingMiddleware)

    @failing.get("/boom")
    async def boom() -> None:
        raise RuntimeError("kaboom")

    async with client_for(failing) as client:
        response = await client.get("/boom")

    assert response.status_code == 500
    error, summary = entries(log_output)
    assert "kaboom" in str(error["exception"])
    assert error["request_id"] == summary["request_id"] == response.headers["X-Request-ID"]
    assert summary["status"] == 500
