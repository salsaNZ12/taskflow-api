import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

ProjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class ProjectCreate(BaseModel):
    name: ProjectName
    description: str | None = Field(default=None, max_length=5000)


class ProjectUpdate(BaseModel):
    """Partial update: only the fields that are sent are changed."""

    name: ProjectName | None = None
    description: str | None = Field(default=None, max_length=5000)
    is_archived: bool | None = None

    @field_validator("name", "is_archived")
    @classmethod
    def _not_null(cls, value: object) -> object:
        if value is None:
            msg = "must not be null"
            raise ValueError(msg)
        return value


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    description: str | None
    is_archived: bool
    created_by_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
