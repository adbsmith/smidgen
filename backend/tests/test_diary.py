"""Logging food, and adding it up."""
import pytest

from .conftest import HEADERS


def day(client, date="2026-12-18"):
    return client.get(f"/api/diary/{date}").json()


def test_logging_scales_nutrients_to_the_amount(client, log):
    entry = log("Bananas", 2, 'medium (7" to 7-7/8" long)')
    assert entry["unit_grams"] == 118
    assert entry["nutrients"]["energy"] == pytest.approx(89 * 2.36, rel=1e-4)
    assert entry["nutrients"]["potassium"] == pytest.approx(358 * 2.36, rel=1e-4)
    assert day(client)["meals"]["lunch"][0] == entry


def test_totals_say_what_they_are_missing(client, log):
    banana = log("Bananas", 100, "g")
    egg = log("Egg, whole, raw", 1, "large")
    today = day(client)
    assert today["totals"]["energy"] == pytest.approx(89 + 71.5)
    assert today["grams"] == 150
    # The test egg has no vitamin C or potassium data, and the banana no sodium
    assert today["missing"]["vitamin_c"] == [egg["id"]]
    assert today["missing"]["sodium"] == [banana["id"]]
    assert "energy" not in today["missing"]


def test_every_day_has_targets_and_meals(client):
    today = day(client)
    assert list(today["meals"]) == ["breakfast", "lunch", "dinner", "snacks", "supplements"]
    assert today["targets"]["energy"]["target"] == 2000
    assert (today["totals"], today["supplements"], today["missing"], today["usual_supplements"]) == ({}, {}, {}, None)
    assert today["activity"] == {"steps": None, "active_kcal": None, "weight_kg": None, "workouts": []}


def test_changing_an_entry(client, log):
    entry = log("Bananas", 100, "g")
    url = f"/api/diary/entries/{entry['id']}"
    assert client.patch(url, json={"amount": 200}).json()["nutrients"]["energy"] == pytest.approx(178)
    changed = client.patch(url, json={"amount": 1, "unit": "cup, mashed"}).json()
    assert changed["nutrients"]["energy"] == pytest.approx(89 * 2.25, rel=1e-4)
    assert client.patch(url, json={"unit": "furlong"}).status_code == 422

    moved = client.patch(url, json={"meal": "dinner", "day": "2026-12-19"}).json()
    assert (moved["meal"], moved["day"]) == ("dinner", "2026-12-19")
    assert day(client)["meals"]["lunch"] == []
    assert len(day(client, "2026-12-19")["meals"]["dinner"]) == 1


def test_entries_keep_the_order_they_were_added(client, log):
    for name in ("Bananas", "Garlic", "Onions"):
        log(name, 1, "g")
    assert [e["name"].split(",")[0] for e in day(client)["meals"]["lunch"]] == ["Bananas", "Garlic", "Onions"]


def test_undoing_a_delete(client, log):
    entry = log("Bananas", 2, "cup, mashed")
    deleted = client.delete(f"/api/diary/entries/{entry['id']}").json()
    assert day(client)["meals"]["lunch"] == []
    body = {key: value for key, value in deleted.items() if key not in ("id", "day")}
    restored = client.post("/api/diary/2026-12-18/restore", json=body).json()
    assert restored | {"id": 0} == entry | {"id": 0}


def test_quick_entries(client):
    body = {"meal": "snacks", "name": "Office cake", "nutrients": {"energy": 350, "fat": 18}}
    entry = client.post("/api/diary/2026-12-18/quick-entries", json=body).json()
    assert entry["nutrients"] == {"energy": 350, "fat": 18}
    assert day(client)["grams"] == 0, "nobody knows what it weighed"
    doubled = client.patch(f"/api/diary/entries/{entry['id']}", json={"amount": 2}).json()
    assert doubled["nutrients"]["energy"] == 700
    units = client.get(f"/api/diary/entries/{entry['id']}/units").json()
    assert [u["label"] for u in units] == ["serving"]
    assert client.post("/api/diary/2026-12-18/quick-entries", json=body | {"nutrients": {"fat": 1}}).status_code == 422


def test_copying_a_meal_or_a_day(client, log):
    log("Bananas", 1, "g", meal="breakfast", day="2026-12-17")
    log("Garlic", 1, "g", meal="dinner", day="2026-12-17")
    copy = {"from_day": "2026-12-17", "meal": "breakfast"}
    assert client.post("/api/diary/2026-12-18/copy", json=copy).json() == {"copied": 1}
    assert client.post("/api/diary/2026-12-18/copy", json={"from_day": "2026-12-17"}).json() == {"copied": 2}
    meals = day(client)["meals"]
    assert (len(meals["breakfast"]), len(meals["dinner"])) == (2, 1)
    assert len(day(client, "2026-12-17")["meals"]["breakfast"]) == 1


def test_recent_foods_come_with_the_last_amount(client, log):
    log("Bananas", 1, "cup, mashed", day="2026-12-15", meal="breakfast")
    log("Garlic", 3, "clove", day="2026-12-16", meal="dinner")
    log("Bananas", 2, "standard serving", day="2026-12-17", meal="breakfast")
    recent = client.get("/api/foods/recent", params={"meal": "breakfast"}).json()
    assert [(f["name"].split(",")[0], f["last"]["amount"], f["last"]["unit"]) for f in recent] == [
        ("Bananas", 2, "standard serving"), ("Garlic", 3, "clove"),
    ]
    assert client.get("/api/foods/recent", params={"meal": "dinner"}).json()[0]["name"].startswith("Garlic")


def test_diaries_are_private(client, other, log):
    entry = log("Bananas", 1, "g")
    url = f"/api/diary/entries/{entry['id']}"
    assert day(other)["meals"]["lunch"] == []
    assert other.get(f"{url}/units").status_code == 404
    assert other.patch(url, json={"amount": 5}).status_code == 404
    assert other.delete(url).status_code == 404
    assert other.get("/api/foods/recent").json() == []
    assert other.get("/api/export/diary.csv").text.count("\n") == 1


def test_amounts_have_to_make_sense(client, foods):
    for changes in ({"amount": 0}, {"amount": -1}, {"amount": 1e9}, {"unit": "cubit"}, {"meal": "brunch"},
                    {"food_id": 10**6}):
        body = {"food_id": foods("Bananas"), "amount": 1, "unit": "g", "meal": "lunch"} | changes
        assert client.post("/api/diary/2026-12-18/entries", json=body).status_code in (404, 422), changes
    response = client.post("/api/diary/2026-12-18/entries", content=b'{"amount": NaN}', headers=HEADERS)
    assert response.status_code == 422
    assert client.get("/api/diary/2026-13-45").status_code == 422


def test_trends_only_average_days_with_food(client, log):
    log("Bananas", 100, "g", day="2026-12-14")
    log("Bananas", 300, "g", day="2026-12-16")
    result = client.get("/api/trends", params={"start": "2026-12-12", "end": "2026-12-18"}).json()
    assert len(result["days"]) == 7
    assert result["days_logged"] == 2
    assert result["averages"]["energy"] == pytest.approx(178)
    assert [d["nutrients"].get("energy") for d in result["days"]] == [None, None, 89, None, 267, None, None]
    assert not {"energy", "potassium"} & set(result["incomplete"])
    assert "iron" in result["incomplete"], "none of the food says anything about iron"
    assert client.get("/api/trends", params={"start": "2026-01-01", "end": "2027-12-18"}).status_code == 422
    assert client.get("/api/trends", params={"start": "2026-12-18", "end": "2026-12-01"}).status_code == 422


def test_trends_say_which_averages_are_missing_something(client, log):
    log("Bananas", 100, "g")
    client.post("/api/diary/2026-12-18/quick-entries", json={"meal": "dinner", "nutrients": {"energy": 700}})
    result = client.get("/api/trends", params={"start": "2026-12-18", "end": "2026-12-18"}).json()
    assert "energy" not in result["incomplete"]
    assert "potassium" in result["incomplete"], "the quick entry says nothing about potassium"


# --- Supplements ---

@pytest.fixture
def take(client):
    """Logs a supplement, and returns the entry."""
    foods = {}

    def add(name, day="2026-12-18", amount=1, **nutrients):
        if name not in foods:
            foods[name] = client.post("/api/foods", json={
                "name": name, "base_unit": "serving", "supplement": True, "servings": [{"label": "pill", "grams": 1}],
                "nutrients": {"energy": 0, **{key: value * 100 for key, value in nutrients.items()}},
            }).json()["id"]
        return client.post(f"/api/diary/{day}/entries", json={
            "food_id": foods[name], "amount": amount, "unit": "pill", "meal": "supplements",
        }).json()

    return add


def test_supplements_count_but_can_be_told_apart(client, log, take):
    banana = log("Bananas", 100, "g")
    pill = take("Vitamin C", amount=2, vitamin_c=250)
    today = day(client)
    assert today["meals"]["supplements"] == [pill]
    assert today["totals"]["vitamin_c"] == pytest.approx(508.7)
    assert today["supplements"] == {"vitamin_c": 500}, "nothing about its 0 calories"
    # The pill has no potassium, rather than no data for it
    assert "potassium" not in today["missing"] and today["missing"]["iron"] == [banana["id"]]


def test_taking_the_usual_supplements(client, take):
    for name in ("Vitamin C", "Magnesium", "Fish oil"):
        take(name, day="2026-12-15", magnesium=100)
    assert day(client)["usual_supplements"] == {"day": "2026-12-15", "names": ["Vitamin C", "Magnesium", "Fish oil"]}

    take("Magnesium")
    assert day(client)["usual_supplements"]["names"] == ["Vitamin C", "Fish oil"]
    copy = {"from_day": "2026-12-15", "meal": "supplements", "only_missing": True}
    assert client.post("/api/diary/2026-12-18/copy", json=copy).json() == {"copied": 2}
    today = day(client)
    assert [e["name"] for e in today["meals"]["supplements"]] == ["Magnesium", "Vitamin C", "Fish oil"]
    assert today["usual_supplements"] is None
    assert day(client, "2027-02-18")["usual_supplements"] is None, "someone who stopped taking them isn't reminded"


def test_supplements_stay_out_of_what_was_eaten_lately(client, log, take):
    log("Bananas", 1, "g", meal="snacks")
    take("Vitamin C", vitamin_c=250)

    def recent(meal):
        return [food["name"] for food in client.get("/api/foods/recent", params={"meal": meal}).json()]

    assert recent("supplements") == ["Vitamin C"]
    assert recent("breakfast") == ["Bananas, raw"]


def test_supplements_in_a_meal_go_to_their_own_section(client, foods, take):
    pill = take("Vitamin C", day="2026-12-01", vitamin_c=250)
    meal = [{"food_id": foods("Bananas"), "amount": 1, "unit": "g"}, {"food_id": pill["food_id"], "amount": 1, "unit": "pill"}]
    entries = client.post("/api/diary/2026-12-18/meal", json={"meal": "breakfast", "foods": meal}).json()
    assert [entry["meal"] for entry in entries] == ["breakfast", "supplements"]


def test_averages_tell_supplements_apart(client, log, take):
    log("Bananas", 100, "g", day="2026-12-16")
    take("Vitamin C", day="2026-12-16", vitamin_c=250)
    log("Bananas", 100, "g", day="2026-12-17")
    # A day with nothing but a pill on it is one that someone didn't log
    take("Vitamin C", day="2026-12-18", vitamin_c=250)
    result = client.get("/api/trends", params={"start": "2026-12-16", "end": "2026-12-18"}).json()
    assert result["days_logged"] == 2 and [d["logged"] for d in result["days"]] == [True, True, False]
    assert result["averages"]["vitamin_c"] == pytest.approx(133.7)
    assert result["supplements"]["vitamin_c"] == 125
    assert [d["supplements"].get("energy") for d in result["days"]] == [0, 0, None]
    assert "potassium" not in result["incomplete"], "the pill has none, rather than no data"


def test_downloading_the_diary(client, log, foods):
    log("Bananas", 100, "g")
    formula = {"name": "=HYPERLINK(\"http://bad.example\")", "nutrients": {"energy": 1}}
    food = client.post("/api/foods", json=formula).json()
    client.post("/api/diary/2026-12-18/entries", json={"food_id": food["id"], "amount": 1, "unit": "g", "meal": "snacks"})

    rows = client.get("/api/export/diary.csv").text.lstrip("\ufeff").splitlines()
    assert rows[0].startswith("Day,Meal,Food,Brand,Amount,Unit,Grams or ml,Calories (kcal),")
    assert rows[1].startswith('2026-12-18,Lunch,"Bananas, raw",,100.0,g,100.0,89')
    assert "'=HYPERLINK" in rows[2], "spreadsheets must not run a food's name"

    days = client.get("/api/export/days.csv").text.splitlines()
    assert days[1].startswith("2026-12-18,89.01")
