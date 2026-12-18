"""The commands for whoever runs the server."""
import io
import sqlite3

import pytest

from app import manage

from .conftest import PASSWORD, make_client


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


def test_usage(capsys):
    assert manage.main([]) == 2
    assert manage.main(["password"]) == 2
    assert "python -m app.manage backup" in capsys.readouterr().err
