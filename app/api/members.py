import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import AdminUser, DbSession
from app.core.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, InvalidCursorError
from app.schemas.auth import UserOut
from app.schemas.common import Page
from app.schemas.member import MemberCreate, MemberUpdate
from app.services import members as service

router = APIRouter(prefix="/members", tags=["members"])

Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]


@router.get("", response_model=Page[UserOut])
async def list_members(
    actor: AdminUser,
    session: DbSession,
    limit: Limit = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> Page[UserOut]:
    try:
        rows, next_cursor = await service.list_members(
            session, actor.organization_id, limit=limit, cursor=cursor
        )
    except InvalidCursorError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Invalid cursor") from exc
    return Page[UserOut](items=[UserOut.model_validate(u) for u in rows], next_cursor=next_cursor)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_member(payload: MemberCreate, actor: AdminUser, session: DbSession) -> UserOut:
    """Create an account in your organization with an initial password you hand over."""
    try:
        user = await service.create_member(session, actor, payload)
    except service.EmailTakenError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Email is already registered") from exc
    return UserOut.model_validate(user)


@router.patch("/{member_id}", response_model=UserOut)
async def update_member(
    member_id: uuid.UUID, payload: MemberUpdate, actor: AdminUser, session: DbSession
) -> UserOut:
    """Change a member's role or deactivate / reactivate them."""
    try:
        user = await service.update_member(session, actor, member_id, payload)
    except service.MemberNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Member not found") from exc
    except service.SelfChangeError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="You cannot change your own role or status"
        ) from exc
    return UserOut.model_validate(user)
