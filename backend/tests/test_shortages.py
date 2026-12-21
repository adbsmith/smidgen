"""What someone is short on, and what would help."""
import json

import pytest

from app import shortages
from app.models import Food

TODAY = "2026-12-19"


@pytest.fixture
def add_food(client):
    """Makes a food that's logged by the gram, and returns its ID."""
    def add(name, supplement=False, **nutrients):
        return client.post("/api/foods", json={
            "name": name, "supplement": supplement, "nutrients": {"energy": 200, **nutrients},
            "servings": [{"label": "cup", "grams": 150}],
        }).json()["id"]

    return add


@pytest.fixture
def eat(client):
    """Logs grams of a food on each of some days in December."""
    def eat(food_id, grams, days=range(10, 19), meal="lunch", by=client):
        for day in days:
            answer = by.post(f"/api/diary/2026-12-{day:02}/entries", json={
                "food_id": food_id, "amount": grams, "unit": "g", "meal": meal,
            })
            assert answer.status_code == 201, answer.text

    return eat


def look(client, today=TODAY):
    return client.get("/api/shortages", params={"today": today}).json()


def by_nutrient(items):
    return {item["nutrient"]: item for item in items}


# Without a profile, the targets are the Daily Values: 420 mg magnesium, 18 mg iron, 28 g fiber, and 2,000 calories

def test_compares_the_average_with_the_targets(client, add_food, eat):
    eat(add_food("Stew", magnesium=20, iron=2, fiber=1.4), 1000)
    result = look(client)
    assert (result["start"], result["end"], result["days"], result["left_out"]) == ("2026-12-05", "2026-12-18", 9, 0)
    short = by_nutrient(result["short"])
    assert short["magnesium"] == {
        "nutrient": "magnesium", "average": 200, "supplements": 0, "target": 420, "known": 1,
    }
    assert "iron" not in short, "20 of 18 mg"
    assert [item["nutrient"] for item in result["short"]] == ["magnesium", "fiber"], "the furthest from its target first"
    assert "zinc" in result["unclear"], "nothing says how much of it there is"


def test_missing_data_is_not_a_shortage(client, add_food, eat):
    eat(add_food("Beans", magnesium=40, iron=0.5), 500)
    eat(add_food("Bar from a label", iron=0.5), 500, meal="snacks")
    result = look(client)
    # 200 mg of magnesium from half of the calories. The other half may well have as much.
    assert "magnesium" in result["unclear"] and "magnesium" not in by_nutrient(result["short"])
    assert by_nutrient(result["short"])["iron"]["known"] == 1

    # With data for most of it, there's no way around it
    eat(add_food("Rice", magnesium=2, iron=0), 500, meal="dinner")
    magnesium = by_nutrient(look(client)["short"])["magnesium"]
    assert (magnesium["average"], magnesium["known"]) == (210, 0.67)


def test_days_that_are_not_complete_do_not_count(client, add_food, eat):
    stew = add_food("Stew", magnesium=20)
    eat(stew, 1000, days=(15, 16))
    eat(stew, 300, days=(17,))
    # Today isn't over yet
    eat(stew, 100, days=(19,))
    result = look(client)
    assert (result["days"], result["days_needed"], result["left_out"]) == (2, 3, 1)
    assert result["short"] == result["foods"] == result["unclear"] == []
    eat(stew, 1000, days=(18,))
    assert by_nutrient(look(client)["short"])["magnesium"]["average"] == 200
    assert look(client, "2027-02-01")["days"] == 0


def test_supplements_are_told_apart(client, add_food, eat):
    eat(add_food("Stew", magnesium=20, iron=0.3), 1000)
    eat(add_food("Iron pills", supplement=True, iron=3000), 1, meal="supplements")
    result = look(client)
    assert "iron" not in by_nutrient(result["short"])
    assert by_nutrient(result["covered"])["iron"] == {
        "nutrient": "iron", "average": 33, "supplements": 30, "target": 18, "known": 1,
    }
    # A pill doesn't say anything about magnesium, and needn't
    assert by_nutrient(result["short"])["magnesium"]["known"] == 1


def test_the_kind_of_fat_is_judged_by_the_fat(client, add_food, eat):
    client.put("/api/profile", json={"sex": "male", "birth_date": "1990-05-01", "height_cm": 178, "weight_kg": 80})
    eat(add_food("Oil and nuts", fat=30, ala=0.1), 500)
    # Most of the calories, but hardly any fat that nobody knows the kind of
    eat(add_food("Soda", fat=0), 800, meal="snacks")
    assert by_nutrient(look(client)["short"])["ala"]["known"] == 1


# --- What would help ---

@pytest.fixture
def ideas(monkeypatch, tmp_path):
    """Puts other foods in the place of the ones the app suggests."""
    def put(*items):
        file = tmp_path / "helpful.json"
        file.write_text(json.dumps([dict(zip(("name", "ref", "amount", "unit"), item, strict=True)) for item in items]))
        monkeypatch.setattr(shortages, "HELPFUL_FOODS", file)
        shortages.helpful_foods.cache_clear()

    yield put
    shortages.helpful_foods.cache_clear()


def test_what_someone_eats_already_comes_first(client, foods, add_food, eat, ideas):
    ideas(("garlic", "sr:11215", 3, "clove"), ("bananas", "sr:9040", 1, "medium"))
    eat(add_food("Stew", potassium=100, vitamin_c=1), 1000)
    oranges = add_food("Oranges", potassium=400, vitamin_c=60)
    eat(oranges, 100, days=(2,))
    result = look(client)
    assert [(food["name"], food["why"], food["last"]) for food in result["foods"]] == [
        ("Oranges", "eaten", "2026-12-02"), ("Bananas", "idea", None),
    ], "three cloves of garlic don't have enough of anything"
    first = result["foods"][0]
    assert (first["amount"], first["unit"], first["calories"]) == (100, "g", 200)
    assert first["adds"] == {"potassium": 400, "vitamin_c": 60}
    assert first["food"]["id"] == oranges
    assert result["foods"][1]["unit"] == 'medium (7" to 7-7/8" long)'


def test_recipes_are_suggested_by_the_serving(client, foods, add_food, eat, ideas):
    ideas()
    eat(add_food("Stew", potassium=100), 1000)
    client.post("/api/recipes", json={
        "name": "Banana bowl", "servings": 2, "ingredients": [{"food_id": foods("Bananas"), "amount": 500, "unit": "g"}],
    })
    [bowl] = client.get("/api/shortages/potassium", params={"today": TODAY}).json()
    assert (bowl["name"], bowl["why"], bowl["unit"]) == ("Banana bowl", "recipe", "serving")
    assert bowl["adds"]["potassium"] == pytest.approx(895)


@pytest.mark.parametrize("too_much", [{"sodium": 900}, {"saturated_fat": 12}, {"alcohol": 10}, {"energy": 1100}])
def test_nothing_is_suggested_for_one_nutrient_at_the_cost_of_another(client, add_food, eat, ideas, too_much):
    ideas()
    eat(add_food("Stew", iron=0.3), 1000)
    eat(add_food("Iron-rich food", iron=10, **too_much), 100, days=(2,))
    assert look(client)["foods"] == []


def test_nobody_is_told_to_have_more_chips(client, session, add_food, eat, ideas):
    ideas()
    eat(add_food("Stew", potassium=100), 1000)
    eat(add_food("Kettle-cooked potato chips", potassium=1300), 50, days=(2,))
    nougat = add_food("Nougat", potassium=900)
    eat(nougat, 50, days=(3,))
    assert [food["name"] for food in look(client)["foods"]] == ["Nougat"]
    session.get(Food, nougat).category = "Candy not containing chocolate"
    session.commit()
    assert look(client)["foods"] == []


def test_liver_is_not_for_someone_who_is_pregnant(client, add_food, eat, ideas):
    ideas()
    eat(add_food("Stew", iron=0.3), 1000)
    eat(add_food("Beef liver, fried", iron=6), 100, days=(2,))
    assert [food["name"] for food in look(client)["foods"]] == ["Beef liver, fried"]
    client.put("/api/profile", json={
        "sex": "female", "birth_date": "1992-05-01", "height_cm": 168, "weight_kg": 65, "life_stage": "pregnant",
    })
    assert look(client)["foods"] == []


def test_several_foods_of_a_kind_leave_room_for_others(client, session, foods, add_food, eat, ideas):
    ideas(("onions", "sr:11282", 4, "cup"), ("garlic", "sr:11215", 1, "oz"), ("peppers", "sr:11944", 1, "g"),
          ("bananas", "sr:9040", 2, "cup"))
    eat(add_food("Stew", vitamin_c=1), 1000)
    names = [food["name"] for food in client.get("/api/shortages/vitamin_c", params={"today": TODAY}).json()]
    assert names == ["Onions", "Bananas", "Garlic"]


def test_nutrients_without_a_target(client):
    assert client.get("/api/shortages/epa_dha", params={"today": TODAY}).json() == []
    assert client.get("/api/shortages/kryptonite", params={"today": TODAY}).status_code == 404


def test_shortages_are_private(client, other, add_food, eat):
    eat(add_food("Stew", magnesium=20), 1000)
    assert look(other)["days"] == 0


def test_suggested_foods_are_listed_once():
    items = json.loads(shortages.HELPFUL_FOODS.read_text())
    assert len({item["ref"] for item in items}) == len({item["name"] for item in items}) == len(items) > 70
    assert all(item["amount"] > 0 and item["unit"] for item in items)


def test_what_someone_does_not_eat_is_not_suggested(client, foods, add_food, eat, ideas):
    ideas(("onions", "sr:11282", 4, "cup"), ("garlic", "sr:11215", 1, "oz"), ("bananas", "sr:9040", 2, "cup"))
    eat(add_food("Stew", vitamin_c=1), 1000)
    eat(add_food("Oranges", vitamin_c=60), 100, days=(2,))
    client.post("/api/recipes", json={
        "name": "Fruit salad", "servings": 2, "ingredients": [
            {"food_id": foods("Bananas"), "amount": 500, "unit": "g"},
            {"food_id": foods("Cheese, cheddar"), "amount": 20, "unit": "g", "original_text": "20 g cheddar"},
        ],
    })

    def names():
        return [food["name"] for food in client.get("/api/shortages/vitamin_c", params={"today": TODAY}).json()]

    everything = names()
    assert {"Oranges", "Onions", "Fruit salad"} <= set(everything)
    client.put("/api/diet", json={"words": ["onion"]})
    # Nobody knows what's in someone's own oranges
    assert names() == [name for name in everything if name not in ("Oranges", "Onions", "Stew")]
    client.put("/api/diet", json={"diet": "vegan"})
    assert names() == [name for name in everything if name not in ("Oranges", "Fruit salad", "Stew")]
    client.put("/api/diet", json={"diet": "vegetarian"})
    assert "Fruit salad" in names()
    client.put("/api/diet", json={"avoid": ["milk"]})
    assert "Fruit salad" not in names()
    # The overview leaves out the same
    eat(add_food("Kiwis", vitamin_c=90), 100, days=(3,))
    assert "Kiwis" not in [food["name"] for food in look(client)["foods"]]
    client.put("/api/diet", json={})
    assert "Kiwis" in [food["name"] for food in look(client)["foods"]]
