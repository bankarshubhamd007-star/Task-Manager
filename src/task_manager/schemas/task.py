"""Pydantic v2 schemas and strict validation rules for task endpoints."""

import re
from datetime import UTC, datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_serializer,
    field_validator,
    model_validator,
)

from task_manager.domain.status import TaskStatus

TITLE_MIN_LENGTH = 1
TITLE_MAX_LENGTH = 200
DESCRIPTION_MAX_LENGTH = 2000

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def _validate_title_value(value: str) -> str:
    stripped = value.strip()
    if len(stripped) < TITLE_MIN_LENGTH:
        raise ValueError("Title cannot be empty or whitespace only.")
    if len(stripped) > TITLE_MAX_LENGTH:
        raise ValueError(f"Title must be at most {TITLE_MAX_LENGTH} characters.")
    if _CONTROL_CHARS_RE.search(stripped):
        raise ValueError("Title must not contain control characters.")
    return stripped


def _validate_description_value(value: str | None) -> str | None:
    if value is None:
        return None
    if "\x00" in value:
        raise ValueError("Description must not contain null bytes.")
    stripped = value.strip()
    if not stripped:
        return None
    if len(stripped) > DESCRIPTION_MAX_LENGTH:
        raise ValueError(f"Description must be at most {DESCRIPTION_MAX_LENGTH} characters.")
    return stripped


class TaskCreate(BaseModel):
    """Request schema for creating a task.

    Server owns id, status (defaults to 'todo'), version, created_at, and updated_at.
    extra='forbid' blocks mass-assignment attempts.
    """

    model_config = ConfigDict(extra="forbid")

    title: StrictStr = Field(
        description="Required task title (1-200 chars after trimming, no control characters).",
        examples=["Implement repository layer"],
    )
    description: StrictStr | None = Field(
        default=None,
        description="Optional task description (max 2,000 chars; blank normalizes to null).",
        examples=["Add SQLAlchemy 2.0 repo backed by PostgreSQL"],
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _validate_title_value(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return _validate_description_value(value)


class TaskUpdate(BaseModel):
    """Request schema for partially updating a task (PATCH).

    - Omitted fields remain unchanged.
    - Explicit `description: null` clears the description.
    - Explicit `title: null` or `status: null` is rejected (422).
    - Optional `version` enables optimistic concurrency control (409 on mismatch).
    """

    model_config = ConfigDict(extra="forbid")

    title: StrictStr | None = Field(default=None, examples=["Refactor repository layer"])
    description: StrictStr | None = Field(default=None, examples=["Updated details"])
    status: TaskStatus | None = Field(default=None, examples=[TaskStatus.IN_PROGRESS])
    version: Annotated[StrictInt, Field(ge=1)] | None = Field(
        default=None,
        description="Optional expected current version for optimistic concurrency checks.",
        examples=[1],
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Title cannot be null.")
        return _validate_title_value(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return _validate_description_value(value)

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: TaskStatus | None) -> TaskStatus:
        if value is None:
            raise ValueError("Status cannot be null.")
        return value

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> Self:
        updatable = {"title", "description", "status"}
        if not (self.model_fields_set & updatable):
            raise ValueError(
                "At least one updatable field (title, description, or status) is required."
            )
        return self


class TaskResponse(BaseModel):
    """Public representation of a persisted task."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str | None
    status: TaskStatus
    version: int
    created_at: datetime
    updated_at: datetime

    @field_serializer("created_at", "updated_at")
    def serialize_utc_timestamp(self, value: datetime) -> str:
        utc_value = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
        return utc_value.isoformat().replace("+00:00", "Z")


class TaskListResponse(BaseModel):
    """Paginated envelope returned by GET /api/v1/tasks."""

    items: list[TaskResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    has_more: bool
