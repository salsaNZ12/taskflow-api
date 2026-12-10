import asyncio
import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.session import get_session
from app.main import app
from app.models import Organization, RefreshToken, User
from tests.conftest import requires_db

pytestmark = requires_db

PASSWORD = "correct-horse-battery"
BLOCKED_QUERIES = text(
    "SELECT count(*) FROM pg_stat_activity "
    "WHERE datname = current_database() AND wait_event_type = 'Lock'"
)


async def wait_until_blocked(url: str, count: int) -> None:
    """Return once ``count`` queries of the test database are waiting for a lock."""
    engine = create_async_engine(url, isolation_level="AUTOCOMMIT")
    async with engine.connect() as conn:
        async with asyncio.timeout(10):
            while (await conn.scalar(BLOCKED_QUERIES) or 0) < count:
                await asyncio.sleep(0.05)
    await engine.dispose()


@pytest.fixture
async def concurrent_client(migrated_database: str) -> AsyncIterator[tuple[AsyncClient, str]]:
    """Unlike ``client``, every request gets its own connection and really commits."""
    engine = create_async_engine(migrated_database)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def real_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = real_session
    email = f"race-{uuid.uuid4().hex}@example.com"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, email
    app.dependency_overrides.clear()
    async with sessions() as session:
        org = select(User.organization_id).where(User.email == email)
        await session.execute(delete(Organization).where(Organization.id.in_(org)))
        await session.commit()
    await engine.dispose()


async def test_simultaneous_refresh_with_one_token_succeeds_only_once(
    concurrent_client: tuple[AsyncClient, str], migrated_database: str
) -> None:
    client, email = concurrent_client
    registration = {
        "organization_name": "Race Inc",
        "full_name": "Rae Racer",
        "email": email,
        "password": PASSWORD,
    }
    assert (await client.post("/auth/register", json=registration)).status_code == 201
    login = await client.post("/auth/login", data={"username": email, "password": PASSWORD})
    body = {"refresh_token": login.json()["refresh_token"]}

    # Hold a lock on the token row so that both requests are in flight at the same time;
    # without this they usually run one after the other and the test proves nothing.
    engine = create_async_engine(migrated_database)
    async with engine.connect() as blocker:
        await blocker.execute(
            select(RefreshToken.id)
            .join(User, User.id == RefreshToken.user_id)
            .where(User.email == email)
            .with_for_update(of=RefreshToken)
        )
        requests = [asyncio.create_task(client.post("/auth/refresh", json=body)) for _ in range(2)]
        await wait_until_blocked(migrated_database, 2)
        await blocker.rollback()  # release: both requests continue
        responses = await asyncio.gather(*requests)
    await engine.dispose()

    assert sorted(r.status_code for r in responses) == [200, 401]
    # The second use counts as theft, so the pair issued to the first request is revoked too.
    winner = next(r for r in responses if r.status_code == 200)
    again = await client.post(
        "/auth/refresh", json={"refresh_token": winner.json()["refresh_token"]}
    )
    assert again.status_code == 401
