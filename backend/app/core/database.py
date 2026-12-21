"""SQLAlchemy database engine, SQLite WAL configuration, and session management."""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _ensure_sqlite_directory(database_url: str) -> None:
    """Create parent directory for file-based SQLite databases if missing."""
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return
    raw_path = database_url[len(prefix) :]
    if not raw_path or raw_path == ":memory:":
        return
    db_path = Path(raw_path)
    if not db_path.is_absolute():
        # Resolve relative to repository root so CWD differences do not split DB files
        root_dir = Path(__file__).resolve().parents[3]
        db_path = root_dir / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)


def _normalize_sqlite_url(database_url: str) -> str:
    """Resolve relative file-based SQLite URLs against the repository root."""
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return database_url
    raw_path = database_url[len(prefix) :]
    if not raw_path or raw_path == ":memory:":
        return database_url
    db_path = Path(raw_path)
    if not db_path.is_absolute():
        root_dir = Path(__file__).resolve().parents[3]
        db_path = (root_dir / db_path).resolve()
    return f"sqlite:///{db_path.as_posix()}"


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy engine with SQLite WAL/FK pragmas."""
    url = database_url or get_settings().database_url
    _ensure_sqlite_directory(url)
    normalized_url = _normalize_sqlite_url(url)

    connect_args: dict[str, object] = {}
    if normalized_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    db_engine = create_engine(
        normalized_url,
        connect_args=connect_args,
        future=True,
        pool_pre_ping=True,
    )

    if normalized_url.startswith("sqlite"):

        @event.listens_for(db_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

    return db_engine


engine: Engine = create_db_engine()
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def init_db(target_engine: Engine | None = None) -> None:
    """Create all database tables defined on Base metadata."""
    # Import models so metadata is populated before create_all
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and close it safely."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
