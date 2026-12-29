"""SQLAlchemy database engine, session management, and SQLite FTS5 setup."""

import logging
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _configure_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    """Apply safe and performant SQLite PRAGMAs on each new connection."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=5000;")
    finally:
        cursor.close()


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create the parent folder for file-based SQLite URLs if it does not exist."""
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return
    raw_path = database_url[len(prefix) :]
    if not raw_path or raw_path == ":memory:":
        return
    db_path = Path(raw_path).expanduser()
    if db_path.parent and str(db_path.parent) not in (".", ""):
        db_path.parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy Engine for the given database URL."""
    _ensure_sqlite_parent_dir(database_url)
    is_sqlite = database_url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    db_engine = create_engine(
        database_url,
        connect_args=connect_args,
        future=True,
    )
    if is_sqlite:
        event.listen(db_engine, "connect", _configure_sqlite_pragmas)
    return db_engine


engine: Engine = create_db_engine(get_settings().database_url)
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)

FTS5_SCHEMA_STATEMENTS = (
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS records_fts USING fts5(
        title,
        content,
        type,
        status,
        due_date,
        content='records',
        content_rowid='id',
        tokenize='porter unicode61'
    );
    """,
    """
    CREATE TRIGGER IF NOT EXISTS records_ai AFTER INSERT ON records BEGIN
        INSERT INTO records_fts(rowid, title, content, type, status, due_date)
        VALUES (new.id, new.title, new.content, new.type, new.status, COALESCE(new.due_date, ''));
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS records_ad AFTER DELETE ON records BEGIN
        INSERT INTO records_fts(records_fts, rowid, title, content, type, status, due_date)
        VALUES ('delete', old.id, old.title, old.content, old.type, old.status, COALESCE(old.due_date, ''));
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS records_au AFTER UPDATE ON records BEGIN
        INSERT INTO records_fts(records_fts, rowid, title, content, type, status, due_date)
        VALUES ('delete', old.id, old.title, old.content, old.type, old.status, COALESCE(old.due_date, ''));
        INSERT INTO records_fts(rowid, title, content, type, status, due_date)
        VALUES (new.id, new.title, new.content, new.type, new.status, COALESCE(new.due_date, ''));
    END;
    """,
)


def init_db(target_engine: Engine | None = None) -> None:
    """Create ORM tables and SQLite FTS5 virtual table plus sync triggers."""
    # Ensure ORM models are imported and registered on Base.metadata.
    from app import models  # noqa: F401

    active_engine = target_engine or engine
    Base.metadata.create_all(bind=active_engine)

    if active_engine.dialect.name == "sqlite":
        with active_engine.begin() as conn:
            for statement in FTS5_SCHEMA_STATEMENTS:
                conn.execute(text(statement))
        logger.info("Initialized SQLite schema and FTS5 index.")


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and always close it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
