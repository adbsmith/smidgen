"""What Smidgen's own iPhone app sends, and what it puts into Apple Health."""
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app import apple_health
from app.models import DiaryEntry
from app.nutrients import BY_KEY

HOME = "America/Detroit"
TODAY = "2026-12-18"


@pytest.fixture
def token(client):
    client.put("/api/profile", json={"timezone": HOME})
    return client.post("/api/health/tokens", json={"name": "iPhone app", "reads_diary": True}).json()["token"]


@pytest.fixture
def phone(anonymous, token):
    """The app on the phone, which isn't signed in and only has a key."""
    def post(path, data):
        headers = {"X-Requested-With": "", "Authorization": f"Bearer {token}"}
        return anonymous.post(f"/api/health/{path}", json=data, headers=headers)
    return post


class Phone:
    """Keeps track of what's in Apple Health the way the app does."""

    def __init__(self, post):
        self.post = post
        self.diary = None
        self.known = {}
        self.foods = {}

    def sync(self, since="2026-11-18"):
        answer = self.post("food", {"diary": self.diary, "known": self.known, "since": since, "timezone": HOME}).json()
        if answer["diary"] != self.diary:
            self.diary, self.known = answer["diary"], {}
        for entry_id in answer["remove"]:
            del self.known[entry_id], self.foods[entry_id]
        for food in answer["add"]:
            assert food["id"] not in self.foods, "it would be in there twice"
            self.known[food["id"]], self.foods[food["id"]] = food["version"], food
        return len(answer["remove"]), len(answer["add"])


@pytest.fixture
def health(phone):
    return Phone(phone)


# --- From Apple Health ---

def test_days_weights_and_workouts(client, phone):
    response = phone("import", {
        "days": [{"date": "2026-12-17", "steps": 8234, "active_calories": 410.5}, {"date": TODAY, "steps": 1200}],
        "weights": [{"id": "W1", "time": "2026-12-17T07:12:00-05:00", "kg": 82.2}],
        "workouts": [{
            "id": "X1", "name": "Running", "start": "2026-12-17T23:40:00-05:00", "end": "2026-12-18T00:10:00-05:00",
            "active_calories": 320, "meters": 5012,
        }],
    })
    assert response.json() == {"received": "2 step counts, 1 active calorie reading, 1 weight, 1 workout"}
    assert client.get("/api/diary/2026-12-17").json()["activity"] == {
        "steps": 8234, "active_kcal": 410.5, "weight_kg": 82.2,
        "workouts": [{"id": 1, "name": "Running", "minutes": 30, "energy_kcal": 320, "distance_m": 5012}],
    }
    assert client.get(f"/api/diary/{TODAY}").json()["activity"]["steps"] == 1200


def test_a_day_sent_again_replaces_the_first_one(client, phone):
    phone("import", {"days": [{"date": TODAY, "steps": 1200}]})
    phone("import", {"days": [{"date": TODAY, "steps": 3400}]})
    assert client.get(f"/api/diary/{TODAY}").json()["activity"]["steps"] == 3400


def test_what_is_deleted_in_apple_health_goes_here_too(client, phone):
    phone("import", {"days": [], "weights": [{"id": "W1", "time": "2026-12-18T07:00:00-05:00", "kg": 82}]})
    assert phone("import", {"days": [], "deleted": ["W1", "never seen"]}).status_code == 200
    assert client.get(f"/api/diary/{TODAY}").json()["activity"]["weight_kg"] is None


def test_damaged_readings_are_skipped(phone):
    response = phone("import", {
        "days": [{"date": "someday", "steps": 5}, {"steps": 5}, None, {"date": TODAY, "steps": "many"}],
        "weights": [{"time": "2026-12-18T07:00:00-05:00", "kg": 80}, {"id": "W", "kg": 80}], "workouts": [{"id": "X"}],
    })
    assert response.json() == {"received": "nothing the app uses"}


# --- To Apple Health ---

def test_logged_food_goes_into_apple_health_once(health, log):
    banana = log("Bananas", 100, "g", day="2026-12-17", meal="breakfast")
    assert health.sync() == (0, 1)
    food = health.foods[banana["id"]]
    assert food["nutrients"] == banana["nutrients"]
    assert (food["name"], food["day"]) == ("Bananas, raw", "2026-12-17")
    assert health.sync() == (0, 0)


def test_the_answer_says_what_the_amounts_are_in(phone):
    units = phone("food", {"since": TODAY, "timezone": HOME}).json()["units"]
    assert (units["energy"], units["iron"], units["vitamin_d"], units["protein"]) == ("kcal", "mg", "µg", "g")


def test_changes_and_deletions_carry_over(client, health, log):
    banana, egg = (log(name, 100, "g", day="2026-12-17", meal="breakfast") for name in ("Bananas", "Egg, whole, raw"))
    health.sync()
    client.patch(f"/api/diary/entries/{banana['id']}", json={"amount": 200})
    client.delete(f"/api/diary/entries/{egg['id']}")
    assert health.sync() == (2, 1)
    assert list(health.foods) == [banana["id"]]
    assert health.foods[banana["id"]]["nutrients"]["energy"] == pytest.approx(178)


def test_food_moved_to_a_day_to_come_waits_for_that_day(client, health, log):
    banana = log("Bananas", 100, "g", day="2026-12-17", meal="breakfast")
    health.sync()
    client.patch(f"/api/diary/entries/{banana['id']}", json={"day": "2999-01-01"})
    assert health.sync() == (1, 0)


def test_days_before_the_start_are_left_alone(health, log):
    old = log("Bananas", 100, "g", day="2026-10-01", meal="lunch")
    assert health.sync() == (0, 0)
    # One that went in while it was still recent isn't taken out when it's not
    health.sync(since="2026-09-01")
    assert list(health.foods) == [old["id"]]
    assert health.sync() == (0, 0)


def test_another_diary_is_not_mistaken_for_this_one(health, log):
    log("Bananas", 100, "g", day="2026-12-17", meal="breakfast")
    health.diary, health.known, health.foods = "another-server-1", {1: 5, 2: 5}, {}
    assert health.sync() == (0, 1)


def test_everyone_has_their_own_diary(client, other, phone, log):
    log("Bananas", 100, "g", day="2026-12-17", meal="breakfast")
    token = other.post("/api/health/tokens", json={"name": "iPhone app", "reads_diary": True}).json()["token"]
    question = {"since": "2026-11-18", "timezone": HOME}
    theirs = client.post("/api/health/food", json=question, headers={"Authorization": f"Bearer {token}"}).json()
    mine = phone("food", question).json()
    assert (len(theirs["add"]), len(mine["add"])) == (0, 1)
    assert theirs["diary"] != mine["diary"]


def test_other_keys_can_only_send(client, anonymous):
    token = client.post("/api/health/tokens", json={"name": "Android phone"}).json()["token"]
    response = anonymous.post(
        "/api/health/food", json={"since": TODAY, "timezone": HOME}, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 403


def test_the_app_key_reads_nothing_else(anonymous, token):
    headers = {"Authorization": f"Bearer {token}"}
    assert anonymous.get(f"/api/diary/{TODAY}", headers=headers).status_code == 401
    assert anonymous.get("/api/export/diary.csv", headers=headers).status_code == 401


@pytest.mark.parametrize(("meal", "logged", "eaten"), [
    # Logged at the table: 7:42 in the morning in Detroit
    ("breakfast", "2026-12-18T12:42:10", "2026-12-18T12:42:10"),
    # Breakfast logged in the evening goes back to the usual time
    ("breakfast", "2026-12-19T01:30:00", "2026-12-18T13:00:00"),
    # So does a day filled in later
    ("dinner", "2026-12-20T15:00:00", "2026-12-18T23:30:00"),
    # Lunch planned in the morning
    ("lunch", "2026-12-18T13:00:00", "2026-12-18T17:30:00"),
    ("snacks", "2026-12-19T03:10:00", "2026-12-19T03:10:00"),
])
def test_when_a_meal_was_eaten(meal, logged, eaten):
    entry = DiaryEntry(day=date(2026, 12, 18), meal=meal, created_at=datetime.fromisoformat(logged))
    assert apple_health.eaten_at(entry, ZoneInfo(HOME)) == datetime.fromisoformat(eaten)


def test_planned_food_is_added_once_its_time_has_come(client, session, log):
    entry = log("Bananas", 100, "g", day=TODAY, meal="dinner")
    row = session.get(DiaryEntry, entry["id"])
    row.created_at = datetime(2026, 12, 18, 13)
    session.commit()

    def add(now):
        home = ZoneInfo(HOME)
        return apple_health.changes(session, row.user_id, {}, date(2026, 12, 1), home, datetime.fromisoformat(now))["add"]

    # Dinner is at 18:30 in Detroit, which is 23:30 UTC
    assert add("2026-12-18T23:29:00") == []
    assert [food["at"].isoformat() for food in add("2026-12-18T23:31:00")] == ["2026-12-18T23:30:00+00:00"]


def test_the_phone_app_calls_nutrients_by_the_same_names():
    """The app is written in another language, so nothing else notices when a name changes on one side."""
    source = Path(__file__).parents[2] / "ios/Smidgen/Health/NutrientTypes.swift"
    if not source.exists():
        pytest.skip("only the server's code is here")
    names = re.findall(r'^\s*"([a-z0-9_]+)": \.dietary', source.read_text(), re.MULTILINE)
    assert len(names) > 30
    assert [name for name in names if name not in BY_KEY] == []
