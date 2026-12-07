import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.models import (
    AuditLog,
    Organization,
    Project,
    Role,
    Task,
    TaskPriority,
    TaskStatus,
    User,
)
from tests.conftest import requires_db

pytestmark = requires_db


async def make_org(session: AsyncSession, slug: str = "acme") -> Organization:
    org = Organization(name=slug.title(), slug=slug)
    session.add(org)
    await session.flush()
    return org


async def make_user(session: AsyncSession, org: Organization, email: str = "ana@acme.test") -> User:
    user = User(organization_id=org.id, email=email, hashed_password="hash", full_name="Ana")
    session.add(user)
    await session.flush()
    return user


async def make_project(session: AsyncSession, org: Organization, name: str = "Website") -> Project:
    project = Project(organization_id=org.id, name=name)
    session.add(project)
    await session.flush()
    return project


async def make_task(session: AsyncSession, project: Project, title: str = "Write docs") -> Task:
    task = Task(project_id=project.id, title=title)
    session.add(task)
    await session.flush()
    return task


async def test_defaults_are_applied(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    user = await make_user(db_session, org)
    task = await make_task(db_session, await make_project(db_session, org))
    await db_session.refresh(task)
    await db_session.refresh(user)

    assert user.role is Role.MEMBER
    assert user.is_active is True
    assert task.status is TaskStatus.TODO
    assert task.priority is TaskPriority.MEDIUM
    assert task.version == 1
    assert task.deleted_at is None
    assert task.created_at is not None


async def test_email_must_be_unique(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    await make_user(db_session, org, "dup@acme.test")
    with pytest.raises(IntegrityError):
        await make_user(db_session, org, "dup@acme.test")


async def test_email_must_be_lowercase(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    with pytest.raises(IntegrityError):
        await make_user(db_session, org, "Ana@Acme.test")


async def test_invalid_role_is_rejected_by_database(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                "INSERT INTO users (id, organization_id, email, hashed_password, full_name, role)"
                " VALUES (:id, :org, 'x@acme.test', 'h', 'X', 'superuser')"
            ),
            {"id": uuid.uuid4(), "org": org.id},
        )


async def test_project_name_unique_per_organization(db_session: AsyncSession) -> None:
    acme = await make_org(db_session, "acme")
    globex = await make_org(db_session, "globex")
    await make_project(db_session, acme, "Roadmap")

    await make_project(db_session, globex, "Roadmap")  # same name, other tenant: allowed
    with pytest.raises(IntegrityError):
        await make_project(db_session, acme, "Roadmap")


async def test_empty_task_title_is_rejected(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    project = await make_project(db_session, org)
    with pytest.raises(IntegrityError):
        await make_task(db_session, project, title="")


async def test_deleting_project_cascades_to_tasks(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    project = await make_project(db_session, org)
    await make_task(db_session, project, "one")
    await make_task(db_session, project, "two")

    await db_session.execute(delete(Project).where(Project.id == project.id))

    count = await db_session.scalar(select(func.count()).select_from(Task))
    assert count == 0


async def test_deleting_organization_cascades_to_everything(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    user = await make_user(db_session, org)
    await make_task(db_session, await make_project(db_session, org))
    db_session.add(
        AuditLog(
            organization_id=org.id,
            actor_id=user.id,
            action="task.create",
            entity_type="task",
            entity_id=uuid.uuid4(),
            changes={"title": "Write docs"},
        )
    )
    await db_session.flush()

    await db_session.execute(delete(Organization).where(Organization.id == org.id))

    for model in (User, Project, Task, AuditLog):
        assert await db_session.scalar(select(func.count()).select_from(model)) == 0


async def test_deleting_user_keeps_tasks_and_clears_assignee(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    user = await make_user(db_session, org)
    task = await make_task(db_session, await make_project(db_session, org))
    task.assignee_id = user.id
    await db_session.flush()

    await db_session.execute(delete(User).where(User.id == user.id))
    await db_session.refresh(task)

    assert task.assignee_id is None


async def test_optimistic_locking_detects_concurrent_update(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    task = await make_task(db_session, await make_project(db_session, org))
    await db_session.refresh(task)

    # Another writer updates the row behind our back.
    await db_session.execute(text("UPDATE tasks SET version = 99 WHERE id = :id"), {"id": task.id})

    task.title = "Changed by a stale writer"
    with pytest.raises(StaleDataError):
        await db_session.flush()


async def test_version_increments_on_update(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    task = await make_task(db_session, await make_project(db_session, org))
    await db_session.refresh(task)
    assert task.version == 1

    task.status = TaskStatus.DONE
    await db_session.flush()
    await db_session.refresh(task)

    assert task.version == 2


async def test_soft_deleted_tasks_can_be_filtered(db_session: AsyncSession) -> None:
    org = await make_org(db_session)
    project = await make_project(db_session, org)
    await make_task(db_session, project, "live")
    gone = await make_task(db_session, project, "gone")
    gone.deleted_at = datetime.now(UTC)
    await db_session.flush()

    live = (
        await db_session.scalars(
            select(Task.title).where(Task.project_id == project.id, Task.deleted_at.is_(None))
        )
    ).all()

    assert live == ["live"]
