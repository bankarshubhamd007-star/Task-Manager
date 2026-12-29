"""Tests for GET /api/v1/tasks and GET /api/v1/tasks/{task_id} (T-10 to T-15)."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

TaskFactory = Callable[..., dict[str, Any]]


def test_list_tasks_empty_db(client: TestClient) -> None:
    response = client.get("/api/v1/tasks")
    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
        "has_more": False,
    }


def test_list_tasks_pagination(client: TestClient, create_task: TaskFactory) -> None:
    for i in range(5):
        create_task(title=f"Task {i}")

    page1 = client.get("/api/v1/tasks?sort_by=title&order=asc&limit=2&offset=0")
    assert page1.status_code == 200
    b1 = page1.json()
    assert b1["total"] == 5
    assert [t["title"] for t in b1["items"]] == ["Task 0", "Task 1"]
    assert b1["has_more"] is True

    page3 = client.get("/api/v1/tasks?sort_by=title&order=asc&limit=2&offset=4")
    assert page3.status_code == 200
    b3 = page3.json()
    assert b3["total"] == 5
    assert [t["title"] for t in b3["items"]] == ["Task 4"]
    assert b3["has_more"] is False


def test_list_tasks_offset_beyond_total(client: TestClient, create_task: TaskFactory) -> None:
    create_task(title="Only one")
    response = client.get("/api/v1/tasks?offset=50")
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["total"] == 1
    assert body["has_more"] is False


def test_list_tasks_filter_by_status_including_on_hold(
    client: TestClient,
    create_task: TaskFactory,
) -> None:
    create_task(title="Todo item", status="todo")
    create_task(title="Active item", status="in_progress")
    create_task(title="Paused item", status="on_hold")
    create_task(title="Finished item", status="done")

    res = client.get("/api/v1/tasks?status=on_hold")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 1
    assert body["items"][0]["title"] == "Paused item"
    assert body["items"][0]["status"] == "on_hold"


def test_list_tasks_search_escapes_wildcards_and_sqli(
    client: TestClient,
    create_task: TaskFactory,
) -> None:
    create_task(title="Progress 100%_complete")
    create_task(title="Progress 1000 complete")
    create_task(title="Unrelated task")

    wildcard = client.get("/api/v1/tasks", params={"q": "100%_"})
    assert wildcard.status_code == 200
    assert wildcard.json()["total"] == 1
    assert wildcard.json()["items"][0]["title"] == "Progress 100%_complete"

    sqli = client.get("/api/v1/tasks", params={"q": "' OR 1=1 --"})
    assert sqli.status_code == 200
    assert sqli.json()["total"] == 0


def test_list_tasks_sorting_desc_and_asc(client: TestClient, create_task: TaskFactory) -> None:
    create_task(title="Charlie")
    create_task(title="Alpha")
    create_task(title="Bravo")

    asc = client.get("/api/v1/tasks?sort_by=title&order=asc")
    assert [t["title"] for t in asc.json()["items"]] == ["Alpha", "Bravo", "Charlie"]

    desc = client.get("/api/v1/tasks?sort_by=title&order=desc")
    assert [t["title"] for t in desc.json()["items"]] == ["Charlie", "Bravo", "Alpha"]


@pytest.mark.parametrize(
    "query_string",
    [
        "limit=0",
        "limit=-1",
        "limit=101",
        "offset=-1",
        "status=unknown",
        "status=TODO",
        "sort_by=password",
        "order=sideways",
        f"q={'a' * 101}",
    ],
)
def test_list_tasks_invalid_query_params(client: TestClient, query_string: str) -> None:
    response = client.get(f"/api/v1/tasks?{query_string}")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_get_task_by_id_existing_and_uppercase_uuid(
    client: TestClient,
    create_task: TaskFactory,
) -> None:
    created = create_task(title="Find me")
    res = client.get(f"/api/v1/tasks/{created['id'].upper()}")
    assert res.status_code == 200
    assert res.json()["id"] == created["id"]


def test_get_task_not_found_and_malformed_uuid(client: TestClient) -> None:
    missing = client.get(f"/api/v1/tasks/{uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "TASK_NOT_FOUND"

    malformed = client.get("/api/v1/tasks/not-a-uuid")
    assert malformed.status_code == 422
    assert malformed.json()["error"]["code"] == "VALIDATION_ERROR"
