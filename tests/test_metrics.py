from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from prometheus_client import REGISTRY

from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.main import app

TOKEN = "metrics-token-for-tests"


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


def count(method: str, route: str, status: str) -> float:
    labels = {"method": method, "route": route, "status": status}
    return REGISTRY.get_sample_value("http_requests_total", labels) or 0.0


def use_production(metrics_token: str | None) -> None:
    settings = Settings(environment="production", jwt_secret="x" * 32, metrics_token=metrics_token)
    app.dependency_overrides[get_settings] = lambda: settings


async def test_requests_are_counted_by_route_template(client: AsyncClient) -> None:
    app.dependency_overrides[get_session] = lambda: AsyncMock()
    task = "00000000-0000-0000-0000-000000000000"
    before = count("GET", "/tasks/{task_id}", "401")

    await client.get(f"/tasks/{task}")

    assert count("GET", "/tasks/{task_id}", "401") == before + 1
    body = (await client.get("/metrics")).text
    assert 'route="/tasks/{task_id}"' in body
    assert "http_request_duration_seconds_bucket" in body
    assert task not in body


async def test_unknown_paths_and_methods_share_one_label(client: AsyncClient) -> None:
    before = count("OTHER", "unmatched", "404")

    await client.request("BREW", "/no-such-path-1")
    await client.request("BREW", "/no-such-path-2")

    assert count("OTHER", "unmatched", "404") == before + 2
    assert "no-such-path" not in (await client.get("/metrics")).text


async def test_health_checks_are_not_counted(client: AsyncClient) -> None:
    await client.get("/health")

    assert count("GET", "/health", "200") == 0


async def test_hidden_in_production_without_a_token(client: AsyncClient) -> None:
    use_production(None)

    assert (await client.get("/metrics")).status_code == 404


@pytest.mark.parametrize("header", ["", "Bearer wrong", TOKEN])
async def test_production_rejects_a_missing_or_wrong_token(
    client: AsyncClient, header: str
) -> None:
    use_production(TOKEN)

    response = await client.get("/metrics", headers={"Authorization": header})

    assert response.status_code == 401


async def test_production_accepts_the_token(client: AsyncClient) -> None:
    use_production(TOKEN)

    response = await client.get("/metrics", headers={"Authorization": f"Bearer {TOKEN}"})

    assert response.status_code == 200
