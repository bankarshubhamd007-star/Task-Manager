"""Task status enum and lifecycle transition state machine."""

from enum import StrEnum

from task_manager.core.errors import InvalidStatusTransitionError


class TaskStatus(StrEnum):
    """Supported lifecycle states for a task."""

    TODO = "todo"
    IN_PROGRESS = "in_progress"
    ON_HOLD = "on_hold"
    DONE = "done"


# Explicit state machine:
# - Tasks on hold must move back to 'todo' or 'in_progress' before completion.
# - Completed tasks must be reopened to 'in_progress' (cannot jump to 'todo'/'on_hold').
ALLOWED_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.TODO: frozenset({TaskStatus.IN_PROGRESS, TaskStatus.ON_HOLD, TaskStatus.DONE}),
    TaskStatus.IN_PROGRESS: frozenset({TaskStatus.TODO, TaskStatus.ON_HOLD, TaskStatus.DONE}),
    TaskStatus.ON_HOLD: frozenset({TaskStatus.TODO, TaskStatus.IN_PROGRESS}),
    TaskStatus.DONE: frozenset({TaskStatus.IN_PROGRESS}),
}


def validate_transition(current: TaskStatus, target: TaskStatus) -> None:
    """Validate that moving a task from current to target status is allowed.

    Same-status transitions are treated as idempotent no-ops and allowed.
    Raises InvalidStatusTransitionError (409 Conflict) for disallowed jumps.
    """
    if current == target:
        return
    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidStatusTransitionError(current.value, target.value)
