"""Integration tests: RBAC, tenant isolation, Project/Task CRUD, audit log, optimistic locking."""

import uuid
from dataclasses import dataclass
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.core.security import hash_password
from app.models import AuditLog, Role, Task, User
from tests.conftest import requires_db

pytestmark = requires_db

PASSWORD = "correct-horse-battery"
Headers = dict[str, str]


@dataclass
class World:
    """Two tenants. Acme has an admin, a member and a viewer; Globex has one admin."""

    admin: Headers
    member: Headers
    viewer: Headers
    outsider: Headers
    admin_id: uuid.UUID
    member_id: uuid.UUID
    outsider_id: uuid.UUID
    org_id: uuid.UUID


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


async def login(client: AsyncClient, email: str) -> Headers:
    response = await client.post("/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def add_user(session: AsyncSession, org_id: uuid.UUID, email: str, role: Role) -> User:
    user = User(
        organization_id=org_id,
        email=email,
        hashed_password=hash_password(PASSWORD),
        full_name=email.split("@")[0],
        role=role,
    )
    session.add(user)
    await session.flush()
    return user


@pytest.fixture
async def world(client: AsyncClient, db_session: AsyncSession) -> World:
    admin = await register(client, "Acme", "ana@acme.com")
    org_id = uuid.UUID(admin["organization_id"])
    member = await add_user(db_session, org_id, "mia@acme.com", Role.MEMBER)
    await add_user(db_session, org_id, "vic@acme.com", Role.VIEWER)
    outsider = await register(client, "Globex", "gus@globex.com")
    return World(
        admin=await login(client, "ana@acme.com"),
        member=await login(client, "mia@acme.com"),
        viewer=await login(client, "vic@acme.com"),
        outsider=await login(client, "gus@globex.com"),
        admin_id=uuid.UUID(admin["id"]),
        member_id=member.id,
        outsider_id=uuid.UUID(outsider["id"]),
        org_id=org_id,
    )


async def new_project(
    client: AsyncClient, headers: Headers, name: str = "Website"
) -> dict[str, Any]:
    response = await client.post("/projects", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return dict(response.json())


async def new_task(
    client: AsyncClient, headers: Headers, project_id: str, title: str = "Write copy", **fields: Any
) -> dict[str, Any]:
    response = await client.post(
        f"/projects/{project_id}/tasks", json={"title": title, **fields}, headers=headers
    )
    assert response.status_code == 201, response.text
    return dict(response.json())


async def audit_entries(session: AsyncSession, entity_id: str) -> list[AuditLog]:
    result = await session.scalars(
        select(AuditLog).where(AuditLog.entity_id == uuid.UUID(entity_id)).order_by(AuditLog.id)
    )
    return list(result.all())


# --- authentication and RBAC ------------------------------------------------------------


async def test_endpoints_require_authentication(client: AsyncClient) -> None:
    for method, path in [
        ("GET", "/projects"),
        ("POST", "/projects"),
        ("GET", f"/projects/{uuid.uuid4()}/tasks"),
        ("GET", f"/tasks/{uuid.uuid4()}"),
        ("DELETE", f"/tasks/{uuid.uuid4()}"),
    ]:
        assert (await client.request(method, path)).status_code == 401, (method, path)


async def test_viewer_can_read_but_not_write(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(client, world.admin, project["id"])
    v = world.viewer

    assert (await client.get("/projects", headers=v)).status_code == 200
    assert (await client.get(f"/projects/{project['id']}", headers=v)).status_code == 200
    assert (await client.get(f"/projects/{project['id']}/tasks", headers=v)).status_code == 200
    assert (await client.get(f"/tasks/{task['id']}", headers=v)).status_code == 200

    assert (await client.post("/projects", json={"name": "X"}, headers=v)).status_code == 403
    created = await client.post(f"/projects/{project['id']}/tasks", json={"title": "x"}, headers=v)
    assert created.status_code == 403
    patched = await client.patch(
        f"/tasks/{task['id']}", json={"version": 1, "title": "y"}, headers=v
    )
    assert patched.status_code == 403
    assert (await client.delete(f"/tasks/{task['id']}", headers=v)).status_code == 403


async def test_member_manages_tasks_but_not_projects(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    m = world.member

    assert (await client.post("/projects", json={"name": "X"}, headers=m)).status_code == 403
    renamed = await client.patch(f"/projects/{project['id']}", json={"name": "Y"}, headers=m)
    assert renamed.status_code == 403

    task = await new_task(client, m, project["id"])
    patched = await client.patch(
        f"/tasks/{task['id']}", json={"version": 1, "status": "done"}, headers=m
    )
    assert patched.status_code == 200
    assert (await client.delete(f"/tasks/{task['id']}", headers=m)).status_code == 204


async def test_admin_can_manage_projects(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    response = await client.patch(
        f"/projects/{project['id']}", json={"description": "Marketing site"}, headers=world.admin
    )
    assert response.status_code == 200
    assert response.json()["description"] == "Marketing site"


async def test_role_change_takes_effect_immediately(
    client: AsyncClient, db_session: AsyncSession, world: World
) -> None:
    project = await new_project(client, world.admin)
    await new_task(client, world.member, project["id"])  # allowed as member

    member = await db_session.get(User, world.member_id)
    assert member is not None
    member.role = Role.VIEWER
    await db_session.flush()

    # Same access token, but the role is read from the database on every request.
    response = await client.post(
        f"/projects/{project['id']}/tasks", json={"title": "again"}, headers=world.member
    )
    assert response.status_code == 403


# --- tenant isolation -------------------------------------------------------------------


async def test_other_tenants_data_is_invisible(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(client, world.admin, project["id"])
    o = world.outsider

    assert (await client.get("/projects", headers=o)).json()["items"] == []
    assert (await client.get(f"/projects/{project['id']}", headers=o)).status_code == 404
    patch_project = await client.patch(f"/projects/{project['id']}", json={"name": "Z"}, headers=o)
    assert patch_project.status_code == 404
    assert (await client.get(f"/projects/{project['id']}/tasks", headers=o)).status_code == 404
    create = await client.post(f"/projects/{project['id']}/tasks", json={"title": "x"}, headers=o)
    assert create.status_code == 404
    assert (await client.get(f"/tasks/{task['id']}", headers=o)).status_code == 404
    patch_task = await client.patch(
        f"/tasks/{task['id']}", json={"version": 1, "title": "x"}, headers=o
    )
    assert patch_task.status_code == 404
    assert (await client.delete(f"/tasks/{task['id']}", headers=o)).status_code == 404


async def test_same_project_name_is_allowed_in_different_tenants(
    client: AsyncClient, world: World
) -> None:
    await new_project(client, world.admin, "Roadmap")
    await new_project(client, world.outsider, "Roadmap")


# --- projects ---------------------------------------------------------------------------


async def test_create_project_records_creator_and_audit(
    client: AsyncClient, db_session: AsyncSession, world: World
) -> None:
    project = await new_project(client, world.admin, "  Website  ")

    assert project["name"] == "Website"  # trimmed
    assert project["is_archived"] is False
    assert project["created_by_id"] == str(world.admin_id)
    entries = await audit_entries(db_session, project["id"])
    assert [e.action for e in entries] == ["project.create"]
    assert entries[0].actor_id == world.admin_id
    assert entries[0].organization_id == world.org_id


async def test_duplicate_project_name_returns_409(client: AsyncClient, world: World) -> None:
    await new_project(client, world.admin, "Website")
    response = await client.post("/projects", json={"name": "Website"}, headers=world.admin)
    assert response.status_code == 409


async def test_rename_to_existing_name_returns_409(client: AsyncClient, world: World) -> None:
    await new_project(client, world.admin, "A")
    b = await new_project(client, world.admin, "B")
    response = await client.patch(f"/projects/{b['id']}", json={"name": "A"}, headers=world.admin)
    assert response.status_code == 409


async def test_update_project_writes_a_diff_to_the_audit_log(
    client: AsyncClient, db_session: AsyncSession, world: World
) -> None:
    project = await new_project(client, world.admin, "Old")
    await client.patch(f"/projects/{project['id']}", json={"name": "New"}, headers=world.admin)

    entries = await audit_entries(db_session, project["id"])
    assert [e.action for e in entries] == ["project.create", "project.update"]
    assert entries[1].changes == {"name": {"from": "Old", "to": "New"}}


async def test_noop_project_update_writes_no_audit_entry(
    client: AsyncClient, db_session: AsyncSession, world: World
) -> None:
    project = await new_project(client, world.admin, "Same")
    response = await client.patch(
        f"/projects/{project['id']}", json={"name": "Same"}, headers=world.admin
    )
    assert response.status_code == 200
    assert len(await audit_entries(db_session, project["id"])) == 1


async def test_project_patch_rejects_null_name(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    response = await client.patch(
        f"/projects/{project['id']}", json={"name": None}, headers=world.admin
    )
    assert response.status_code == 422


async def test_archived_projects_are_hidden_unless_requested(
    client: AsyncClient, world: World
) -> None:
    keep = await new_project(client, world.admin, "Keep")
    old = await new_project(client, world.admin, "Old")
    await client.patch(f"/projects/{old['id']}", json={"is_archived": True}, headers=world.admin)

    default = (await client.get("/projects", headers=world.admin)).json()["items"]
    assert [p["id"] for p in default] == [keep["id"]]
    everything = (
        await client.get("/projects", params={"include_archived": True}, headers=world.admin)
    ).json()["items"]
    assert {p["id"] for p in everything} == {keep["id"], old["id"]}


async def test_project_pagination_walks_all_rows_without_duplicates(
    client: AsyncClient, world: World
) -> None:
    created = {(await new_project(client, world.admin, f"P{i}"))["id"] for i in range(5)}

    seen: list[str] = []
    sizes: list[int] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get("/projects", params=params, headers=world.admin)).json()
        sizes.append(len(page["items"]))
        seen += [p["id"] for p in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break

    assert sizes == [2, 2, 1]
    assert len(seen) == len(set(seen)) == 5
    assert set(seen) == created


async def test_pagination_rejects_bad_input(client: AsyncClient, world: World) -> None:
    bad_cursor = await client.get(
        "/projects", params={"cursor": "not-a-cursor"}, headers=world.admin
    )
    assert bad_cursor.status_code == 400
    assert (
        await client.get("/projects", params={"limit": 0}, headers=world.admin)
    ).status_code == 422
    too_big = await client.get("/projects", params={"limit": 101}, headers=world.admin)
    assert too_big.status_code == 422


# --- tasks ------------------------------------------------------------------------------


async def test_create_task_applies_defaults(
    client: AsyncClient, db_session: AsyncSession, world: World
) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(client, world.member, project["id"], title="  Write copy  ")

    assert task["title"] == "Write copy"
    assert task["status"] == "todo"
    assert task["priority"] == "medium"
    assert task["version"] == 1
    assert task["assignee_id"] is None
    assert task["created_by_id"] == str(world.member_id)
    assert [e.action for e in await audit_entries(db_session, task["id"])] == ["task.create"]


async def test_create_task_validates_input(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    url = f"/projects/{project['id']}/tasks"
    assert (await client.post(url, json={"title": "   "}, headers=world.admin)).status_code == 422
    bad_status = await client.post(url, json={"title": "x", "status": "nope"}, headers=world.admin)
    assert bad_status.status_code == 422


async def test_assignee_must_be_an_active_user_of_the_same_organization(
    client: AsyncClient, db_session: AsyncSession, world: World
) -> None:
    project = await new_project(client, world.admin)
    url = f"/projects/{project['id']}/tasks"

    ok = await client.post(
        url, json={"title": "x", "assignee_id": str(world.member_id)}, headers=world.admin
    )
    assert ok.status_code == 201
    assert ok.json()["assignee_id"] == str(world.member_id)

    foreign = await client.post(
        url, json={"title": "x", "assignee_id": str(world.outsider_id)}, headers=world.admin
    )
    assert foreign.status_code == 422
    unknown = await client.post(
        url, json={"title": "x", "assignee_id": str(uuid.uuid4())}, headers=world.admin
    )
    assert unknown.status_code == 422

    member = await db_session.get(User, world.member_id)
    assert member is not None
    member.is_active = False
    await db_session.flush()
    inactive = await client.post(
        url, json={"title": "x", "assignee_id": str(world.member_id)}, headers=world.admin
    )
    assert inactive.status_code == 422


async def test_list_tasks_filters(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    pid = project["id"]
    a = await new_task(client, world.admin, pid, "A", status="todo", priority="high")
    b = await new_task(
        client, world.admin, pid, "B", status="done", assignee_id=str(world.member_id)
    )
    c = await new_task(client, world.admin, pid, "C", status="todo", priority="low")
    url = f"/projects/{pid}/tasks"

    async def ids(**params: Any) -> set[str]:
        response = await client.get(url, params=params, headers=world.viewer)
        assert response.status_code == 200
        return {t["id"] for t in response.json()["items"]}

    assert await ids() == {a["id"], b["id"], c["id"]}
    assert await ids(status="todo") == {a["id"], c["id"]}
    assert await ids(priority="high") == {a["id"]}
    assert await ids(assignee_id=str(world.member_id)) == {b["id"]}
    assert await ids(status="todo", priority="low") == {c["id"]}
    bad = await client.get(url, params={"status": "nope"}, headers=world.viewer)
    assert bad.status_code == 422


async def test_task_pagination(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    created = {
        (await new_task(client, world.admin, project["id"], f"T{i}"))["id"] for i in range(5)
    }
    url = f"/projects/{project['id']}/tasks"

    seen: list[str] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get(url, params=params, headers=world.admin)).json()
        seen += [t["id"] for t in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break

    assert len(seen) == len(set(seen)) == 5
    assert set(seen) == created
    bad = await client.get(url, params={"cursor": "###"}, headers=world.admin)
    assert bad.status_code == 400


async def test_update_task_bumps_version_and_audits_the_diff(
    client: AsyncClient, db_session: AsyncSession, world: World
) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(client, world.admin, project["id"])

    response = await client.patch(
        f"/tasks/{task['id']}", json={"version": 1, "status": "in_progress"}, headers=world.member
    )
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"
    assert response.json()["version"] == 2
    entries = await audit_entries(db_session, task["id"])
    assert entries[-1].action == "task.update"
    assert entries[-1].changes == {"status": {"from": "todo", "to": "in_progress"}}
    assert entries[-1].actor_id == world.member_id


async def test_stale_version_returns_409_and_changes_nothing(
    client: AsyncClient, world: World
) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(client, world.admin, project["id"], "Original")
    url = f"/tasks/{task['id']}"
    first = await client.patch(
        url, json={"version": 1, "title": "Alice's edit"}, headers=world.admin
    )
    assert first.status_code == 200

    stale = await client.patch(
        url, json={"version": 1, "title": "Bob's edit"}, headers=world.member
    )

    assert stale.status_code == 409
    current = (await client.get(url, headers=world.admin)).json()
    assert current["title"] == "Alice's edit"
    assert current["version"] == 2


async def test_concurrent_write_detected_at_commit_returns_409(
    client: AsyncClient, db_session: AsyncSession, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A writer that slips in between our read and our commit is caught by the version column."""
    project = await new_project(client, world.admin)
    task = await new_task(client, world.admin, project["id"])
    original_commit = db_session.commit

    async def lose_the_race() -> None:
        raise StaleDataError

    monkeypatch.setattr(db_session, "commit", lose_the_race)
    response = await client.patch(
        f"/tasks/{task['id']}", json={"version": 1, "title": "Racing"}, headers=world.admin
    )
    monkeypatch.setattr(db_session, "commit", original_commit)

    assert response.status_code == 409
    current = (await client.get(f"/tasks/{task['id']}", headers=world.admin)).json()
    assert current["title"] == task["title"]
    assert current["version"] == 1


async def test_noop_task_update_does_not_bump_the_version(
    client: AsyncClient, db_session: AsyncSession, world: World
) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(client, world.admin, project["id"], status="todo")

    response = await client.patch(
        f"/tasks/{task['id']}", json={"version": 1, "status": "todo"}, headers=world.admin
    )

    assert response.status_code == 200
    assert response.json()["version"] == 1
    assert len(await audit_entries(db_session, task["id"])) == 1


async def test_patch_can_clear_nullable_fields_but_not_required_ones(
    client: AsyncClient, world: World
) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(
        client,
        world.admin,
        project["id"],
        due_date="2026-12-31",
        assignee_id=str(world.member_id),
    )
    url = f"/tasks/{task['id']}"

    cleared = await client.patch(
        url,
        json={"version": 1, "due_date": None, "assignee_id": None, "description": None},
        headers=world.admin,
    )
    assert cleared.status_code == 200
    assert cleared.json()["due_date"] is None
    assert cleared.json()["assignee_id"] is None

    for field in ("title", "status", "priority"):
        bad = await client.patch(url, json={"version": 2, field: None}, headers=world.admin)
        assert bad.status_code == 422, field
    missing_version = await client.patch(url, json={"title": "x"}, headers=world.admin)
    assert missing_version.status_code == 422


async def test_update_rejects_invalid_assignee(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(client, world.admin, project["id"])
    response = await client.patch(
        f"/tasks/{task['id']}",
        json={"version": 1, "assignee_id": str(world.outsider_id)},
        headers=world.admin,
    )
    assert response.status_code == 422


async def test_delete_is_soft_and_audited(
    client: AsyncClient, db_session: AsyncSession, world: World
) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(client, world.admin, project["id"])

    assert (await client.delete(f"/tasks/{task['id']}", headers=world.member)).status_code == 204

    assert (await client.get(f"/tasks/{task['id']}", headers=world.admin)).status_code == 404
    listing = await client.get(f"/projects/{project['id']}/tasks", headers=world.admin)
    assert listing.json()["items"] == []
    assert (await client.delete(f"/tasks/{task['id']}", headers=world.admin)).status_code == 404
    patched = await client.patch(
        f"/tasks/{task['id']}", json={"version": 2, "title": "zombie"}, headers=world.admin
    )
    assert patched.status_code == 404

    row = await db_session.get(Task, uuid.UUID(task["id"]))
    assert row is not None  # still in the database
    assert row.deleted_at is not None
    assert [e.action for e in await audit_entries(db_session, task["id"])] == [
        "task.create",
        "task.delete",
    ]


async def test_archived_project_is_read_only(client: AsyncClient, world: World) -> None:
    project = await new_project(client, world.admin)
    task = await new_task(client, world.admin, project["id"])
    await client.patch(
        f"/projects/{project['id']}", json={"is_archived": True}, headers=world.admin
    )

    create = await client.post(
        f"/projects/{project['id']}/tasks", json={"title": "x"}, headers=world.admin
    )
    assert create.status_code == 409
    update = await client.patch(
        f"/tasks/{task['id']}", json={"version": 1, "title": "y"}, headers=world.admin
    )
    assert update.status_code == 409
    assert (await client.delete(f"/tasks/{task['id']}", headers=world.admin)).status_code == 409
    assert (await client.get(f"/tasks/{task['id']}", headers=world.admin)).status_code == 200

    await client.patch(
        f"/projects/{project['id']}", json={"is_archived": False}, headers=world.admin
    )
    again = await client.patch(
        f"/tasks/{task['id']}", json={"version": 1, "title": "y"}, headers=world.admin
    )
    assert again.status_code == 200
