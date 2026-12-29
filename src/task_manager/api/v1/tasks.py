"""Versioned REST endpoints for task management (/api/v1/tasks)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status

from task_manager.api.deps import get_task_service
from task_manager.domain.status import TaskStatus
from task_manager.repositories.base import SortOrder, TaskSortField
from task_manager.schemas.error import ErrorResponse
from task_manager.schemas.task import TaskCreate, TaskListResponse, TaskResponse, TaskUpdate
from task_manager.services.task_service import TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"])

_COMMON_ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse, "description": "Malformed JSON."},
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: {
        "model": ErrorResponse,
        "description": "Unsupported media type (expected application/json).",
    },
    status.HTTP_422_UNPROCESSABLE_CONTENT: {
        "model": ErrorResponse,
        "description": "Validation error.",
    },
}


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new task",
    responses=_COMMON_ERROR_RESPONSES,
)
def create_task(
    payload: TaskCreate,
    request: Request,
    response: Response,
    service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    """Create a task with server-assigned ID, UTC timestamps, version=1, and status='todo'."""
    task = service.create_task(payload)
    location = str(request.url_for("get_task", task_id=str(task.id)))
    response.headers["Location"] = location
    return TaskResponse.model_validate(task)


@router.get(
    "",
    response_model=TaskListResponse,
    status_code=status.HTTP_200_OK,
    summary="List tasks with filtering, search, sorting, and pagination",
    responses={
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Invalid query parameter.",
        }
    },
)
def list_tasks(
    task_status: TaskStatus | None = Query(
        default=None,
        alias="status",
        description="Filter tasks by lifecycle status.",
    ),
    q: str | None = Query(
        default=None,
        max_length=100,
        description="Case-insensitive literal substring search on task title.",
    ),
    sort_by: TaskSortField = Query(
        default=TaskSortField.CREATED_AT,
        description="Allow-listed field to sort by.",
    ),
    order: SortOrder = Query(
        default=SortOrder.DESC,
        description="Sort direction ('asc' or 'desc').",
    ),
    limit: int = Query(default=20, ge=1, le=100, description="Max items per page (1-100)."),
    offset: int = Query(default=0, ge=0, description="Number of items to skip (>= 0)."),
    service: TaskService = Depends(get_task_service),
) -> TaskListResponse:
    """Return a paginated envelope of tasks matching the given filters."""
    items, total, has_more = service.list_tasks(
        status=task_status,
        query=q,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )
    return TaskListResponse(
        items=[TaskResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
        has_more=has_more,
    )


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    name="get_task",
    summary="Retrieve a task by UUID",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Task not found."},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Malformed task UUID.",
        },
    },
)
def get_task(
    task_id: UUID,
    service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    """Fetch a single task by its server-generated UUID."""
    task = service.get_task(task_id)
    return TaskResponse.model_validate(task)


@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update a task (title, description, or status)",
    responses={
        **_COMMON_ERROR_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Task not found."},
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Invalid status transition or optimistic version conflict.",
        },
    },
)
def update_task(
    task_id: UUID,
    payload: TaskUpdate,
    service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    """Apply a partial update, enforcing state-machine rules and optional version locking."""
    task = service.update_task(task_id, payload)
    return TaskResponse.model_validate(task)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a task by UUID",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Task not found."},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Malformed task UUID.",
        },
    },
)
def delete_task(
    task_id: UUID,
    service: TaskService = Depends(get_task_service),
) -> Response:
    """Hard-delete a task by UUID. Returns 204 with an empty body on success."""
    service.delete_task(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
