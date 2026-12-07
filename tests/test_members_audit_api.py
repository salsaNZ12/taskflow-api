"""Member management, password change and the audit log endpoint."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog
from tests.conftest import requires_db

pytestmark = requires_db

PASSWORD = "correct-horse-battery"
NEW_PASSWORD = "an-even-better-password"
Headers = dict[str, str]


async def register(client: AsyncClient, org: str, email: str) -> dict[str, Any]:
    response = await client.post(
        "/auth/register",
        json={
            "organization_name": org,
            "full_name": email.split("@")[0],
            "email": email,
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201
    return dict(response.json())


async def login_tokens(client: AsyncClient, email: str, password: str = PASSWORD) -> Any:
    return await client.post("/auth/login", data={"username": email, "password": password})


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> Headers:
    response = await login_tokens(client, email, password)
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def add_member(
    client: AsyncClient, admin: Headers, email: str, role: str = "member", **extra: Any
) -> dict[str, Any]:
    response = await client.post(
        "/members",
        json={
            "email": email,
            "full_name": email.split("@")[0],
            "password": PASSWORD,
            "role": role,
            **extra,
        },
        headers=admin,
    )
    assert response.status_code == 201, response.text
    return dict(response.json())


@pytest.fixture
async def admin(client: AsyncClient) -> Headers:
    await register(client, "Acme", "ana@acme.com")
    return await login(client, "ana@acme.com")


async def audit_actions(session: AsyncSession, entity_id: str) -> list[str]:
    rows = await session.scalars(
        select(AuditLog.action)
        .where(AuditLog.entity_id == uuid.UUID(entity_id))
        .order_by(AuditLog.id)
    )
    return list(rows.all())


# --- create and list members -------------------------------------------------------------


async def test_admin_creates_a_member_who_can_log_in(
    client: AsyncClient, db_session: AsyncSession, admin: Headers
) -> None:
    created = await add_member(client, admin, "  Mia@Acme.com ")

    assert created["email"] == "mia@acme.com"
    assert created["role"] == "member"
    assert created["is_active"] is True
    assert "password" not in created
    assert "hashed_password" not in created
    me = await client.get("/users/me", headers=await login(client, "mia@acme.com"))
    assert (
        me.json()["organization_id"]
        == (await client.get("/users/me", headers=admin)).json()["organization_id"]
    )
    assert await audit_actions(db_session, created["id"]) == ["member.create"]


@pytest.mark.parametrize("role", ["admin", "member", "viewer"])
async def test_member_can_be_created_with_any_role(
    client: AsyncClient, admin: Headers, role: str
) -> None:
    created = await add_member(client, admin, f"{role}@acme.com", role)
    assert created["role"] == role


async def test_create_member_rejects_duplicates_and_bad_input(
    client: AsyncClient, admin: Headers
) -> None:
    await add_member(client, admin, "mia@acme.com")
    await register(client, "Globex", "gus@globex.com")
    body = {"full_name": "X", "password": PASSWORD}

    same = await client.post("/members", json={"email": "MIA@acme.com", **body}, headers=admin)
    other_org = await client.post(
        "/members", json={"email": "gus@globex.com", **body}, headers=admin
    )
    assert same.status_code == 409
    assert other_org.status_code == 409

    weak = await client.post(
        "/members", json={"email": "a@b.com", "full_name": "X", "password": "short"}, headers=admin
    )
    bad_role = await client.post(
        "/members", json={"email": "a@b.com", "role": "root", **body}, headers=admin
    )
    bad_email = await client.post("/members", json={"email": "nope", **body}, headers=admin)
    assert weak.status_code == bad_role.status_code == bad_email.status_code == 422


async def test_only_admins_manage_members(client: AsyncClient, admin: Headers) -> None:
    member = await add_member(client, admin, "mia@acme.com", "member")
    await add_member(client, admin, "vic@acme.com", "viewer")
    others = [await login(client, "mia@acme.com"), await login(client, "vic@acme.com")]

    for headers in others:
        assert (await client.get("/members", headers=headers)).status_code == 403
        created = await client.post(
            "/members",
            json={"email": "z@acme.com", "full_name": "Z", "password": PASSWORD},
            headers=headers,
        )
        assert created.status_code == 403
        patched = await client.patch(
            f"/members/{member['id']}", json={"role": "viewer"}, headers=headers
        )
        assert patched.status_code == 403
    assert (await client.get("/members")).status_code == 401


async def test_list_members_is_scoped_and_paginated(client: AsyncClient, admin: Headers) -> None:
    for i in range(3):
        await add_member(client, admin, f"m{i}@acme.com")
    other = await register(client, "Globex", "gus@globex.com")

    seen: list[str] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get("/members", params=params, headers=admin)).json()
        seen += [u["email"] for u in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break

    assert sorted(seen) == ["ana@acme.com", "m0@acme.com", "m1@acme.com", "m2@acme.com"]
    assert other["email"] not in seen
    bad = await client.get("/members", params={"cursor": "###"}, headers=admin)
    assert bad.status_code == 400


# --- update members ----------------------------------------------------------------------


async def test_role_change_applies_immediately_and_is_audited(
    client: AsyncClient, db_session: AsyncSession, admin: Headers
) -> None:
    member = await add_member(client, admin, "mia@acme.com", "member")
    mia = await login(client, "mia@acme.com")

    response = await client.patch(
        f"/members/{member['id']}", json={"role": "viewer"}, headers=admin
    )

    assert response.status_code == 200
    assert response.json()["role"] == "viewer"
    assert (await client.get("/users/me", headers=mia)).json()["role"] == "viewer"
    assert await audit_actions(db_session, member["id"]) == ["member.create", "member.update"]
    entry = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "member.update").order_by(AuditLog.id.desc())
    )
    assert entry is not None
    assert entry.changes == {"role": {"from": "member", "to": "viewer"}}


async def test_noop_update_writes_no_audit_entry(
    client: AsyncClient, db_session: AsyncSession, admin: Headers
) -> None:
    member = await add_member(client, admin, "mia@acme.com", "member")
    response = await client.patch(
        f"/members/{member['id']}", json={"role": "member"}, headers=admin
    )
    assert response.status_code == 200
    assert await audit_actions(db_session, member["id"]) == ["member.create"]


async def test_deactivated_member_loses_access_everywhere(
    client: AsyncClient, admin: Headers
) -> None:
    member = await add_member(client, admin, "mia@acme.com")
    tokens = (await login_tokens(client, "mia@acme.com")).json()
    mia = {"Authorization": f"Bearer {tokens['access_token']}"}

    response = await client.patch(
        f"/members/{member['id']}", json={"is_active": False}, headers=admin
    )

    assert response.status_code == 200
    assert (await client.get("/users/me", headers=mia)).status_code == 401
    assert (await login_tokens(client, "mia@acme.com")).status_code == 401
    refresh = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 401

    await client.patch(f"/members/{member['id']}", json={"is_active": True}, headers=admin)
    assert (await login_tokens(client, "mia@acme.com")).status_code == 200


async def test_update_member_guards(client: AsyncClient, admin: Headers) -> None:
    me = (await client.get("/users/me", headers=admin)).json()
    member = await add_member(client, admin, "mia@acme.com")
    other = await register(client, "Globex", "gus@globex.com")

    own = await client.patch(f"/members/{me['id']}", json={"role": "viewer"}, headers=admin)
    own_status = await client.patch(
        f"/members/{me['id']}", json={"is_active": False}, headers=admin
    )
    assert own.status_code == own_status.status_code == 409

    foreign = await client.patch(f"/members/{other['id']}", json={"role": "viewer"}, headers=admin)
    unknown = await client.patch(f"/members/{uuid.uuid4()}", json={"role": "viewer"}, headers=admin)
    assert foreign.status_code == unknown.status_code == 404

    for body in ({"role": None}, {"is_active": None}, {"role": "root"}):
        bad = await client.patch(f"/members/{member['id']}", json=body, headers=admin)
        assert bad.status_code == 422, body


# --- change password ---------------------------------------------------------------------


async def test_change_password_revokes_sessions(
    client: AsyncClient, db_session: AsyncSession, admin: Headers
) -> None:
    member = await add_member(client, admin, "mia@acme.com")
    tokens = (await login_tokens(client, "mia@acme.com")).json()
    mia = {"Authorization": f"Bearer {tokens['access_token']}"}

    response = await client.post(
        "/users/me/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=mia,
    )

    assert response.status_code == 204
    assert (await login_tokens(client, "mia@acme.com", PASSWORD)).status_code == 401
    assert (await login_tokens(client, "mia@acme.com", NEW_PASSWORD)).status_code == 200
    refresh = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 401  # the old session cannot be extended
    assert "user.password_change" in await audit_actions(db_session, member["id"])


async def test_change_password_validates_input(client: AsyncClient, admin: Headers) -> None:
    wrong = await client.post(
        "/users/me/password",
        json={"current_password": "not-my-password", "new_password": NEW_PASSWORD},
        headers=admin,
    )
    short = await client.post(
        "/users/me/password",
        json={"current_password": PASSWORD, "new_password": "short"},
        headers=admin,
    )
    anonymous = await client.post(
        "/users/me/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    )
    assert wrong.status_code == 400
    assert short.status_code == 422
    assert anonymous.status_code == 401
    assert (await login_tokens(client, "ana@acme.com", PASSWORD)).status_code == 200  # unchanged


# --- audit log endpoint ------------------------------------------------------------------


async def test_audit_log_lists_changes_newest_first(client: AsyncClient, admin: Headers) -> None:
    me = (await client.get("/users/me", headers=admin)).json()
    project = (await client.post("/projects", json={"name": "Site"}, headers=admin)).json()
    await client.patch(f"/projects/{project['id']}", json={"name": "Site 2"}, headers=admin)

    page = (await client.get("/audit-logs", headers=admin)).json()

    assert [e["action"] for e in page["items"]] == ["project.update", "project.create"]
    assert page["items"][0]["changes"] == {"name": {"from": "Site", "to": "Site 2"}}
    assert page["items"][0]["actor_id"] == me["id"]
    assert page["next_cursor"] is None


async def test_audit_log_filters(client: AsyncClient, admin: Headers) -> None:
    me = (await client.get("/users/me", headers=admin)).json()
    project = (await client.post("/projects", json={"name": "Site"}, headers=admin)).json()
    member = await add_member(client, admin, "mia@acme.com")

    async def actions(**params: Any) -> list[str]:
        response = await client.get("/audit-logs", params=params, headers=admin)
        assert response.status_code == 200
        return [e["action"] for e in response.json()["items"]]

    assert await actions(entity_type="user") == ["member.create"]
    assert await actions(entity_type="project") == ["project.create"]
    assert await actions(entity_id=project["id"]) == ["project.create"]
    assert await actions(entity_id=member["id"]) == ["member.create"]
    assert sorted(await actions(actor_id=me["id"])) == ["member.create", "project.create"]
    assert await actions(entity_type="task") == []


async def test_audit_log_pagination(client: AsyncClient, admin: Headers) -> None:
    for i in range(5):
        await client.post("/projects", json={"name": f"P{i}"}, headers=admin)

    ids: list[int] = []
    sizes: list[int] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get("/audit-logs", params=params, headers=admin)).json()
        sizes.append(len(page["items"]))
        ids += [e["id"] for e in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break

    assert sizes == [2, 2, 1]
    assert ids == sorted(ids, reverse=True)
    assert len(set(ids)) == 5
    assert (
        await client.get("/audit-logs", params={"cursor": "x"}, headers=admin)
    ).status_code == 400
    assert (await client.get("/audit-logs", params={"limit": 0}, headers=admin)).status_code == 422


async def test_audit_log_is_admin_only_and_tenant_scoped(
    client: AsyncClient, admin: Headers
) -> None:
    await client.post("/projects", json={"name": "Secret"}, headers=admin)
    await add_member(client, admin, "mia@acme.com", "member")
    await register(client, "Globex", "gus@globex.com")

    assert (
        await client.get("/audit-logs", headers=await login(client, "mia@acme.com"))
    ).status_code == 403
    assert (await client.get("/audit-logs")).status_code == 401
    outsider = (
        await client.get("/audit-logs", headers=await login(client, "gus@globex.com"))
    ).json()
    assert outsider["items"] == []
