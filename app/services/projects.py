import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import fetch_page
from app.models import Project, User
from app.schemas.project import ProjectCreate, ProjectUpdate
from app.services import audit


class ProjectNotFoundError(Exception):
    """No such project in the caller's organization (also used for other tenants' projects)."""


class ProjectNameConflictError(Exception):
    """A project with this name already exists in the organization."""


async def get_project(
    session: AsyncSession, organization_id: uuid.UUID, project_id: uuid.UUID
) -> Project:
    project = await session.scalar(
        select(Project).where(Project.id == project_id, Project.organization_id == organization_id)
    )
    if project is None:
        raise ProjectNotFoundError
    return project


async def list_projects(
    session: AsyncSession,
    organization_id: uuid.UUID,
    *,
    include_archived: bool,
    limit: int,
    cursor: str | None,
) -> tuple[list[Project], str | None]:
    stmt = select(Project).where(Project.organization_id == organization_id)
    if not include_archived:
        stmt = stmt.where(Project.is_archived.is_(False))
    return await fetch_page(
        session, stmt, Project, Project.created_at, Project.id, limit=limit, cursor=cursor
    )


async def create_project(session: AsyncSession, actor: User, payload: ProjectCreate) -> Project:
    project = Project(
        organization_id=actor.organization_id,
        name=payload.name,
        description=payload.description,
        created_by_id=actor.id,
    )
    session.add(project)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ProjectNameConflictError from exc
    audit.record(
        session,
        actor=actor,
        action="project.create",
        entity_type="project",
        entity_id=project.id,
        changes={"name": audit.jsonable(project.name)},
    )
    await session.commit()
    await session.refresh(project)
    return project


async def update_project(
    session: AsyncSession, actor: User, project_id: uuid.UUID, payload: ProjectUpdate
) -> Project:
    project = await get_project(session, actor.organization_id, project_id)
    diff = audit.apply_changes(project, payload.model_dump(exclude_unset=True))
    if not diff:
        return project  # nothing changed: no write, no audit entry
    audit.record(
        session,
        actor=actor,
        action="project.update",
        entity_type="project",
        entity_id=project.id,
        changes=diff,
    )
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ProjectNameConflictError from exc
    await session.refresh(project)
    return project
