"""FastAPI dependency injection helpers."""

from typing import TYPE_CHECKING

from fastapi import Depends

from task_manager.db.session import check_db_connection, get_db
from task_manager.repositories.sqlalchemy_repo import SQLAlchemyTaskRepository
from task_manager.services.task_service import TaskService

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from task_manager.repositories.base import TaskRepository


def get_task_repository(db: "Session" = Depends(get_db)) -> "TaskRepository":
    """Provide a request-scoped SQLAlchemyTaskRepository."""
    return SQLAlchemyTaskRepository(db)


def get_task_service(
    repository: "TaskRepository" = Depends(get_task_repository),
) -> TaskService:
    """Provide a TaskService wired to the active repository."""
    return TaskService(repository)


def is_db_healthy() -> bool:
    """Health-check dependency (overridable in tests)."""
    return check_db_connection()
