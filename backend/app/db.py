"""The SQLite database: its engine, sessions, migrations, and the copies made before those."""
import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import __version__
from .config import settings

logger = logging.getLogger(__name__)

MIGRATIONS = Path(__file__).parent.parent / "migrations"
# How many copies from before updates to keep
COPIES_KEPT = 3


class Base(DeclarativeBase):
    pass


class NewerDatabase(Exception):
    """A newer version of the app has changed the database, so this one can't use it."""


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


def migrate(keep_copy: bool = True) -> None:
    """Create the database, or bring an older one up to date. Before that, a copy of the older one is kept."""
    config = _migrations()
    revision = revision_of(_path())
    if revision not in (None, ScriptDirectory.from_config(config).get_current_head()):
        if revision not in known_revisions():
            raise NewerDatabase(_how_to_go_on())
        if keep_copy:
            _keep_a_copy()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def _migrations() -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    return config


def known_revisions() -> set[str]:
    """Every state of the database that this version of the app can start from."""
    return {script.revision for script in ScriptDirectory.from_config(_migrations()).walk_revisions()}


def revision_of(database: Path) -> str | None:
    """The last migration that a database had. None if it's still empty."""
    with closing(sqlite3.connect(database)) as connection:
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'alembic_version'").fetchone():
            return None
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        return row[0] if row else None


# --- Copies ---


def _path() -> Path:
    return Path(engine.url.database)


def copy_to(target: Path) -> None:
    """Copy the whole database into one file. People can go on using the app meanwhile."""
    with closing(sqlite3.connect(_path())) as source, closing(sqlite3.connect(target)) as copy:
        source.backup(copy)
        # So it's all in one file
        copy.execute("PRAGMA journal_mode = DELETE")


def copies() -> list[Path]:
    """The copies from before updates, with the oldest first."""
    return sorted((_path().parent / "backups").glob("*.db"))


def _keep_a_copy() -> None:
    copy = _path().parent / "backups" / f"{datetime.now():%Y-%m-%d-%H%M}.db"
    copy.parent.mkdir(exist_ok=True)
    # Only gets its name once it's complete
    unfinished = copy.with_suffix(".unfinished")
    unfinished.unlink(missing_ok=True)
    copy_to(unfinished)
    unfinished.replace(copy)
    logger.info("This version changes the database. A copy from before that is in %s", copy)
    for old in copies()[:-COPIES_KEPT]:
        old.unlink()


def _how_to_go_on() -> str:
    """What to do about a database from a newer version."""
    known = known_revisions()
    copy = next((copy for copy in reversed(copies()) if revision_of(copy) in known), None)
    return (
        f"A newer version of Smidgen has changed this database, and version {__version__} can't use it. "
        "Go back to the newer version, or put back "
        + (f"the copy from before that update: python -m app.manage restore {copy.stem}" if copy else "an older backup")
        + " (the deployment guide has the steps)."
    )


def utcnow() -> datetime:
    """The current time in UTC. SQLite has no time zones, so it's stored without one."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
