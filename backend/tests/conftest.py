"""Shared pieces for the tests: an empty database for each one, and a few foods."""
import csv
import io
import os
import shutil
import tempfile
import zipfile

# Before anything from the app is imported, so it never touches a real database
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["LOAD_FOODS"] = "false"
for name in ("MEALIE_URL", "MEALIE_API_TOKEN", "FDC_API_KEY", "FORCE_HTTPS", "OPEN_FOOD_FACTS", "CONTACT_EMAIL"):
    os.environ.pop(name, None)

import bcrypt

# Real password hashing is slow on purpose, which the tests don't need
_gensalt = bcrypt.gensalt
bcrypt.gensalt = lambda rounds=4: _gensalt(4)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db, security
from app.main import app
from app.models import Food
from app.sources import usda

HEADERS = {"X-Requested-With": "nutrition-tracker"}
PASSWORD = "correct horse"


@pytest.fixture(scope="session")
def blank_database(tmp_path_factory):
    """A migrated database to copy, because running the migrations for every test is slow."""
    path = tmp_path_factory.mktemp("blank") / "nutrition.db"
    db.use_database(path)
    db.migrate()
    with db.engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    return path


@pytest.fixture(autouse=True)
def database(blank_database, tmp_path):
    path = tmp_path / "nutrition.db"
    shutil.copy(blank_database, path)
    db.use_database(path)
    for limiter in security.rate_limits.values():
        limiter.clear()
    yield path
    db.engine.dispose()


@pytest.fixture
def session():
    with db.SessionLocal() as s:
        yield s


def make_client() -> TestClient:
    return TestClient(app, headers=HEADERS)


@pytest.fixture
def anonymous():
    """A browser that isn't signed in."""
    return make_client()


@pytest.fixture
def client():
    """The first account, an admin, signed in."""
    c = make_client()
    assert c.post("/api/setup", json={"username": "sam", "password": PASSWORD}).status_code == 201
    return c


@pytest.fixture
def other(client):
    """A second account, not an admin, signed in."""
    client.post("/api/users", json={"username": "alex", "password": PASSWORD})
    c = make_client()
    assert c.post("/api/sign-in", json={"username": "alex", "password": PASSWORD}).status_code == 200
    return c


# --- USDA data ---

# number: (id in the file, name, unit)
NUTRIENTS = {
    "208": ("1008", "Energy", "KCAL"), "957": ("2047", "Energy (Atwater General Factors)", "KCAL"),
    "958": ("2048", "Energy (Atwater Specific Factors)", "KCAL"), "203": ("1003", "Protein", "G"),
    "204": ("1004", "Total lipid (fat)", "G"), "205": ("1005", "Carbohydrate, by difference", "G"),
    "291": ("1079", "Fiber, total dietary", "G"), "269": ("2000", "Total Sugars", "G"),
    "269.3": ("1063", "Sugars, Total NLEA", "G"), "307": ("1093", "Sodium, Na", "MG"),
    "306": ("1092", "Potassium, K", "MG"), "401": ("1162", "Vitamin C, total ascorbic acid", "MG"),
    "324": ("1110", "Vitamin D (D2 + D3), International Units", "IU"),
    "619": ("1270", "PUFA 18:3", "G"), "851": ("1404", "PUFA 18:3 n-3 c,c,c (ALA)", "G"),
    "629": ("1278", "PUFA 20:5 n-3 (EPA)", "G"), "621": ("1272", "PUFA 22:6 n-3 (DHA)", "G"),
}

# (NDB number, name, category, {nutrient number: amount}, [(amount, unit ID, description, modifier, grams)])
SR_FOODS = [
    (9040, "Bananas, raw", "9", {"208": 89, "203": 1.09, "204": 0.33, "205": 22.84, "291": 2.6, "306": 358, "401": 8.7},
     [(1, "9999", "", "cup, mashed", 225), (1, "9999", "", 'medium (7" to 7-7/8" long)', 118),
      (1, "9999", "", "NLEA serving", 126)]),
    (11944, "Pepper, banana, raw", "11", {"208": 27, "203": 1.66, "204": 0.45, "205": 5.35}, []),
    (1123, "Egg, whole, raw, fresh", "1", {"208": 143, "203": 12.56, "204": 9.51, "205": 0.72, "307": 142, "324": 82},
     [(1, "9999", "", "medium", 44), (1, "9999", "", "large", 50)]),
    (1129, "Egg, whole, cooked, hard-boiled", "1", {"208": 155, "203": 12.58, "204": 10.61, "205": 1.12},
     [(1, "9999", "", "cup, chopped", 136), (1, "9999", "", "large", 50)]),
    (20044, "Rice, white, long-grain, regular, raw, enriched", "20", {"208": 365, "203": 7.13, "204": 0.66, "205": 79.95},
     [(1, "9999", "", "cup", 185)]),
    (20045, "Rice, white, long-grain, regular, cooked, enriched", "20", {"208": 130, "203": 2.69, "204": 0.28, "205": 28.17},
     [(1, "9999", "", "cup", 158)]),
    (4053, "Oil, olive, salad or cooking", "4", {"208": 884, "203": 0, "204": 100, "205": 0, "619": 0.761},
     [(1, "9999", "", "tablespoon", 13.5), (1, "9999", "", "cup", 216)]),
    (2047, "Salt, table", "2", {"208": 0, "203": 0, "204": 0, "205": 0, "307": 38758}, [(1, "9999", "", "tsp", 6)]),
    (1009, "Cheese, cheddar", "1", {"208": 403, "203": 24.9, "204": 33.14, "205": 1.28, "307": 621},
     [(1, "9999", "", "cup, diced", 132), (1, "9999", "", "cup, melted", 244), (1, "9999", "", "cup, shredded", 113)]),
    (11215, "Garlic, raw", "11", {"208": 149, "203": 6.36, "204": 0.5, "205": 33.06, "401": 31.2},
     [(1, "9999", "", "clove", 3), (3, "9999", "", "cloves", 9)]),
    (11282, "Onions, raw", "11", {"208": 40, "203": 1.1, "204": 0.1, "205": 9.34, "401": 7.4},
     [(1, "9999", "", "cup, chopped", 160), (1, "9999", "", 'medium (2-1/2" dia)', 110)]),
    (13317, "Beef, chuck, roast, cooked", "13", {"208": 209, "203": 32.5, "204": 8, "205": -0.2},
     [(1, "9999", "", "piece, cooked, excluding refuse (yield from 1 lb raw meat with refuse)", 266),
      (3, "9999", "", "oz", 85)]),
    (15236, "Fish, salmon, Atlantic, farmed, raw", "15",
     {"208": 208, "203": 20.42, "204": 13.42, "205": 0, "619": 0.36, "851": 0.148, "629": 0.862, "621": 1.104}, []),
    (3000, "Babyfood, banana, strained", "3", {"208": 91, "203": 1, "204": 0.2, "205": 21}, []),
    (99999, "A food with no calories listed", "9", {"203": 1}, []),
]
FOUNDATION_FOODS = [
    (100001, "Milk, whole, 3.25% milkfat, with added vitamin D", "1",
     {"957": 61.2, "958": 60.4, "203": 3.27, "204": 3.2, "205": 4.63, "269.3": 4.81},
     [(1, "1000", "", "", 249), (1, "1118", "", "", 240)]),
]
CATEGORIES = {
    "1": "Dairy and Egg Products", "2": "Spices and Herbs", "3": "Baby Foods", "4": "Fats and Oils",
    "9": "Fruits and Fruit Juices", "11": "Vegetables and Vegetable Products", "13": "Beef Products",
    "15": "Finfish and Shellfish Products", "20": "Cereal Grains and Pasta",
}


def make_usda_zip(path, foods, data_type, first_id=170000):
    """A file laid out like one of USDA's CSV downloads."""
    ids = {food[0]: str(first_id + i) for i, food in enumerate(foods)}
    ndb_file = {"sr_legacy_food": "sr_legacy_food.csv", "foundation_food": "foundation_food.csv"}[data_type]
    tables = {
        "food.csv": [["fdc_id", "data_type", "description", "food_category_id", "publication_date"]]
        + [[ids[ndb], data_type, name, category, "2019-04-01"] for ndb, name, category, _, _ in foods]
        + [["999999", "sub_sample_food", "A laboratory sample", "", "2019-04-01"]],
        ndb_file: [["fdc_id", "NDB_number"]] + [[ids[food[0]], str(food[0])] for food in foods],
        "food_category.csv": [["id", "code", "description"]] + [[k, f"{k}00", v] for k, v in CATEGORIES.items()],
        "nutrient.csv": [["id", "name", "unit_name", "nutrient_nbr", "rank"]]
        + [[id_, name, unit, number, "1"] for number, (id_, name, unit) in NUTRIENTS.items()],
        "measure_unit.csv": [["id", "name"], ["1000", "cup"], ["1118", "RACC"], ["9999", "undetermined"]],
        "food_nutrient.csv": [["id", "fdc_id", "nutrient_id", "amount", "data_points", "derivation_id"]]
        + [["1", ids[f[0]], NUTRIENTS[number][0], str(amount), "", ""] for f in foods for number, amount in f[3].items()]
        + [["2", "999999", "1008", "50", "", ""]],
        "food_portion.csv": [["id", "fdc_id", "seq_num", "amount", "measure_unit_id", "portion_description",
                              "modifier", "gram_weight"]]
        + [["3", ids[f[0]], str(i), str(amount), unit, description, modifier, str(grams)]
           for f in foods for i, (amount, unit, description, modifier, grams) in enumerate(f[4], 1)],
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, rows in tables.items():
            text = io.StringIO()
            csv.writer(text, quoting=csv.QUOTE_ALL).writerows(rows)
            archive.writestr(f"FoodData_Central_test/{name}", text.getvalue())
    return path


@pytest.fixture(scope="session")
def usda_foods(tmp_path_factory):
    folder = tmp_path_factory.mktemp("usda")
    return (
        usda.read_zip(make_usda_zip(folder / "sr.zip", SR_FOODS, "sr_legacy_food"))
        + usda.read_zip(make_usda_zip(folder / "foundation.zip", FOUNDATION_FOODS, "foundation_food", 320000))
    )


@pytest.fixture
def foods(usda_foods, session):
    """Loads the USDA foods above. Gives a function that finds one's ID by the start of its name."""
    usda.load_foods(session, usda_foods, "test")

    def find(name: str) -> int:
        return session.scalars(select(Food.id).where(Food.name.startswith(name), Food.hidden.is_(False))).one()

    return find


@pytest.fixture
def log(client, foods):
    """Logs a food, and returns the entry."""
    def add(name, amount, unit, day="2026-12-18", meal="lunch", by=client):
        response = by.post(f"/api/diary/{day}/entries", json={
            "food_id": foods(name), "amount": amount, "unit": unit, "meal": meal,
        })
        assert response.status_code == 201, response.text
        return response.json()

    return add
