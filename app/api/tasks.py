import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import AnyRoleUser, DbSession, TaskWriter
from app.core.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, InvalidCursorError
from app.models import TaskPriority, TaskStatus
from app.schemas.common import Page
from app.schemas.task import TaskCreate, TaskOut, TaskUpdate
from app.services import tasks as service

# Tasks are created and listed under their project, and read/changed by their own id.
project_tasks_router = APIRouter(prefix="/projects/{project_id}/tasks", tags=["tasks"])
router = APIRouter(prefix="/tasks", tags=["tasks"])

Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]

_ERRORS: dict[type[Exception], tuple[int, str]] = {
    service.ProjectNotFoundError: (status.HTTP_404_NOT_FOUND, "Project not found"),
    service.TaskNotFoundError: (status.HTTP_404_NOT_FOUND, "Task not found"),
    service.ProjectArchivedError: (status.HTTP_409_CONFLICT, "Project is archived (read-only)"),
    service.VersionConflictError: (
        status.HTTP_409_CONFLICT,
        "Task was modified by someone else; reload it and retry",
    ),
    service.InvalidAssigneeError: (
        422,
        "Assignee must be an active user of your organization",
    ),
    InvalidCursorError: (status.HTTP_400_BAD_REQUEST, "Invalid cursor"),
}


def http_error(exc: Exception) -> HTTPException:
    code, detail = _ERRORS[type(exc)]
    return HTTPException(code, detail=detail)


@project_tasks_router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    project_id: uuid.UUID, payload: TaskCreate, actor: TaskWriter, session: DbSession
) -> TaskOut:
    try:
        task = await service.create_task(session, actor, project_id, payload)
    except tuple(_ERRORS) as exc:
        raise http_error(exc) from exc
    return TaskOut.model_validate(task)


@project_tasks_router.get("", response_model=Page[TaskOut])
async def list_tasks(
    project_id: uuid.UUID,
    user: AnyRoleUser,
    session: DbSession,
    status_filter: Annotated[TaskStatus | None, Query(alias="status")] = None,
    priority: TaskPriority | None = None,
    assignee_id: uuid.UUID | None = None,
    limit: Limit = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> Page[TaskOut]:
    try:
        rows, next_cursor = await service.list_tasks(
            session,
            user.organization_id,
            project_id,
            status=status_filter,
            priority=priority,
            assignee_id=assignee_id,
            limit=limit,
            cursor=cursor,
        )
    except tuple(_ERRORS) as exc:
        raise http_error(exc) from exc
    return Page[TaskOut](items=[TaskOut.model_validate(t) for t in rows], next_cursor=next_cursor)


@router.get("/{task_id}", response_model=TaskOut)
async def read_task(task_id: uuid.UUID, user: AnyRoleUser, session: DbSession) -> TaskOut:
    try:
        task = await service.get_task(session, user.organization_id, task_id)
    except tuple(_ERRORS) as exc:
        raise http_error(exc) from exc
    return TaskOut.model_validate(task)


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: uuid.UUID, payload: TaskUpdate, actor: TaskWriter, session: DbSession
) -> TaskOut:
    try:
        task = await service.update_task(session, actor, task_id, payload)
    except tuple(_ERRORS) as exc:
        raise http_error(exc) from exc
    return TaskOut.model_validate(task)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: uuid.UUID, actor: TaskWriter, session: DbSession) -> Response:
    try:
        await service.delete_task(session, actor, task_id)
    except tuple(_ERRORS) as exc:
        raise http_error(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
