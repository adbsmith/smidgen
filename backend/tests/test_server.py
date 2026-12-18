"""The server around the API: pages, headers, errors, and migrations."""
import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app import db
from app.config import settings
from app.models import Food
from app.nutrients import BY_KEY, GROUPS, NUTRIENTS


@pytest.fixture
def pages(tmp_path, monkeypatch):
    root = tmp_path / "static"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<!doctype html><title>Nutrition Tracker</title>")
    (root / "assets" / "app-1a2b3c.js").write_text("1")
    (root / "icon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("secret")
    monkeypatch.setattr(settings, "static_dir", root)
    return root


def test_every_page_gets_the_front_end(anonymous, pages):
    for path in ("/", "/recipes", "/foods/12/edit"):
        response = anonymous.get(path)
        assert "Nutrition Tracker" in response.text
        assert response.headers["cache-control"] == "no-cache"
    assert "immutable" in anonymous.get("/assets/app-1a2b3c.js").headers["cache-control"]
    assert anonymous.get("/icon.svg").headers["cache-control"] == "no-cache"
    assert anonymous.get("/assets/gone.js").status_code == 404, "a missing script must not come back as a page"
    assert anonymous.head("/").status_code == 200


@pytest.mark.parametrize("path", ["/../secret.txt", "/..%2fsecret.txt", "/assets/..%2f..%2fsecret.txt", "/%2e%2e/secret.txt"])
def test_files_outside_the_front_end_are_out_of_reach(anonymous, pages, path):
    assert "secret" not in anonymous.get(path).text


def test_security_headers(anonymous, pages):
    headers = anonymous.get("/").headers
    assert "script-src 'self' 'wasm-unsafe-eval';" in headers["content-security-policy"]
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert "camera=(self)" in headers["permissions-policy"]
    assert "strict-transport-security" not in headers
    assert anonymous.get("/api/session").headers["cache-control"] == "no-store"


def test_https_setting(anonymous, pages, monkeypatch):
    monkeypatch.setattr(settings, "force_https", True)
    assert "strict-transport-security" in anonymous.get("/").headers
    response = anonymous.post("/api/setup", json={"username": "sam", "password": "correct horse"})
    assert "Secure" in response.headers["set-cookie"]


def test_unknown_api_addresses_are_not_pages(client, anonymous, pages):
    assert client.get("/api/nope").json() == {"detail": "There's nothing at that address."}
    assert anonymous.get("/api/nope").status_code == 401


def test_huge_requests_are_refused(client):
    response = client.post("/api/foods", content=b"x", headers={"Content-Length": str(10**9)})
    assert response.status_code == 413


def test_health_check(anonymous):
    assert anonymous.get("/health").text == "ok"


def test_nutrient_list(anonymous):
    data = anonymous.get("/api/nutrients").json()
    assert [g["key"] for g in data["groups"]] == [key for key, _ in GROUPS]
    assert len(data["nutrients"]) == len(NUTRIENTS) == len(BY_KEY)
    for nutrient in NUTRIENTS:
        assert nutrient.group in dict(GROUPS)
        assert nutrient.parent is None or BY_KEY[nutrient.parent].group == nutrient.group
        assert nutrient.usda or nutrient.key in ("omega_3", "omega_6")


def test_migrations_match_the_models():
    """Fails when a table in models.py was changed without a migration."""
    with db.engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={
            "include_object": lambda _o, name, type_, _r, _c: not (type_ == "table" and name.startswith("foods_fts")),
        })
        assert compare_metadata(context, db.Base.metadata) == []


def test_search_index_follows_the_foods_table(session):
    def found(word):
        return session.connection().exec_driver_sql(
            "SELECT count(*) FROM foods_fts WHERE foods_fts MATCH ?", (word,)
        ).scalar()

    food = Food(source="custom", name="Quince paste", nutrients={}, incomplete=[])
    session.add(food)
    session.flush()
    assert found("quince") == 1
    food.name = "Membrillo"
    session.flush()
    assert (found("quince"), found("membrillo")) == (0, 1)
    session.delete(food)
    session.flush()
    assert found("membrillo") == 0
