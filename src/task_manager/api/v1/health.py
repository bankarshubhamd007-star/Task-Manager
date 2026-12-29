"""Health and database readiness endpoint."""

from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

from task_manager.api.deps import is_db_healthy
from task_manager.core.errors import build_error_response
from task_manager.schemas.error import ErrorResponse

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    """Health probe payload."""

    status: Literal["ok"]
    database: Literal["ok"]


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Health & database readiness check",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "Database is unreachable.",
        }
    },
)
def health_check(healthy: bool = Depends(is_db_healthy)) -> object:
    """Verify the service process is alive and PostgreSQL responds to SELECT 1."""
    if not healthy:
        return build_error_response(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="SERVICE_UNAVAILABLE",
            message="Database connectivity check failed.",
        )
    return HealthResponse(status="ok", database="ok")
