"""HTTP middleware for request ID correlation, structured access logging, and security headers."""

import logging
import time
from typing import TYPE_CHECKING
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware

from task_manager.core.errors import build_error_response
from task_manager.core.logging import request_id_ctx

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from fastapi import Request, Response

logger = logging.getLogger(__name__)

_JSON_REQUIRED_METHODS = frozenset({"POST", "PUT", "PATCH"})
_SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attaches X-Request-ID, enforces JSON Content-Type, security headers, and logs requests."""

    async def dispatch(
        self,
        request: "Request",
        call_next: "Callable[[Request], Awaitable[Response]]",
    ) -> "Response":
        incoming_id = request.headers.get("X-Request-ID")
        request_id = incoming_id.strip() if incoming_id and incoming_id.strip() else str(uuid4())
        request.state.request_id = request_id
        token = request_id_ctx.set(request_id)
        start = time.perf_counter()
        response: Response | None = None

        try:
            if request.url.path.startswith("/api/") and request.method in _JSON_REQUIRED_METHODS:
                content_type = request.headers.get("content-type", "")
                media_type = content_type.split(";", 1)[0].strip().lower()
                if media_type != "application/json":
                    response = build_error_response(
                        status_code=415,
                        code="UNSUPPORTED_MEDIA_TYPE",
                        message="Content-Type must be 'application/json'.",
                    )
            if response is None:
                response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            if response is not None:
                logger.info(
                    "HTTP request completed",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code,
                        "duration_ms": duration_ms,
                    },
                )
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = request_id
        for header_name, header_value in _SECURITY_HEADERS.items():
            response.headers.setdefault(header_name, header_value)

        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")

        return response
