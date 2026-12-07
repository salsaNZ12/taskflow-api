import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.core.pagination import fetch_page
from app.models import Project, Task, TaskPriority, TaskStatus, User
from app.schemas.task import TaskCreate, TaskUpdate
from app.services import audit
from app.services.projects import ProjectNotFoundError, get_project


class TaskNotFoundError(Exception):
    """No such (non-deleted) task in the caller's organization."""


class ProjectArchivedError(Exception):
    """Archived projects are read-only."""


class InvalidAssigneeError(Exception):
    """The assignee is not an active user of the caller's organization."""


class VersionConflictError(Exception):
    """The task was changed by someone else since the client read it."""


async def _check_assignee(
    session: AsyncSession, organization_id: uuid.UUID, assignee_id: uuid.UUID | None
) -> None:
    if assignee_id is None:
        return
    found = await session.scalar(
        select(User.id).where(
            User.id == assignee_id,
            User.organization_id == organization_id,
            User.is_active.is_(True),
        )
    )
    if found is None:
        raise InvalidAssigneeError


async def _load_task(
    session: AsyncSession, organization_id: uuid.UUID, task_id: uuid.UUID
) -> tuple[Task, bool]:
    """Return the task and whether its project is archived (tenant is checked via the project)."""
    row = (
        await session.execute(
            select(Task, Project.is_archived)
            .join(Project, Project.id == Task.project_id)
            .where(
                Task.id == task_id,
                Project.organization_id == organization_id,
                Task.deleted_at.is_(None),
            )
        )
    ).one_or_none()
    if row is None:
        raise TaskNotFoundError
    return row[0], row[1]


async def get_task(session: AsyncSession, organization_id: uuid.UUID, task_id: uuid.UUID) -> Task:
    task, _ = await _load_task(session, organization_id, task_id)
    return task


async def list_tasks(
    session: AsyncSession,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    *,
    status: TaskStatus | None,
    priority: TaskPriority | None,
    assignee_id: uuid.UUID | None,
    limit: int,
    cursor: str | None,
) -> tuple[list[Task], str | None]:
    project = await get_project(session, organization_id, project_id)  # 404 for other tenants
    stmt = select(Task).where(Task.project_id == project.id, Task.deleted_at.is_(None))
    if status is not None:
        stmt = stmt.where(Task.status == status)
    if priority is not None:
        stmt = stmt.where(Task.priority == priority)
    if assignee_id is not None:
        stmt = stmt.where(Task.assignee_id == assignee_id)
    return await fetch_page(
        session, stmt, Task, Task.created_at, Task.id, limit=limit, cursor=cursor
    )


async def create_task(
    session: AsyncSession, actor: User, project_id: uuid.UUID, payload: TaskCreate
) -> Task:
    project = await get_project(session, actor.organization_id, project_id)
    if project.is_archived:
        raise ProjectArchivedError
    await _check_assignee(session, actor.organization_id, payload.assignee_id)
    task = Task(
        project_id=project.id,
        created_by_id=actor.id,
        title=payload.title,
        description=payload.description,
        status=payload.status,
        priority=payload.priority,
        due_date=payload.due_date,
        assignee_id=payload.assignee_id,
    )
    session.add(task)
    await session.flush()
    audit.record(
        session,
        actor=actor,
        action="task.create",
        entity_type="task",
        entity_id=task.id,
        changes={"title": task.title, "project_id": str(project.id)},
    )
    await session.commit()
    await session.refresh(task)
    return task


async def update_task(
    session: AsyncSession, actor: User, task_id: uuid.UUID, payload: TaskUpdate
) -> Task:
    task, archived = await _load_task(session, actor.organization_id, task_id)
    if archived:
        raise ProjectArchivedError
    if task.version != payload.version:
        raise VersionConflictError
    changes = payload.model_dump(exclude_unset=True, exclude={"version"})
    if "assignee_id" in changes:
        await _check_assignee(session, actor.organization_id, changes["assignee_id"])
    diff = audit.apply_changes(task, changes)
    if not diff:
        return task  # nothing changed: version is not bumped
    audit.record(
        session,
        actor=actor,
        action="task.update",
        entity_type="task",
        entity_id=task.id,
        changes=diff,
    )
    try:
        await session.commit()
    except StaleDataError as exc:  # lost a race with a concurrent writer
        await session.rollback()
        raise VersionConflictError from exc
    except IntegrityError:  # pragma: no cover - guarded by validation above
        await session.rollback()
        raise
    await session.refresh(task)
    return task


async def delete_task(session: AsyncSession, actor: User, task_id: uuid.UUID) -> None:
    task, archived = await _load_task(session, actor.organization_id, task_id)
    if archived:
        raise ProjectArchivedError
    task.deleted_at = datetime.now(UTC)
    audit.record(
        session,
        actor=actor,
        action="task.delete",
        entity_type="task",
        entity_id=task.id,
        changes={"title": task.title},
    )
    await session.commit()


__all__ = [
    "InvalidAssigneeError",
    "ProjectArchivedError",
    "ProjectNotFoundError",
    "TaskNotFoundError",
    "VersionConflictError",
    "create_task",
    "delete_task",
    "get_task",
    "list_tasks",
    "update_task",
]
