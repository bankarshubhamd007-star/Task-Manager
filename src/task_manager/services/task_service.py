"""Business logic service for task management operations."""

from typing import TYPE_CHECKING, Any

from task_manager.core.errors import TaskNotFoundError, VersionConflictError
from task_manager.domain.status import TaskStatus, validate_transition
from task_manager.repositories.base import SortOrder, TaskSortField

if TYPE_CHECKING:
    from uuid import UUID

    from task_manager.models.task import Task
    from task_manager.repositories.base import TaskRepository
    from task_manager.schemas.task import TaskCreate, TaskUpdate


class TaskService:
    """Orchestrates validation rules, status state machine, and repository access."""

    def __init__(self, repository: "TaskRepository") -> None:
        self._repository = repository

    def create_task(self, payload: "TaskCreate") -> "Task":
        """Create a new task with server-assigned default status ('todo')."""
        return self._repository.create(
            title=payload.title,
            description=payload.description,
            status=TaskStatus.TODO,
        )

    def get_task(self, task_id: "UUID") -> "Task":
        """Fetch a single task by ID or raise TaskNotFoundError (404)."""
        task = self._repository.get_by_id(task_id)
        if task is None:
            raise TaskNotFoundError(task_id)
        return task

    def list_tasks(
        self,
        *,
        status: TaskStatus | None = None,
        query: str | None = None,
        sort_by: TaskSortField = TaskSortField.CREATED_AT,
        order: SortOrder = SortOrder.DESC,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list["Task"], int, bool]:
        """List tasks matching filters and return (items, total, has_more)."""
        cleaned_query = query.strip() if query else None
        items, total = self._repository.list(
            status=status,
            query=cleaned_query or None,
            sort_by=sort_by,
            order=order,
            limit=limit,
            offset=offset,
        )
        has_more = (offset + len(items)) < total
        return items, total, has_more

    def update_task(self, task_id: "UUID", payload: "TaskUpdate") -> "Task":
        """Partially update a task, enforcing state machine and optimistic concurrency."""
        current = self._repository.get_by_id(task_id)
        if current is None:
            raise TaskNotFoundError(task_id)

        expected_version = payload.version
        if expected_version is not None and current.version != expected_version:
            raise VersionConflictError(task_id, expected_version)

        updates: dict[str, Any] = {}
        fields_set = payload.model_fields_set

        if "title" in fields_set and payload.title is not None and payload.title != current.title:
            updates["title"] = payload.title

        if "description" in fields_set and payload.description != current.description:
            updates["description"] = payload.description

        if "status" in fields_set and payload.status is not None:
            validate_transition(TaskStatus(current.status), payload.status)
            if payload.status.value != current.status:
                updates["status"] = payload.status.value

        # Idempotent no-op: skip DB write and avoid bumping version/updated_at.
        if not updates:
            return current

        updated = self._repository.update(
            task_id=task_id,
            fields=updates,
            expected_version=expected_version,
        )
        if updated is None:
            raise TaskNotFoundError(task_id)
        return updated

    def delete_task(self, task_id: "UUID") -> None:
        """Delete a task by ID or raise TaskNotFoundError (404)."""
        deleted = self._repository.delete(task_id)
        if not deleted:
            raise TaskNotFoundError(task_id)
