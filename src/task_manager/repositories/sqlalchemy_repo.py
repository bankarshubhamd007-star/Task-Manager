"""SQLAlchemy 2.0 PostgreSQL implementation of TaskRepository."""

from typing import TYPE_CHECKING, Any

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.orm import InstrumentedAttribute

from task_manager.core.errors import VersionConflictError
from task_manager.models.task import Task, utc_now
from task_manager.repositories.base import SortOrder, TaskSortField

if TYPE_CHECKING:
    from collections.abc import Mapping
    from uuid import UUID

    from sqlalchemy.orm import Session

    from task_manager.domain.status import TaskStatus

# Allow-listed column mapping prevents SQL injection via dynamic sort parameters.
_SORT_COLUMNS: dict[TaskSortField, InstrumentedAttribute[Any]] = {
    TaskSortField.CREATED_AT: Task.created_at,
    TaskSortField.UPDATED_AT: Task.updated_at,
    TaskSortField.TITLE: Task.title,
    TaskSortField.STATUS: Task.status,
}


def escape_like_pattern(raw: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters so searches match literally."""
    return raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class SQLAlchemyTaskRepository:
    """Concrete repository backed by SQLAlchemy 2.0 sessions (PostgreSQL)."""

    def __init__(self, session: "Session") -> None:
        self._session = session

    def create(
        self,
        *,
        title: str,
        description: str | None,
        status: "TaskStatus",
    ) -> Task:
        task = Task(
            title=title,
            description=description,
            status=status.value,
            version=1,
        )
        self._session.add(task)
        self._session.commit()
        self._session.refresh(task)
        return task

    def get_by_id(self, task_id: "UUID") -> Task | None:
        return self._session.get(Task, task_id)

    def list(
        self,
        *,
        status: "TaskStatus | None" = None,
        query: str | None = None,
        sort_by: TaskSortField = TaskSortField.CREATED_AT,
        order: SortOrder = SortOrder.DESC,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Task], int]:
        filters: list[ColumnElement[bool]] = []
        if status is not None:
            filters.append(Task.status == status.value)
        if query:
            pattern = f"%{escape_like_pattern(query)}%"
            filters.append(Task.title.ilike(pattern, escape="\\"))

        count_stmt = select(func.count(Task.id)).where(*filters)
        total = int(self._session.execute(count_stmt).scalar_one())

        sort_column = _SORT_COLUMNS[sort_by]
        primary_order = sort_column.asc() if order == SortOrder.ASC else sort_column.desc()

        # Secondary tie-breaker on Task.id guarantees deterministic pagination order.
        items_stmt = (
            select(Task)
            .where(*filters)
            .order_by(primary_order, Task.id.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._session.execute(items_stmt).scalars().all())
        return items, total

    def update(
        self,
        *,
        task_id: "UUID",
        fields: "Mapping[str, Any]",
        expected_version: int | None = None,
    ) -> Task | None:
        """Atomically update task fields, bump version, and refresh updated_at.

        Uses PostgreSQL UPDATE ... RETURNING to prevent lost updates under concurrency.
        Returns None if the task does not exist; raises VersionConflictError if the
        task exists but expected_version does not match the current row version.
        """
        values: dict[str, Any] = dict(fields)
        values["updated_at"] = utc_now()
        values["version"] = Task.version + 1

        conditions: list[ColumnElement[bool]] = [Task.id == task_id]
        if expected_version is not None:
            conditions.append(Task.version == expected_version)

        stmt = update(Task).where(*conditions).values(**values).returning(Task)
        updated = self._session.execute(stmt).scalar_one_or_none()

        if updated is None:
            self._session.rollback()
            if expected_version is not None and self.get_by_id(task_id) is not None:
                raise VersionConflictError(task_id, expected_version)
            return None

        self._session.commit()
        self._session.refresh(updated)
        return updated

    def delete(self, task_id: "UUID") -> bool:
        """Delete a task by ID; returns True if a row was removed, False otherwise."""
        stmt = delete(Task).where(Task.id == task_id).returning(Task.id)
        deleted_id = self._session.execute(stmt).scalar_one_or_none()
        self._session.commit()
        return deleted_id is not None
