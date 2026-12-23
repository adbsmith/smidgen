"""Finding the foods in a meal, from what an iPhone saw on a photo or from what someone said."""
import pytest

from app.models import Food


def match(client, *seen, words=""):
    """Asks about (name, amount, unit, grams), and gives (food, amount, unit, what to check)"""
    foods = [dict(zip(("name", "amount", "unit", "grams"), item, strict=True)) for item in seen]
    response = client.post("/api/foods/match", json={"foods": foods, "words": words})
    assert response.status_code == 200, response.text
    return [(found["food"] and found["food"]["name"], found["amount"], found["unit"], found["check"])
            for found in response.json()["foods"]]


def test_words_about_how_it_was_served_do_not_matter(client, foods):
    assert match(
        client, ("sliced banana", 1, "piece", 110), ("cooked white rice", 1, "cup", 170), ("large boiled eggs", 2, "piece", 100),
    ) == [
        ("Bananas, raw", 1, 'medium (7" to 7-7/8" long)', []),
        ("Rice, white, long-grain, regular, cooked, enriched", 1, "cup", []),
        ("Egg, whole, cooked, hard-boiled", 2, "large", []),
    ]


def test_grams_are_used_if_no_unit_fits(client, foods):
    assert match(
        client,
        # Nowhere near the 118 g of a medium banana
        ("banana", 1, "piece", 43), ("salmon", 1, "piece", 152), ("cheddar cheese", 1, "slice", 21),
        # Small amounts aren't rounded to 5
        ("olive oil", 1, "piece", 7.2),
    ) == [
        ("Bananas, raw", 45, "g", []), ("Fish, salmon, Atlantic, farmed, raw", 150, "g", []),
        ("Cheese, cheddar", 20, "g", []), ("Oil, olive, salad or cooking", 7, "g", []),
    ]


def test_asks_if_part_of_it_was_left_out(client, foods):
    assert match(client, ("rice with butter and herbs", 1, "cup", 160), ("cheese omelet salad with egg", 1, "cup", 80)) == [
        ("Rice, white, long-grain, regular, cooked, enriched", 1, "cup", ["food"]), (None, 80, "g", ["food"]),
    ]


def test_does_not_make_something_up(client, foods):
    assert match(client, ("samosa", 1, "piece", 81.4), ("banana bread pudding surprise", 1, "cup", 200)) == [
        (None, 81, "g", ["food"]), (None, 200, "g", ["food"]),
    ]


def test_your_own_recipe_comes_first(client, foods, session):
    session.add(Food(
        source="recipe", name="White rice", base_unit="serving", nutrients={"energy": 25000}, incomplete=[],
    ))
    session.commit()
    assert match(client, ("steamed white rice", 1.5, "cup", 240), ("white rice", 2, "piece", 240)) == [
        ("White rice", 1, "serving", []), ("White rice", 2, "serving", []),
    ]


# --- Whole dishes, from the USDA's survey ---

def test_finds_dishes_the_way_people_name_them(client, dishes):
    assert match(
        client, ("chicken pad thai", 2, "cup", 400), ("Pad Thai", 1, "cup", 210), ("california roll", 8, "piece", 240),
        ("whopper", 1, "piece", 290), ("sweet tea", 1, "glass", 490),
    ) == [
        ("Pad Thai with chicken", 2, "cup", []), ("Pad Thai", 1, "cup", []), ("Sushi roll, California", 8, "piece", []),
        ("Whopper (Burger King)", 1, "hamburger", []),
        ("Tea, iced, brewed, black, pre-sweetened with sugar", 1, "medium drink", []),
    ]


def test_sizes_are_the_restaurants(client, dishes):
    assert match(
        client, ("large burrito", 1, "piece", 420), ("burrito", 1, "piece", 170), ("burrito", 1, "piece", 700),
    ) == [("Burrito", 1, "large", []), ("Burrito", 1, "small", []), ("Burrito", 700, "g", [])]


def test_bowls_are_measured_in_cups(client, dishes):
    bowl = ("pad thai", 1, "bowl", 460)
    # A mug holds more than a cup does
    assert match(client, bowl, ("chicken curry", 1, "cup", 360)) == [
        ("Pad Thai", 2.25, "cup", []), ("Chicken curry", 1.5, "cup", []),
    ]
    client.put("/api/profile", json={"units": "metric"})
    assert match(client, bowl) == [("Pad Thai", 460, "g", [])]


def test_asks_if_it_only_comes_close(client, dishes):
    assert match(
        client, ("butter chicken", 1, "cup", 240), ("spicy california roll", 6, "piece", 180), ("bean burrito deluxe", 1, "piece", 240),
        ("burrito with extra guacamole", 1, "piece", 270), ("hot banana pot", 1, "bowl", 600),
    ) == [
        ("Chicken curry", 1, "cup", ["food"]), ("Sushi roll, California", 6, "piece", ["food"]),
        ("Burrito, with beans, cheese", 1, "medium", ["food"]), ("Burrito", 1, "medium", ["food"]),
        (None, 600, "g", ["food"]),
    ]


def test_says_what_was_in_the_meal(client, foods):
    body = {"foods": [{"name": "boiled eggs", "amount": 2, "unit": "piece", "grams": 100},
                      {"name": "banana", "amount": 0.5, "unit": "cup", "grams": 75}]}
    meal = client.post("/api/foods/match", json=body).json()
    assert [found["text"] for found in meal["foods"]] == ["Boiled eggs, 2 pieces", "Banana, 0.5 cup"]
    assert (meal["meal"], meal["yesterday"]) == (None, False)


@pytest.mark.parametrize("foods", [
    [], [{"name": "", "amount": 1, "unit": "cup", "grams": 1}], [{"name": "egg", "amount": 0, "unit": "piece", "grams": 50}],
    [{"name": "egg", "amount": 1, "unit": "piece", "grams": 0}], [{"name": "egg"}],
    [{"name": "egg", "amount": 1, "unit": "piece" * 20, "grams": 50}],
])
def test_needs_names_and_amounts(client, foods):
    assert client.post("/api/foods/match", json={"foods": foods}).status_code == 422


def test_only_for_people_who_are_signed_in(anonymous):
    assert anonymous.post("/api/foods/match", json={"foods": []}).status_code == 401
    assert anonymous.post("/api/diary/2026-12-18/meal", json={}).status_code == 401


# --- What someone said ---

def test_finds_the_foods_in_a_sentence(client, dishes):
    words = "Last night I had two slices of white bread with butter, a chicken pad thai, and a large iced latte."
    meal = client.post("/api/foods/match", json={"words": words}).json()
    assert (meal["meal"], meal["yesterday"]) == ("dinner", True)
    assert [found["text"] for found in meal["foods"]] == [
        "White bread, 2 slices", "Butter", "Chicken pad thai", "Large iced latte",
    ]
    assert match(client, words="a california roll and a whopper, plus 6 ounces of salmon") == [
        ("Sushi roll, California", 6, "piece", []), ("Whopper (Burger King)", 1, "hamburger", []),
        ("Fish, salmon, Atlantic, farmed, raw", 6, "oz", []),
    ]


def test_knows_dishes_with_and_in_their_name(client, dishes):
    assert match(client, words="burrito with beans and cheese, and white bread with cheddar") == [
        ("Burrito, with beans, cheese", 1, "medium", []), ("Bread, white", 1, "regular slice", []),
        ("Cheese, cheddar", 0.25, "cup, diced", []),
    ]


def test_amounts_that_were_said_stay_that_way(client, dishes):
    # The weight is only what the phone thinks: it never saw the food
    assert match(
        client, ("pad thai", 2, "cup", 900), ("california roll", 8, "piece", 100), ("banana", 2, "piece", 60),
        ("salmon", 0.5, "pound", 100), ("burrito", 2, "", 900), ("large burrito", 1, "serving", 200), words="…",
    ) == [
        ("Pad Thai", 2, "cup", []), ("Sushi roll, California", 8, "piece", []),
        # Half a pound stays half a pound, now that any food that's weighed comes in pounds
        ("Bananas, raw", 2, 'medium (7" to 7-7/8" long)', []), ("Fish, salmon, Atlantic, farmed, raw", 0.5, "lb", []),
        ("Burrito", 2, "large", []), ("Burrito", 1, "large", []),
    ]


def test_portions_are_guessed_if_nobody_said(client, dishes):
    assert match(
        # What a restaurant serves, as the phone knows it, and something that can't be right
        client, ("pad thai", 1, "serving", 450), ("pad thai", 1, "plate", 3000), ("chicken curry", 1, "serving", None),
        ("chicken curry", 1, "bowl", None), ("cheddar cheese", 1, "handful", None), ("burrito", 1, "", None), words="…",
    ) == [
        ("Pad Thai", 2.25, "cup", []), ("Pad Thai", 2, "cup", []), ("Chicken curry", 1, "cup", []),
        ("Chicken curry", 1.5, "cup", []), ("Cheese, cheddar", 0.25, "cup, diced", []), ("Burrito", 1, "medium", []),
    ]


def test_says_so_if_it_does_not_know_a_food(client, foods):
    assert match(client, words="a plate of zxcvbn and a banana")[0] == (None, 1, "plate", ["food"])
    assert client.post("/api/foods/match", json={"words": " "}).status_code == 422
    assert client.post("/api/foods/match", json={"words": "banana " * 200}).status_code == 422


# --- Logging it ---

def test_logs_the_whole_meal_at_once(client, foods, log):
    log("Egg, whole, raw", 1, "large")
    response = client.post("/api/diary/2026-12-18/meal", json={"meal": "lunch", "foods": [
        {"food_id": foods("Bananas"), "amount": 2, "unit": "cup, mashed"},
        {"food_id": foods("Rice, white, long-grain, regular, cooked"), "amount": 100, "unit": "g"},
    ]})
    assert response.status_code == 201
    lunch = client.get("/api/diary/2026-12-18").json()["meals"]["lunch"]
    assert lunch[1:] == response.json()
    assert [(entry["name"][:4], entry["position"], round(entry["nutrients"]["energy"])) for entry in lunch] == [
        ("Egg,", 0, 72), ("Bana", 1, 400), ("Rice", 2, 130),
    ]


def test_logs_nothing_if_one_food_is_wrong(client, foods):
    response = client.post("/api/diary/2026-12-18/meal", json={"meal": "lunch", "foods": [
        {"food_id": foods("Bananas"), "amount": 1, "unit": "g"}, {"food_id": foods("Bananas"), "amount": 1, "unit": "slice"},
    ]})
    assert response.status_code == 422
    assert client.get("/api/diary/2026-12-18").json()["meals"]["lunch"] == []
