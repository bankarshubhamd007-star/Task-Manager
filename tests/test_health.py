"""Tests for GET /health endpoint (T-01 + DB failure 503)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from task_manager.api.deps import is_db_healthy
from task_manager.db.session import check_db_connection, create_db_engine


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    assert "X-Request-ID" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


def test_health_returns_503_when_db_unreachable(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[is_db_healthy] = lambda: False
    response = client.get("/health")
    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_check_db_connection_returns_false_on_bad_url() -> None:
    bad_engine = create_db_engine("postgresql+psycopg://invalid:invalid@127.0.0.1:1/nope")
    try:
        assert check_db_connection(bad_engine) is False
    finally:
        bad_engine.dispose()
