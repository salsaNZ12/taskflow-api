import uuid
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, User


def jsonable(value: Any) -> Any:
    """Convert a column value to something JSONB can store."""
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def apply_changes(entity: object, changes: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Set the fields that really differ and return a ``{field: {from, to}}`` diff."""
    diff: dict[str, dict[str, Any]] = {}
    for field, new in changes.items():
        old = getattr(entity, field)
        if old != new:
            diff[field] = {"from": jsonable(old), "to": jsonable(new)}
            setattr(entity, field, new)
    return diff


def record(
    session: AsyncSession,
    *,
    actor: User,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    changes: dict[str, Any] | None = None,
) -> None:
    """Queue an audit entry. It is committed in the same transaction as the change itself."""
    session.add(
        AuditLog(
            organization_id=actor.organization_id,
            actor_id=actor.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            changes=changes,
        )
    )
