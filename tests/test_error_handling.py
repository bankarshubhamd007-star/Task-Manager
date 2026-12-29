"""Tests for protocol errors, security headers, logging, and error hygiene (T-24 to T-25)."""

import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from task_manager.api.deps import get_task_service
from task_manager.core.errors import AppError, EmptyUpdateError
from task_manager.core.logging import JsonFormatter, configure_logging, request_id_ctx
from task_manager.models import Task


def test_malformed_json_returns_400(client: TestClient) -> None:
    res = client.post(
        "/api/v1/tasks",
        content="{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_JSON"


def test_wrong_content_type_returns_415(client: TestClient) -> None:
    post_res = client.post(
        "/api/v1/tasks",
        content="plain text",
        headers={"Content-Type": "text/plain"},
    )
    assert post_res.status_code == 415
    assert post_res.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"

    patch_res = client.patch(
        "/api/v1/tasks/00000000-0000-0000-0000-000000000000",
        content="<xml/>",
        headers={"Content-Type": "application/xml"},
    )
    assert patch_res.status_code == 415


def test_method_not_allowed_returns_normalized_405(client: TestClient) -> None:
    res = client.put("/api/v1/tasks", json={"title": "not allowed"})
    assert res.status_code == 405
    assert res.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_request_id_propagated_and_security_headers_set(client: TestClient) -> None:
    custom_id = "trace-abc-123"
    res = client.get("/api/v1/tasks", headers={"X-Request-ID": custom_id})
    assert res.status_code == 200
    assert res.headers["X-Request-ID"] == custom_id
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["Referrer-Policy"] == "no-referrer"
    assert res.headers["Cache-Control"] == "no-store"


def test_unhandled_exception_hides_traceback(app: FastAPI) -> None:
    def exploding_service() -> object:
        raise RuntimeError("secret-db-password-must-not-leak")

    app.dependency_overrides[get_task_service] = exploding_service
    with TestClient(app, raise_server_exceptions=False) as safe_client:
        res = safe_client.get("/api/v1/tasks")

    assert res.status_code == 500
    body = res.json()
    assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert "secret-db-password" not in res.text
    assert "Traceback" not in res.text
    assert body["error"]["request_id"] == res.headers["X-Request-ID"]


def test_json_formatter_includes_request_id_and_exception() -> None:
    configure_logging("INFO")
    token = request_id_ctx.set("req-xyz")
    try:
        try:
            raise ValueError("boom")
        except ValueError:
            import sys

            record = logging.LogRecord(
                name="test",
                level=logging.ERROR,
                pathname=__file__,
                lineno=1,
                msg="failure",
                args=(),
                exc_info=sys.exc_info(),
            )
            record.extra_key = "extra_val"
            parsed = json.loads(JsonFormatter().format(record))
    finally:
        request_id_ctx.reset(token)

    assert parsed["request_id"] == "req-xyz"
    assert parsed["extra_key"] == "extra_val"
    assert "ValueError: boom" in parsed["exception"]


def test_domain_error_classes_and_task_repr() -> None:
    err = AppError("generic problem")
    assert err.status_code == 400
    empty = EmptyUpdateError()
    assert empty.status_code == 422
    task = Task(title="Repr task", status="todo", version=1)
    assert "Repr task" in repr(task)
