"""Concurrency test verifying optimistic locking on real PostgreSQL (T-26)."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from task_manager.core.errors import VersionConflictError
from task_manager.repositories.sqlalchemy_repo import SQLAlchemyTaskRepository
from task_manager.schemas.task import TaskUpdate
from task_manager.services.task_service import TaskService


def test_concurrent_updates_with_same_version_allow_exactly_one(
    client: TestClient,
    session_factory: sessionmaker[Session],
    create_task: Callable[..., dict[str, Any]],
) -> None:
    task = create_task(title="Contended task")
    task_id = UUID(task["id"])
    barrier = Barrier(2)

    def attempt_update(new_title: str) -> str:
        with session_factory() as db:
            service = TaskService(SQLAlchemyTaskRepository(db))
            barrier.wait(timeout=5)
            try:
                service.update_task(
                    task_id,
                    TaskUpdate(title=new_title, version=1),
                )
                return "ok"
            except VersionConflictError:
                return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt_update, ["Writer A", "Writer B"]))

    assert sorted(results) == ["conflict", "ok"]

    final = client.get(f"/api/v1/tasks/{task_id}")
    assert final.status_code == 200
    data = final.json()
    assert data["version"] == 2
    assert data["title"] in {"Writer A", "Writer B"}
