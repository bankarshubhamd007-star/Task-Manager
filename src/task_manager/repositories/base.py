"""Storage-agnostic TaskRepository Protocol and sorting enums."""

from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping
    from uuid import UUID

    from task_manager.domain.status import TaskStatus
    from task_manager.models.task import Task


class TaskSortField(StrEnum):
    """Allow-listed fields permitted for ordering task list results."""

    CREATED_AT = "created_at"
    UPDATED_AT = "updated_at"
    TITLE = "title"
    STATUS = "status"


class SortOrder(StrEnum):
    """Sort direction for list queries."""

    ASC = "asc"
    DESC = "desc"


class TaskRepository(Protocol):
    """Abstract storage contract isolating persistence from domain/service logic."""

    def create(
        self,
        *,
        title: str,
        description: str | None,
        status: "TaskStatus",
    ) -> "Task": ...

    def get_by_id(self, task_id: "UUID") -> "Task | None": ...

    def list(
        self,
        *,
        status: "TaskStatus | None" = None,
        query: str | None = None,
        sort_by: TaskSortField = TaskSortField.CREATED_AT,
        order: SortOrder = SortOrder.DESC,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list["Task"], int]: ...

    def update(
        self,
        *,
        task_id: "UUID",
        fields: "Mapping[str, Any]",
        expected_version: int | None = None,
    ) -> "Task | None": ...

    def delete(self, task_id: "UUID") -> bool: ...
