"""OpenAPI response schemas for the normalized API error envelope."""

from typing import Any

from pydantic import BaseModel, Field


class FieldErrorDetail(BaseModel):
    """Structured detail item for validation or domain conflict errors."""

    field: str | None = None
    message: str | None = None
    type: str | None = None
    current: str | None = None
    requested: str | None = None
    expected: int | None = None


class ErrorBody(BaseModel):
    """Inner error payload returned consistently across all 4xx/5xx responses."""

    code: str = Field(examples=["VALIDATION_ERROR"])
    message: str = Field(examples=["Request validation failed."])
    request_id: str | None = Field(
        default=None,
        examples=["a9f8c2d1-3e4b-4c5d-8e6f-1a2b3c4d5e6f"],
    )
    details: list[dict[str, Any]] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Top-level normalized JSON error envelope."""

    error: ErrorBody
