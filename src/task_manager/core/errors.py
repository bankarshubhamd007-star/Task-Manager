"""Domain exceptions and normalized global FastAPI exception handlers."""

import logging
from typing import TYPE_CHECKING, Any

from fastapi import status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from task_manager.core.logging import request_id_ctx

if TYPE_CHECKING:
    from uuid import UUID

    from fastapi import FastAPI, Request

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class for predictable application/domain errors."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    error_code: str = "APPLICATION_ERROR"

    def __init__(self, message: str, *, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class TaskNotFoundError(AppError):
    """Raised when a requested task ID does not exist."""

    status_code = status.HTTP_404_NOT_FOUND
    error_code = "TASK_NOT_FOUND"

    def __init__(self, task_id: "UUID") -> None:
        super().__init__(f"Task '{task_id}' was not found.")


class InvalidStatusTransitionError(AppError):
    """Raised when a task status transition violates the lifecycle state machine."""

    status_code = status.HTTP_409_CONFLICT
    error_code = "INVALID_STATUS_TRANSITION"

    def __init__(self, current_status: str, target_status: str) -> None:
        super().__init__(
            f"Cannot transition task from '{current_status}' to '{target_status}'.",
            details=[
                {
                    "field": "status",
                    "current": current_status,
                    "requested": target_status,
                }
            ],
        )


class VersionConflictError(AppError):
    """Raised when an optimistic concurrency version check fails."""

    status_code = status.HTTP_409_CONFLICT
    error_code = "VERSION_CONFLICT"

    def __init__(self, task_id: "UUID", expected_version: int) -> None:
        super().__init__(
            f"Task '{task_id}' was modified by another request. "
            f"Expected version {expected_version}.",
            details=[{"field": "version", "expected": expected_version}],
        )


class EmptyUpdateError(AppError):
    """Raised when a PATCH payload contains no updatable fields."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "EMPTY_UPDATE"

    def __init__(self) -> None:
        super().__init__(
            "At least one updatable field (title, description, or status) is required."
        )


def build_error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    """Build a consistent normalized JSON error envelope with correlation ID."""
    request_id = request_id_ctx.get()
    headers = {"X-Request-ID": request_id} if request_id else None
    return JSONResponse(
        status_code=status_code,
        headers=headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
                "details": details or [],
            }
        },
    )


def _http_status_to_error_code(status_code: int) -> str:
    mapping = {
        status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
        status.HTTP_404_NOT_FOUND: "NOT_FOUND",
        status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
        status.HTTP_409_CONFLICT: "CONFLICT",
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "UNSUPPORTED_MEDIA_TYPE",
        status.HTTP_422_UNPROCESSABLE_CONTENT: "VALIDATION_ERROR",
        status.HTTP_503_SERVICE_UNAVAILABLE: "SERVICE_UNAVAILABLE",
    }
    return mapping.get(status_code, "HTTP_ERROR")


async def app_error_handler(_request: "Request", exc: Exception) -> JSONResponse:
    """Translate domain AppError instances into normalized JSON responses."""
    assert isinstance(exc, AppError)  # noqa: S101
    return build_error_response(
        status_code=exc.status_code,
        code=exc.error_code,
        message=exc.message,
        details=exc.details,
    )


async def validation_error_handler(_request: "Request", exc: Exception) -> JSONResponse:
    """Normalize Pydantic/FastAPI validation errors (and detect malformed JSON as 400)."""
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    raw_errors = exc.errors()

    if any(err.get("type") == "json_invalid" for err in raw_errors):
        return build_error_response(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_JSON",
            message="Request body contains malformed JSON.",
        )

    details: list[dict[str, Any]] = []
    for err in raw_errors:
        loc_parts = [str(part) for part in err.get("loc", ())]
        # Strip top-level location prefix ('body', 'query', 'path') when deeper path exists.
        field = ".".join(loc_parts[1:]) if len(loc_parts) > 1 else ".".join(loc_parts)
        details.append(
            {
                "field": field or "request",
                "message": str(err.get("msg", "Invalid value.")),
                "type": str(err.get("type", "validation_error")),
            }
        )

    return build_error_response(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code="VALIDATION_ERROR",
        message="Request validation failed.",
        details=details,
    )


async def http_exception_handler(_request: "Request", exc: Exception) -> JSONResponse:
    """Normalize Starlette/FastAPI HTTPException errors."""
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return build_error_response(
        status_code=exc.status_code,
        code=_http_status_to_error_code(exc.status_code),
        message=message,
    )


async def unhandled_exception_handler(request: "Request", exc: Exception) -> JSONResponse:
    """Catch-all handler ensuring internal stack traces never leak to clients."""
    # Starlette's ServerErrorMiddleware runs outside BaseHTTPMiddleware, so
    # restore request_id from request.state after the middleware context reset.
    state_id = getattr(request.state, "request_id", None)
    token = request_id_ctx.set(state_id) if isinstance(state_id, str) else None
    try:
        logger.exception(
            "Unhandled server exception",
            extra={"method": request.method, "path": request.url.path},
        )
        return build_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred.",
        )
    finally:
        if token is not None:
            request_id_ctx.reset(token)


def register_exception_handlers(app: "FastAPI") -> None:
    """Register all global exception handlers on the FastAPI app."""
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
