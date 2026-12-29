"""Tests for DELETE /api/v1/tasks/{task_id} (T-22 to T-23)."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

TaskFactory = Callable[..., dict[str, Any]]


def test_delete_task_and_verify_404_on_followup_get(
    client: TestClient,
    create_task: TaskFactory,
) -> None:
    keep = create_task(title="Keep me")
    victim = create_task(title="Delete me")

    deleted = client.delete(f"/api/v1/tasks/{victim['id']}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    after_get = client.get(f"/api/v1/tasks/{victim['id']}")
    assert after_get.status_code == 404
    assert after_get.json()["error"]["code"] == "TASK_NOT_FOUND"

    # Unrelated task remains untouched
    still_there = client.get(f"/api/v1/tasks/{keep['id']}")
    assert still_there.status_code == 200


def test_double_delete_returns_404(client: TestClient, create_task: TaskFactory) -> None:
    task = create_task(title="Once only")
    first = client.delete(f"/api/v1/tasks/{task['id']}")
    second = client.delete(f"/api/v1/tasks/{task['id']}")
    assert first.status_code == 204
    assert second.status_code == 404
    assert second.json()["error"]["code"] == "TASK_NOT_FOUND"


def test_delete_nonexistent_and_malformed_id(client: TestClient) -> None:
    missing = client.delete(f"/api/v1/tasks/{uuid4()}")
    assert missing.status_code == 404

    malformed = client.delete("/api/v1/tasks/not-a-uuid")
    assert malformed.status_code == 422
