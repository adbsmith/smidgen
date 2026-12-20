"""The commands for whoever runs the server, and the copies from before updates."""
import io
import logging
import sqlite3

import pytest

from app import db, manage

from .conftest import PASSWORD, make_client

SAM = "INSERT INTO users (id, username, password_hash, is_admin, created_at) VALUES (1, 'sam', '', 1, '2026-12-01')"


def answers(*texts):
    waiting = list(texts)
    return lambda _question: waiting.pop(0)


def test_new_password_for_someone_who_forgot_theirs(client, anonymous):
    assert "sam has a new password" in manage.change_password("Sam", answers("battery staple", "battery staple"))
    assert client.get("/api/profile").status_code == 401, "they're signed out everywhere"
    assert anonymous.post("/api/sign-in", json={"username": "sam", "password": PASSWORD}).status_code == 401
    assert anonymous.post("/api/sign-in", json={"username": "sam", "password": "battery staple"}).status_code == 200


@pytest.mark.parametrize("name, typed, problem", [
    ("alex", [], "These are: sam"),
    ("sam", ["battery staple", "battery stable"], "aren't the same"),
    ("sam", ["short", "short"], "at least 8"),
])
def test_password_problems(client, name, typed, problem):
    with pytest.raises(manage.Problem, match=problem):
        manage.change_password(name, answers(*typed))
    assert client.get("/api/profile").status_code == 200


def test_backup_and_restore(client, log, tmp_path):
    log("Bananas", 100, "g")
    copy = io.BytesIO()
    manage.backup(copy)
    path = tmp_path / "copy.db"
    path.write_bytes(copy.getvalue())
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)

    log("Bananas", 200, "g")
    assert manage.restore(io.BytesIO(copy.getvalue())) == "Restored. Accounts: 1. Foods logged: 1."
    day = client.get("/api/diary/2026-12-18").json()
    assert [entry["amount"] for meal in day["meals"].values() for entry in meal] == [100]
    # Search has an index of its own, which has to come along
    assert client.get("/api/foods/search", params={"q": "banana"}).json()


@pytest.mark.parametrize("content", [b"", b"not a database", b"SQLite format 3\x00 but not really"])
def test_restore_refuses_anything_else(client, content):
    with pytest.raises(manage.Problem, match="Nothing has changed"):
        manage.restore(io.BytesIO(content))
    assert client.get("/api/profile").status_code == 200


def test_restore_refuses_another_apps_database(client, tmp_path):
    path = tmp_path / "other.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE concerts (id INTEGER)")
    with pytest.raises(manage.Problem, match="isn't a copy"):
        manage.restore(io.BytesIO(path.read_bytes()))
    assert make_client().get("/api/session").json()["setup_needed"] is False


def test_an_update_keeps_a_copy_from_before(older_database, caplog):
    with caplog.at_level(logging.INFO, logger="app.db"):
        older_database("0003", SAM)
    (copy,) = db.copies()
    assert str(copy) in caplog.text
    assert db.revision_of(copy) == "0003"
    with sqlite3.connect(copy) as connection:
        assert connection.execute("SELECT username FROM users").fetchall() == [("sam",)]


def test_no_copy_when_there_is_nothing_to_update(client, tmp_path):
    db.migrate()
    db.use_database(tmp_path / "new" / "nutrition.db")
    db.migrate()
    assert db.copies() == []
    assert make_client().get("/api/session").json()["setup_needed"] is True


def test_only_the_newest_copies_are_kept(older_database, tmp_path):
    (tmp_path / "backups").mkdir()
    for month in ("07", "08", "09", "10"):
        (tmp_path / "backups" / f"2025-{month}-01-0800.db").touch()
    older_database("0003", SAM)
    assert [copy.stem for copy in db.copies()][:-1] == ["2025-09-01-0800", "2025-10-01-0800"]


def test_going_back_to_an_older_version(older_database, capsys):
    older_database("0003", SAM)
    (copy,) = db.copies()
    # What the next version would do, as far as this one can tell
    with db.engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO users (username, password_hash, is_admin, created_at) "
                                   "VALUES ('alex', '', 0, '2026-12-19')")
        connection.exec_driver_sql("UPDATE alembic_version SET version_num = '9999'")
    with pytest.raises(db.NewerDatabase, match=f"newer version.*restore {copy.stem}"):
        db.migrate()

    assert manage.main(["restore", copy.stem]) == 0
    assert "Accounts: 1" in capsys.readouterr().out
    db.migrate()
    assert db.copies() == [copy], "putting one back doesn't make another"


def test_names_the_copies_there_are(older_database, capsys):
    assert manage.main(["restore", "2026-12-01-0800"]) == 1
    assert "No update has made one yet" in capsys.readouterr().err
    older_database("0003", SAM)
    assert manage.main(["restore", "2026-12-01-0800"]) == 1
    assert db.copies()[0].stem in capsys.readouterr().err


def test_restore_refuses_a_copy_from_a_newer_version(client, tmp_path):
    copy = tmp_path / "copy.db"
    db.copy_to(copy)
    with sqlite3.connect(copy) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '9999'")
    with pytest.raises(manage.Problem, match="newer version"):
        manage.restore(io.BytesIO(copy.read_bytes()))
    assert client.get("/api/profile").status_code == 200


def test_usage(capsys):
    assert manage.main([]) == 2
    assert manage.main(["password"]) == 2
    assert "python -m app.manage backup" in capsys.readouterr().err
