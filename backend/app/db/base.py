from collections.abc import Generator
from functools import lru_cache
from typing import Any

from fastapi import Request
from sqlalchemy import Engine, MetaData, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


@lru_cache(maxsize=8)
def build_engine(database_url: str | None = None) -> Engine:
    """Create and cache a SQLAlchemy 2.0 engine configured for PostgreSQL or SQLite."""
    url = database_url or get_settings().database_url
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    engine = create_engine(url, future=True, pool_pre_ping=True, connect_args=connect_args)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        @event.listens_for(engine, "savepoint")
        def _savepoint_inside_transaction(connection: Any, _name: str) -> None:
            # sqlite3 starts a transaction only before a write. A savepoint opened before any write
            # would then stand alone, and its release would commit rows that a later rollback must undo.
            if not connection.connection.dbapi_connection.in_transaction:
                connection.exec_driver_sql("BEGIN")

    return engine


def create_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Create a transactional SQLAlchemy Session factory."""
    engine = build_engine(database_url)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db_session(request: Request) -> Generator[Session]:
    """FastAPI dependency yielding a transactional database session."""
    app_settings = getattr(request.app.state, "settings", None)
    database_url = app_settings.database_url if app_settings is not None else None
    session_local = create_session_factory(database_url)
    session = session_local()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
