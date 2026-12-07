import base64
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import InvalidCursorError
from app.models import AuditLog


def _encode(row_id: int) -> str:
    return base64.urlsafe_b64encode(str(row_id).encode()).decode()


def _decode(cursor: str) -> int:
    try:
        return int(base64.urlsafe_b64decode(cursor.encode()).decode())
    except ValueError as exc:  # also covers bad base64 and bad unicode
        raise InvalidCursorError from exc


async def list_audit_logs(
    session: AsyncSession,
    organization_id: uuid.UUID,
    *,
    entity_type: str | None,
    entity_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    limit: int,
    cursor: str | None,
) -> tuple[list[AuditLog], str | None]:
    """Newest first. The identity column grows with time, so it doubles as the keyset."""
    stmt = select(AuditLog).where(AuditLog.organization_id == organization_id)
    if entity_type is not None:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if actor_id is not None:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if cursor is not None:
        stmt = stmt.where(AuditLog.id < _decode(cursor))
    rows = list((await session.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit + 1))).all())
    if len(rows) <= limit:
        return rows, None
    rows = rows[:limit]
    return rows, _encode(rows[-1].id)
