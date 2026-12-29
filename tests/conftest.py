"""Shared pytest fixtures backed by the isolated PostgreSQL test database."""

from collections.abc import Callable, Generator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session, sessionmaker

from task_manager.api.deps import is_db_healthy
from task_manager.core.config import get_settings
from task_manager.db.session import Base, build_session_factory, create_db_engine, get_db, init_db
from task_manager.main import create_app
from task_manager.models import Task


@pytest.fixture(scope="session")
def test_engine() -> Generator[Engine, None, None]:
    """Create a dedicated SQLAlchemy engine pointing at TEST_DATABASE_URL."""
    url = get_settings().test_database_url
    if not url:
        pytest.fail("TEST_DATABASE_URL must be configured in .env to run PostgreSQL tests.")
    engine = create_db_engine(url, pool_size=5, max_overflow=10)
    Base.metadata.drop_all(bind=engine)
    init_db(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def session_factory(test_engine: Engine) -> sessionmaker[Session]:
    """Session factory bound to the PostgreSQL test engine."""
    return build_session_factory(test_engine)


@pytest.fixture(autouse=True)
def clean_tasks_table(session_factory: sessionmaker[Session]) -> Generator[None, None, None]:
    """Ensure every test starts and ends with an empty tasks table."""
    with session_factory() as db:
        db.execute(delete(Task))
        db.commit()
    yield
    with session_factory() as db:
        db.execute(delete(Task))
        db.commit()


@pytest.fixture
def app(
    test_engine: Engine,
    session_factory: sessionmaker[Session],
) -> FastAPI:
    """Build a fresh FastAPI app wired to the isolated PostgreSQL test DB."""
    application = create_app(initialize_db=False)

    def override_get_db() -> Generator[Session, None, None]:
        db = session_factory()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def override_is_db_healthy() -> bool:
        from task_manager.db.session import check_db_connection

        return check_db_connection(test_engine)

    application.dependency_overrides[get_db] = override_get_db
    application.dependency_overrides[is_db_healthy] = override_is_db_healthy
    return application


@pytest.fixture
def client(app: FastAPI) -> Generator[TestClient, None, None]:
    """HTTP TestClient against the test FastAPI application."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def create_task(client: TestClient) -> Callable[..., dict[str, Any]]:
    """Factory fixture that creates a task via POST and returns its JSON body."""

    def _create(
        title: str = "Sample task",
        description: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"title": title}
        if description is not None:
            payload["description"] = description
        response = client.post("/api/v1/tasks", json=payload)
        assert response.status_code == 201, response.text
        created: dict[str, Any] = response.json()

        if status is not None and status != "todo":
            if status == "done":
                patch = client.patch(f"/api/v1/tasks/{created['id']}", json={"status": "done"})
            else:
                patch = client.patch(f"/api/v1/tasks/{created['id']}", json={"status": status})
            assert patch.status_code == 200, patch.text
            created = patch.json()

        return created

    return _create
