import base64
import uuid
from datetime import datetime
from typing import Any, Protocol

from sqlalchemy import Select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20


class InvalidCursorError(ValueError):
    """The cursor is malformed or was not issued by this API."""


class _Cursorable(Protocol):
    @property
    def created_at(self) -> datetime: ...

    @property
    def id(self) -> uuid.UUID: ...


def encode_cursor(created_at: datetime, row_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{row_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        timestamp, row_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(timestamp), uuid.UUID(row_id)
    except ValueError as exc:  # also covers bad base64, bad unicode, bad uuid/datetime
        raise InvalidCursorError from exc


async def fetch_page[T: _Cursorable](
    session: AsyncSession,
    stmt: Select[Any],
    row_type: type[T],
    created_at: InstrumentedAttribute[datetime],
    row_id: InstrumentedAttribute[uuid.UUID],
    *,
    limit: int,
    cursor: str | None,
) -> tuple[list[T], str | None]:
    """Keyset pagination, newest first, stable under concurrent inserts.

    Orders by ``(created_at, id)`` descending. The id breaks ties between rows created in
    the same instant, so no row is skipped or repeated across pages.
    """
    if cursor is not None:
        after = decode_cursor(cursor)
        stmt = stmt.where(tuple_(created_at, row_id) < tuple_(*after))
    stmt = stmt.order_by(created_at.desc(), row_id.desc()).limit(limit + 1)
    # row_type only carries the type for mypy; the statement selects exactly that entity.
    rows: list[T] = list((await session.scalars(stmt)).all())
    if len(rows) <= limit:
        return rows, None
    rows = rows[:limit]
    last = rows[-1]
    return rows, encode_cursor(last.created_at, last.id)
