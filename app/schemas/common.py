from pydantic import BaseModel


class Page[T](BaseModel):
    """A page of results. Pass ``next_cursor`` back as ``cursor`` to get the next page."""

    items: list[T]
    next_cursor: str | None = None
