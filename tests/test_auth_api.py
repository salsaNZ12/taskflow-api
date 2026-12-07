from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.main import app
from app.models import Organization, RefreshToken, User
from tests.conftest import requires_db

pytestmark = requires_db

PASSWORD = "correct-horse-battery"


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    app.dependency_overrides[get_session] = lambda: db_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


def registration(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "organization_name": "Acme Inc",
        "full_name": "Ana Admin",
        "email": "ana@acme.com",
        "password": PASSWORD,
    }
    body.update(overrides)
    return body


async def login(client: AsyncClient, email: str = "ana@acme.com", password: str = PASSWORD) -> Any:
    return await client.post("/auth/login", data={"username": email, "password": password})


async def register_and_login(client: AsyncClient) -> dict[str, Any]:
    assert (await client.post("/auth/register", json=registration())).status_code == 201
    response = await login(client)
    assert response.status_code == 200
    return dict(response.json())


# --- register -------------------------------------------------------------------------


async def test_register_creates_organization_and_admin(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await client.post("/auth/register", json=registration())

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "ana@acme.com"
    assert body["role"] == "admin"
    assert "password" not in body
    assert "hashed_password" not in body
    org = await db_session.scalar(select(Organization).where(Organization.slug == "acme-inc"))
    assert org is not None
    assert str(org.id) == body["organization_id"]


async def test_register_stores_a_hash_not_the_password(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await client.post("/auth/register", json=registration())
    user = await db_session.scalar(select(User).where(User.email == "ana@acme.com"))
    assert user is not None
    assert user.hashed_password.startswith("$argon2")
    assert PASSWORD not in user.hashed_password


async def test_register_rejects_duplicate_email_case_insensitively(client: AsyncClient) -> None:
    await client.post("/auth/register", json=registration())
    response = await client.post("/auth/register", json=registration(email="ANA@acme.com"))
    assert response.status_code == 409


async def test_register_rejects_short_password(client: AsyncClient) -> None:
    response = await client.post("/auth/register", json=registration(password="short"))
    assert response.status_code == 422


async def test_register_rejects_invalid_email(client: AsyncClient) -> None:
    response = await client.post("/auth/register", json=registration(email="not-an-email"))
    assert response.status_code == 422


async def test_same_organization_name_gets_distinct_slugs(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await client.post("/auth/register", json=registration())
    await client.post("/auth/register", json=registration(email="bob@other.com"))
    slugs = (await db_session.scalars(select(Organization.slug))).all()
    assert len(slugs) == len(set(slugs)) == 2


# --- login ----------------------------------------------------------------------------


async def test_login_returns_token_pair(client: AsyncClient) -> None:
    await client.post("/auth/register", json=registration())
    response = await login(client)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["access_token"] and body["refresh_token"]


async def test_login_is_case_insensitive_on_email(client: AsyncClient) -> None:
    await client.post("/auth/register", json=registration())
    assert (await login(client, email="ANA@Acme.com")).status_code == 200


async def test_wrong_password_and_unknown_email_look_identical(client: AsyncClient) -> None:
    await client.post("/auth/register", json=registration())
    wrong_password = await login(client, password="not-the-password")
    unknown_email = await login(client, email="nobody@acme.com")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


async def test_inactive_user_cannot_login(client: AsyncClient, db_session: AsyncSession) -> None:
    await client.post("/auth/register", json=registration())
    await db_session.execute(update(User).values(is_active=False))
    await db_session.commit()

    assert (await login(client)).status_code == 401


# --- current user ---------------------------------------------------------------------


async def test_me_returns_the_logged_in_user(client: AsyncClient) -> None:
    tokens = await register_and_login(client)
    response = await client.get(
        "/users/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert response.status_code == 200
    assert response.json()["email"] == "ana@acme.com"


async def test_me_requires_a_token(client: AsyncClient) -> None:
    response = await client.get("/users/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_me_rejects_a_refresh_token(client: AsyncClient) -> None:
    tokens = await register_and_login(client)
    response = await client.get(
        "/users/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"}
    )
    assert response.status_code == 401


async def test_me_rejects_garbage_token(client: AsyncClient) -> None:
    response = await client.get("/users/me", headers={"Authorization": "Bearer nonsense"})
    assert response.status_code == 401


# --- refresh rotation -----------------------------------------------------------------


async def test_refresh_returns_new_working_pair(client: AsyncClient) -> None:
    tokens = await register_and_login(client)
    response = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})

    assert response.status_code == 200
    new = response.json()
    assert new["refresh_token"] != tokens["refresh_token"]
    me = await client.get("/users/me", headers={"Authorization": f"Bearer {new['access_token']}"})
    assert me.status_code == 200


async def test_reusing_a_rotated_refresh_token_revokes_the_whole_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tokens = await register_and_login(client)
    rotated = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    newest = rotated.json()["refresh_token"]

    # An attacker replays the old, already-used token.
    replay = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert replay.status_code == 401

    # The legitimate newest token is now revoked too, forcing a fresh login.
    assert (await client.post("/auth/refresh", json={"refresh_token": newest})).status_code == 401
    active = await db_session.scalars(select(RefreshToken).where(RefreshToken.revoked_at.is_(None)))
    assert active.all() == []


async def test_refresh_rejects_access_token_and_garbage(client: AsyncClient) -> None:
    tokens = await register_and_login(client)
    for bad in (tokens["access_token"], "garbage"):
        response = await client.post("/auth/refresh", json={"refresh_token": bad})
        assert response.status_code == 401


async def test_expired_refresh_token_is_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    from datetime import UTC, datetime, timedelta

    tokens = await register_and_login(client)
    await db_session.execute(
        update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await db_session.commit()

    response = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401


# --- logout ---------------------------------------------------------------------------


async def test_logout_revokes_the_refresh_token(client: AsyncClient) -> None:
    tokens = await register_and_login(client)
    logout = await client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert logout.status_code == 204

    response = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401


async def test_logout_is_idempotent_and_ignores_garbage(client: AsyncClient) -> None:
    assert (await client.post("/auth/logout", json={"refresh_token": "garbage"})).status_code == 204
