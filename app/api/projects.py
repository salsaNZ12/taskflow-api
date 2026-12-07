import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import AdminUser, AnyRoleUser, DbSession
from app.core.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, InvalidCursorError
from app.schemas.common import Page
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate
from app.services import projects as service

router = APIRouter(prefix="/projects", tags=["projects"])

Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]


def not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail="Project not found")


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate, actor: AdminUser, session: DbSession
) -> ProjectOut:
    try:
        project = await service.create_project(session, actor, payload)
    except service.ProjectNameConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Project name already exists") from exc
    return ProjectOut.model_validate(project)


@router.get("", response_model=Page[ProjectOut])
async def list_projects(
    user: AnyRoleUser,
    session: DbSession,
    include_archived: bool = False,
    limit: Limit = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> Page[ProjectOut]:
    try:
        rows, next_cursor = await service.list_projects(
            session,
            user.organization_id,
            include_archived=include_archived,
            limit=limit,
            cursor=cursor,
        )
    except InvalidCursorError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Invalid cursor") from exc
    return Page[ProjectOut](
        items=[ProjectOut.model_validate(p) for p in rows], next_cursor=next_cursor
    )


@router.get("/{project_id}", response_model=ProjectOut)
async def read_project(project_id: uuid.UUID, user: AnyRoleUser, session: DbSession) -> ProjectOut:
    try:
        project = await service.get_project(session, user.organization_id, project_id)
    except service.ProjectNotFoundError as exc:
        raise not_found() from exc
    return ProjectOut.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: uuid.UUID, payload: ProjectUpdate, actor: AdminUser, session: DbSession
) -> ProjectOut:
    try:
        project = await service.update_project(session, actor, project_id, payload)
    except service.ProjectNotFoundError as exc:
        raise not_found() from exc
    except service.ProjectNameConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Project name already exists") from exc
    return ProjectOut.model_validate(project)
