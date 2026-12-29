"""SQLAlchemy 2.0 PostgreSQL engine, pooling, declarative Base, and session dependency."""

from typing import TYPE_CHECKING

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from task_manager.core.config import get_settings

if TYPE_CHECKING:
    from collections.abc import Generator


class Base(DeclarativeBase):
    """Shared SQLAlchemy 2.0 declarative base class for all ORM models."""


def create_db_engine(
    database_url: str,
    *,
    pool_size: int = 5,
    max_overflow: int = 10,
    pool_recycle: int = 1800,
    echo: bool = False,
) -> Engine:
    """Create a PostgreSQL SQLAlchemy engine configured for production reliability."""
    return create_engine(
        database_url,
        echo=echo,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_recycle=pool_recycle,
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a sessionmaker bound to the provided engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


_settings = get_settings()
engine: Engine = create_db_engine(
    _settings.database_url,
    pool_size=_settings.db_pool_size,
    max_overflow=_settings.db_max_overflow,
    pool_recycle=_settings.db_pool_recycle_seconds,
    echo=_settings.db_echo,
)
SessionLocal: sessionmaker[Session] = build_session_factory(engine)


def init_db(target_engine: Engine | None = None) -> None:
    """Create all registered ORM tables if they do not already exist."""
    Base.metadata.create_all(bind=target_engine or engine)


def check_db_connection(target_engine: Engine | None = None) -> bool:
    """Ping the database with a lightweight SELECT 1 query."""
    try:
        with (target_engine or engine).connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        return False
    return True


def get_db() -> "Generator[Session, None, None]":
    """FastAPI dependency yielding a request-scoped DB session with rollback safety."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
