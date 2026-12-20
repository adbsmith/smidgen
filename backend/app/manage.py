"""
Chores for whoever runs the server.

    python -m app.manage password NAME     give someone a new password
    python -m app.manage backup > FILE     copy the database, even while the app is running
    python -m app.manage restore < FILE    put a copy back
    python -m app.manage restore NAME      put back the copy from before an update

docs/deployment.md has the commands for Docker.
"""
import getpass
import shutil
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import BinaryIO

from fastapi import HTTPException
from sqlalchemy import func, select

from . import db
from .models import DiaryEntry, User
from .routes.accounts import find_user, set_password
from .security import check_new_password


class Problem(Exception):
    """Something to tell the person at the keyboard, instead of a traceback."""


def change_password(name: str, ask: Callable[[str], str] = getpass.getpass) -> str:
    with db.SessionLocal() as session:
        user = find_user(session, name)
        if user is None:
            names = ", ".join(session.scalars(select(User.username).order_by(User.username)))
            raise Problem(f"There's no account named {name}. These are: {names or 'none yet'}")
        password = ask(f"New password for {user.username}: ")
        if password != ask("The same again: "):
            raise Problem("Those two aren't the same. Nothing has changed.")
        try:
            check_new_password(password)
        except HTTPException as error:
            raise Problem(error.detail) from error
        set_password(session, user, password)
        session.commit()
        return f"{user.username} has a new password, and is signed out everywhere"


def backup(out: BinaryIO) -> None:
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "copy.db"
        db.copy_to(copy)
        with copy.open("rb") as file:
            shutil.copyfileobj(file, out)


def restore(incoming: BinaryIO) -> str:
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "copy.db"
        with copy.open("wb") as file:
            shutil.copyfileobj(incoming, file)
        with closing(sqlite3.connect(copy)) as source:
            try:
                healthy = source.execute("PRAGMA integrity_check").fetchone() == ("ok",)
                source.execute("SELECT count(*) FROM diary_entries, alembic_version")
            except sqlite3.DatabaseError as error:
                raise Problem("That isn't a copy of this app's database. Nothing has changed.") from error
            if not healthy:
                raise Problem("That copy is damaged. Nothing has changed.")
            if db.revision_of(copy) not in db.known_revisions():
                raise Problem("That copy is from a newer version of Smidgen. Nothing has changed.")
            db.engine.dispose()
            with closing(sqlite3.connect(db.engine.url.database)) as target:
                source.backup(target)
    # The copy may come from an older version of the app
    db.migrate(keep_copy=False)
    with db.SessionLocal() as session:
        people, entries = session.scalar(select(func.count(User.id))), session.scalar(select(func.count(DiaryEntry.id)))
    return f"Restored. Accounts: {people}. Foods logged: {entries}."


def from_before_an_update(name: str) -> Path:
    copies = {copy.stem: copy for copy in db.copies()}
    if copy := copies.get(Path(name).stem):
        return copy
    raise Problem(f"There's no copy named {name}. " + names_of_copies())


def names_of_copies() -> str:
    names = ", ".join(copy.stem for copy in db.copies())
    return f"From before updates, there are: {names}" if names else "No update has made one yet."


def main(arguments: list[str]) -> int:
    try:
        match arguments:
            case ["password", name]:
                print(change_password(name))
            case ["backup"]:
                if sys.stdout.isatty():
                    raise Problem("Send the copy to a file: python -m app.manage backup > nutrition.db")
                backup(sys.stdout.buffer)
            case ["restore"]:
                if sys.stdin.isatty():
                    raise Problem(f"Say which copy to put back. {names_of_copies()}")
                print(restore(sys.stdin.buffer))
            case ["restore", name]:
                with from_before_an_update(name).open("rb") as copy:
                    print(restore(copy))
            case _:
                print(__doc__, file=sys.stderr)
                return 2
    except Problem as problem:
        print(problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
