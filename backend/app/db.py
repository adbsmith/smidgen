"""The SQLite database: its engine, sessions, and migrations."""
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

MIGRATIONS = Path(__file__).parent.parent / "migrations"


class Base(DeclarativeBase):
    pass


def make_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def set_pragmas(connection, _record):
        cursor = connection.cursor()
        # WAL lets people read while someone else writes
        cursor.execute("PRAGMA journal_mode = WAL")
        cursor.execute("PRAGMA synchronous = NORMAL")
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.execute("PRAGMA busy_timeout = 10000")
        cursor.close()

    return engine


engine = make_engine(settings.database_path)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def use_database(path: Path) -> None:
    """Point the app at another database file. The tests use this."""
    global engine
    engine.dispose()
    engine = make_engine(path)
    SessionLocal.configure(bind=engine)


def get_db() -> Iterator[Session]:
    """A session for one request. Routes commit what they change."""
    with SessionLocal() as session:
        yield session


def migrate() -> None:
    """Create the database, or bring an older one up to date."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def utcnow() -> datetime:
    """The current time in UTC. SQLite has no time zones, so it's stored without one."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
