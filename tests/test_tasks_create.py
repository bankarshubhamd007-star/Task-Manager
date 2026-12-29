"""Tests for POST /api/v1/tasks creation and validation (T-02 to T-09)."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient


def test_create_task_minimal_payload(client: TestClient) -> None:
    response = client.post("/api/v1/tasks", json={"title": "Write API tests"})
    assert response.status_code == 201
    data = response.json()

    UUID(data["id"])  # valid UUID
    assert data["title"] == "Write API tests"
    assert data["description"] is None
    assert data["status"] == "todo"
    assert data["version"] == 1
    assert data["created_at"].endswith("Z")
    assert data["updated_at"].endswith("Z")
    assert response.headers["Location"].endswith(f"/api/v1/tasks/{data['id']}")
    assert response.headers["Cache-Control"] == "no-store"


def test_create_task_trims_whitespace_and_normalizes_blank_description(client: TestClient) -> None:
    response = client.post(
        "/api/v1/tasks",
        json={"title": "  Buy milk  ", "description": "   \n  "},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Buy milk"
    assert data["description"] is None


def test_create_task_preserves_multiline_description(client: TestClient) -> None:
    response = client.post(
        "/api/v1/tasks",
        json={"title": "Document API", "description": "  Line 1\nLine 2  "},
    )
    assert response.status_code == 201
    assert response.json()["description"] == "Line 1\nLine 2"


@pytest.mark.parametrize("title", ["A", "x" * 200])
def test_create_task_title_boundary_lengths(client: TestClient, title: str) -> None:
    response = client.post("/api/v1/tasks", json={"title": title})
    assert response.status_code == 201
    assert response.json()["title"] == title


@pytest.mark.parametrize("title", ["Fix bug 🐛", "日本語タスク", "Tâche café"])
def test_create_task_unicode_and_emoji_title(client: TestClient, title: str) -> None:
    response = client.post("/api/v1/tasks", json={"title": title})
    assert response.status_code == 201
    assert response.json()["title"] == title


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": ""},
        {"title": "   \t\n  "},
        {"title": "x" * 201},
        {"title": "bad\x00title"},
        {"title": "line1\nline2"},
        {"title": "tab\there"},
        {"title": 123},
        {"title": True},
        {"title": None},
        {"title": ["list"]},
        {"title": {"nested": "obj"}},
        {"title": "valid", "description": "x" * 2001},
        {"title": "valid", "description": "has\x00null"},
        {"title": "valid", "status": "done"},
        {"title": "valid", "id": "00000000-0000-0000-0000-000000000000"},
        {"title": "valid", "version": 99},
        {"title": "valid", "admin": True},
    ],
)
def test_create_task_rejects_invalid_payloads(
    client: TestClient,
    payload: dict[str, object],
) -> None:
    response = client.post("/api/v1/tasks", json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert isinstance(body["error"]["details"], list)
    assert len(body["error"]["details"]) >= 1
