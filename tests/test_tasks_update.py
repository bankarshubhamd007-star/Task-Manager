"""Tests for PATCH /api/v1/tasks/{task_id} updates and state machine (T-16 to T-21)."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

TaskFactory = Callable[..., dict[str, Any]]


def test_update_status_valid_lifecycle_including_on_hold(
    client: TestClient,
    create_task: TaskFactory,
) -> None:
    task = create_task(title="Workflow task")
    tid = task["id"]

    # todo -> on_hold -> in_progress -> done -> in_progress
    steps = [(2, "on_hold"), (3, "in_progress"), (4, "done"), (5, "in_progress")]
    for expected_version, target in steps:
        res = client.patch(f"/api/v1/tasks/{tid}", json={"status": target})
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == target
        assert data["version"] == expected_version

    # in_progress -> todo
    back_to_todo = client.patch(f"/api/v1/tasks/{tid}", json={"status": "todo"})
    assert back_to_todo.status_code == 200
    assert back_to_todo.json()["status"] == "todo"
    assert back_to_todo.json()["version"] == 6

    # todo -> done (quick completion)
    quick_done = client.patch(f"/api/v1/tasks/{tid}", json={"status": "done"})
    assert quick_done.status_code == 200
    assert quick_done.json()["status"] == "done"
    assert quick_done.json()["version"] == 7


@pytest.mark.parametrize(
    ("start_status", "target_status"),
    [
        ("done", "todo"),
        ("done", "on_hold"),
        ("on_hold", "done"),
    ],
)
def test_update_status_disallowed_transitions_return_409(
    client: TestClient,
    create_task: TaskFactory,
    start_status: str,
    target_status: str,
) -> None:
    task = create_task(title="Restricted", status=start_status)
    res = client.patch(f"/api/v1/tasks/{task['id']}", json={"status": target_status})
    assert res.status_code == 409
    body = res.json()
    assert body["error"]["code"] == "INVALID_STATUS_TRANSITION"
    assert body["error"]["details"][0]["current"] == start_status
    assert body["error"]["details"][0]["requested"] == target_status


def test_update_same_status_is_idempotent_noop(
    client: TestClient,
    create_task: TaskFactory,
) -> None:
    task = create_task(title="Stable task")
    res = client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "todo"})
    assert res.status_code == 200
    data = res.json()
    assert data["version"] == 1
    assert data["updated_at"] == task["updated_at"]


def test_partial_update_title_and_clear_description(
    client: TestClient,
    create_task: TaskFactory,
) -> None:
    task = create_task(title="Original", description="Some notes")
    tid = task["id"]

    # Update title only — description preserved
    r1 = client.patch(f"/api/v1/tasks/{tid}", json={"title": "  Renamed  "})
    assert r1.status_code == 200
    assert r1.json()["title"] == "Renamed"
    assert r1.json()["description"] == "Some notes"
    assert r1.json()["version"] == 2

    # Explicitly clear description with null
    r2 = client.patch(f"/api/v1/tasks/{tid}", json={"description": None})
    assert r2.status_code == 200
    assert r2.json()["description"] is None
    assert r2.json()["title"] == "Renamed"
    assert r2.json()["version"] == 3


def test_update_with_matching_and_stale_version(
    client: TestClient,
    create_task: TaskFactory,
) -> None:
    task = create_task(title="Versioned")
    tid = task["id"]

    ok = client.patch(f"/api/v1/tasks/{tid}", json={"status": "in_progress", "version": 1})
    assert ok.status_code == 200
    assert ok.json()["version"] == 2

    stale = client.patch(f"/api/v1/tasks/{tid}", json={"title": "Overwrite", "version": 1})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"version": 1},
        {"title": None},
        {"title": "   "},
        {"status": None},
        {"status": "banana"},
        {"status": "DONE"},
        {"extra_field": "nope"},
    ],
)
def test_update_rejects_invalid_payloads(
    client: TestClient,
    create_task: TaskFactory,
    payload: dict[str, object],
) -> None:
    task = create_task(title="Target")
    res = client.patch(f"/api/v1/tasks/{task['id']}", json=payload)
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_update_nonexistent_and_malformed_id(client: TestClient) -> None:
    missing = client.patch(f"/api/v1/tasks/{uuid4()}", json={"status": "in_progress"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "TASK_NOT_FOUND"

    malformed = client.patch("/api/v1/tasks/bad-id", json={"status": "in_progress"})
    assert malformed.status_code == 422
