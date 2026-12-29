"""FastAPI application factory and Uvicorn entrypoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from task_manager.api.v1.health import router as health_router
from task_manager.api.v1.router import api_v1_router
from task_manager.core.config import Settings, get_settings
from task_manager.core.errors import register_exception_handlers
from task_manager.core.logging import configure_logging
from task_manager.core.middleware import RequestContextMiddleware
from task_manager.db.session import init_db
from task_manager.models import Task as _Task  # noqa: F401  # ensure ORM metadata registration


def create_app(*, settings: Settings | None = None, initialize_db: bool = True) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        configure_logging(cfg.log_level)
        if initialize_db:
            init_db()
        yield

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Production-ready Task Management REST API built with FastAPI, "
            "Pydantic v2, SQLAlchemy 2.0, and PostgreSQL."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(RequestContextMiddleware)
    register_exception_handlers(application)

    application.include_router(health_router)
    application.include_router(api_v1_router, prefix=cfg.api_v1_prefix)

    return application


app = create_app()
