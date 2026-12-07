import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import AdminUser, DbSession
from app.core.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, InvalidCursorError
from app.schemas.common import Page
from app.schemas.member import AuditLogOut
from app.services import audit_log as service

router = APIRouter(prefix="/audit-logs", tags=["audit"])

Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]


@router.get("", response_model=Page[AuditLogOut])
async def list_audit_logs(
    actor: AdminUser,
    session: DbSession,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    limit: Limit = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> Page[AuditLogOut]:
    """Who changed what and when, newest first (admins only, own organization)."""
    try:
        rows, next_cursor = await service.list_audit_logs(
            session,
            actor.organization_id,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_id=actor_id,
            limit=limit,
            cursor=cursor,
        )
    except InvalidCursorError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Invalid cursor") from exc
    return Page[AuditLogOut](
        items=[AuditLogOut.model_validate(r) for r in rows], next_cursor=next_cursor
    )
