"""Bringing recipes over from Mealie."""
from datetime import date

import httpx2
import pytest

from app.config import settings
from app.models import MealieMatch
from app.sources import mealie

RECIPE_ID = "7d4c5e36-fecc-45f5-a4fa-4379a3907ca8"


def item(quantity, unit, name, note="", text=None):
    """An ingredient Mealie has split into its parts."""
    return {
        "quantity": quantity, "unit": {"name": unit, "abbreviation": ""} if unit else None,
        "food": {"id": name, "name": name}, "note": note, "originalText": text,
        "display": f"{quantity} {unit or ''} {name} {note}".strip(),
    }


def line(text):
    """An ingredient Mealie only has as text."""
    return {"quantity": 1.0, "unit": None, "food": None, "note": text, "originalText": None, "display": text}


RECIPE = {
    "id": RECIPE_ID, "slug": "cheesy-rice", "name": "Cheesy rice", "image": "AbCd",
    "recipeServings": 4.0, "recipeYieldQuantity": 0.0, "recipeYield": "", "updatedAt": "2026-12-12T22:05:59Z",
    "recipeIngredient": [
        item(1.5, "cup", "white rice"),
        item(2.0, None, "egg"),
        item(1.0, "cup", "cheddar", "shredded"),
        item(1.0, "pack", "cheddar"),
        item(0.0, None, "salt", "to taste"),
        item(2.0, "teaspoon", "garam masala"),
    ],
    "nutrition": {"calories": "512 kcal", "proteinContent": "21", "sodiumContent": "1,020", "fatContent": None},
}


@pytest.fixture
def server(monkeypatch):
    """Stands in for a Mealie server. Give it {path: answer}."""
    answers = {}

    def get(url, params=None, headers=None, timeout=None):
        assert headers == {"Authorization": "Bearer token"}
        answer = answers.get(url.removeprefix("http://mealie.test"), httpx2.Response(404))
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, httpx2.Response):
            return answer
        return httpx2.Response(200, json=answer)

    monkeypatch.setattr(httpx2, "get", get)
    monkeypatch.setattr(settings, "mealie_url", "http://mealie.test")
    monkeypatch.setattr(settings, "mealie_api_token", "token")
    mealie.fetch_image.cache_clear()
    answers["/api/recipes/cheesy-rice"] = RECIPE
    answers["/api/recipes"] = {"items": [RECIPE], "total_pages": 3, "total": 61}
    return answers


@pytest.fixture
def draft(client, foods, server):
    return client.get("/api/mealie/recipes/cheesy-rice").json()


def test_listing_recipes(client, server):
    result = client.get("/api/mealie/recipes", params={"search": "rice"}).json()
    assert result == {
        "page": 1, "pages": 3, "total": 61,
        "recipes": [{
            "mealie_id": RECIPE_ID, "slug": "cheesy-rice", "name": "Cheesy rice", "servings": 4, "image": "AbCd",
            "recipe_id": None,
        }],
    }


def test_suggests_a_food_and_weight_for_each_ingredient(draft):
    rice, eggs, cheddar, pack, salt, masala = draft["ingredients"]
    # Uncooked, because it's a recipe
    assert rice["food"]["name"] == "Rice, white, long-grain, regular, raw, enriched"
    assert (rice["amount"], rice["unit"], rice["unit_grams"], rice["check"]) == (1.5, "cup", 185, [])
    assert (eggs["food"]["name"], eggs["unit"], eggs["unit_grams"]) == ("Egg, whole, raw, fresh", "large", 50)
    assert (cheddar["unit"], cheddar["unit_grams"]) == ("cup, shredded", 113), "the note says it's shredded"
    assert (pack["unit"], pack["unit_grams"], pack["check"]) == ("pack", None, ["weight"]), "nobody knows how big it is"
    assert salt["check"] == ["amount"]
    assert (masala["food"], masala["check"]) == (None, ["food"])
    assert (draft["servings"], draft["recipe_id"]) == (4, None)


def test_reads_the_recipes_own_nutrition_facts(draft):
    assert draft["label"] == {"energy": 512, "protein": 21, "sodium": 1020}


def test_importing_checked_ingredients(client, draft, server):
    ingredients = [
        {"food_id": i["food"]["id"], "amount": i["amount"], "unit": i["unit"], "unit_grams": i["unit_grams"],
         "original_text": i["text"]}
        for i in draft["ingredients"][:3]
    ]
    pack = draft["ingredients"][3]
    ingredients.append({"food_id": pack["food"]["id"], "amount": 1, "unit": "pack", "unit_grams": 57})
    body = {"name": "Cheesy rice", "servings": 4, "ingredients": ingredients,
            "matches": {"Cheddar": pack["food"]["id"]}}
    recipe = client.post("/api/mealie/recipes/cheesy-rice", json=body).json()
    total = 277.5 * 3.65 + 100 * 1.43 + (113 + 57) * 4.03
    assert recipe["calories_per_serving"] == pytest.approx(total / 4, rel=1e-4)

    assert client.get("/api/mealie/recipes").json()["recipes"][0]["recipe_id"] == recipe["id"]
    again = client.get("/api/mealie/recipes/cheesy-rice").json()
    assert again["recipe_id"] == recipe["id"]
    assert (again["ingredients"][3]["unit_grams"], again["ingredients"][3]["check"]) == (57, []), "it remembers a pack"

    # Importing again updates the same recipe
    body["servings"] = 2
    second = client.post("/api/mealie/recipes/cheesy-rice", json=body).json()
    assert second["id"] == recipe["id"]
    assert second["calories_per_serving"] == pytest.approx(total / 2, rel=1e-4)
    assert len(client.get("/api/recipes").json()) == 1


def test_remembers_which_food_was_picked(client, session, foods, server):
    body = {"name": "Cheesy rice", "servings": 4, "matches": {"garam masala": foods("Salt")},
            "ingredients": [{"food_id": foods("Salt"), "amount": 2, "unit": "tsp"}]}
    client.post("/api/mealie/recipes/cheesy-rice", json=body)
    masala = client.get("/api/mealie/recipes/cheesy-rice").json()["ingredients"][5]
    assert (masala["food"]["name"], masala["check"]) == ("Salt, table", [])
    assert session.get(MealieMatch, "garam masala")


def test_importing_the_nutrition_label_only(client, foods, server):
    recipe = client.post("/api/mealie/recipes/cheesy-rice/label", json={"servings": 4}).json()
    assert recipe["from_label"] is True
    assert recipe["calories_per_serving"] == 512
    assert [u["label"] for u in recipe["units"]] == ["serving"], "the label doesn't say what a serving weighs"
    entry = client.post("/api/diary/2026-12-18/entries", json={
        "food_id": recipe["id"], "amount": 2, "unit": "serving", "meal": "dinner",
    }).json()
    assert entry["nutrients"] == {"energy": 1024, "protein": 42, "sodium": 2040}

    server["/api/recipes/cheesy-rice"] = RECIPE | {"nutrition": None}
    response = client.post("/api/mealie/recipes/cheesy-rice/label", json={"servings": 4})
    assert response.status_code == 422


def test_label_recipe_can_be_matched_later(client, foods, server):
    recipe = client.post("/api/mealie/recipes/cheesy-rice/label", json={"servings": 4}).json()
    body = {"name": "Cheesy rice", "servings": 1,
            "ingredients": [{"food_id": foods("Cheese"), "amount": 100, "unit": "g"}]}
    matched = client.post("/api/mealie/recipes/cheesy-rice", json=body).json()
    assert matched["id"] == recipe["id"]
    assert matched["from_label"] is False
    assert [u["label"] for u in matched["units"]] == ["serving", "g", "oz", "lb", "kg"]
    assert matched["calories_per_serving"] == pytest.approx(403)


def test_only_the_person_who_imported_it_or_an_admin_can_import_again(client, other, foods, server):
    client.post("/api/mealie/recipes/cheesy-rice/label", json={"servings": 4})
    assert other.post("/api/mealie/recipes/cheesy-rice/label", json={"servings": 1}).status_code == 403


@pytest.mark.parametrize("answer, message", [
    (httpx2.ConnectError("refused"), "Couldn't reach Mealie at http://mealie.test"),
    (httpx2.Response(401), "didn't accept the API token"),
    (httpx2.Response(500), "answered with an error (500)"),
    (httpx2.Response(200, text="<html>"), "isn't from Mealie"),
    (httpx2.Response(200, json={"hello": 1}), "isn't from Mealie"),
])
def test_problems_are_explained(client, server, answer, message):
    server["/api/recipes"] = answer
    response = client.get("/api/mealie/recipes")
    assert response.status_code == 502
    assert message in response.json()["detail"]


def test_without_a_connection(client):
    assert client.get("/api/session").json()["mealie"] is False
    response = client.get("/api/mealie/recipes")
    assert response.status_code == 502
    assert "MEALIE_URL" in response.json()["detail"]


def test_pictures(client, anonymous, server):
    server[f"/api/media/recipes/{RECIPE_ID}/images/min-original.webp"] = httpx2.Response(200, content=b"RIFF")
    response = client.get(f"/api/mealie/images/{RECIPE_ID}", params={"v": "AbCd"})
    assert (response.content, response.headers["content-type"]) == (b"RIFF", "image/webp")
    assert client.get("/api/mealie/images/not-an-id").status_code == 422
    assert anonymous.get(f"/api/mealie/images/{RECIPE_ID}").status_code == 401


@pytest.mark.parametrize("slug", ["..%2f..%2fadmin", "a%3fb=c", "a b", "%2e%2e"])
def test_addresses_on_the_mealie_server_cannot_be_made_up(client, server, slug):
    assert client.get(f"/api/mealie/recipes/{slug}").status_code == 404


@pytest.mark.parametrize("text, expected", [
    ("1 1/2 cups flour, sifted", (1.5, "cup", "flour")),
    ("1/2 cup sugar", (0.5, "cup", "sugar")),
    ("1½ cups milk", (1.5, "cup", "milk")),
    ("½ tsp. baking soda", (0.5, "tsp", "baking soda")),
    ("3 large eggs", (3, None, "large eggs")),
    ("2 (15 oz) cans black beans, drained", (30, "oz", "black beans")),
    ("1 can (15 ounces) black beans", (15, "oz", "black beans")),
    ("1 15-ounce can chickpeas", (15, "oz", "chickpeas")),
    ("15 oz can chickpeas", (15, "oz", "chickpeas")),
    ("2 cans beans", (2, "can", "beans")),
    ("Salt", (0, None, "Salt")),
    ("2 lbs chicken (boneless)", (2, "lb", "chicken")),
])
def test_reading_plain_ingredient_lines(text, expected):
    quantity, unit, name = mealie.parse_line(text)
    assert (pytest.approx(quantity), unit, name) == expected


def test_a_note_can_say_how_big_a_package_is(session, foods):
    match = mealie.match_ingredient(session, item(2.0, "can", "onion", "14.5 oz each"))
    assert (match["amount"], match["unit"], match["check"]) == (29, "oz", [])


def test_lines_without_a_food_are_still_read(session, foods):
    match = mealie.match_ingredient(session, line("3 cloves garlic, minced"))
    assert (match["food"]["name"], match["amount"], match["unit"], match["unit_grams"]) == ("Garlic, raw", 3, "clove", 3)
    assert mealie.match_ingredient(session, line("")) is None


@pytest.mark.parametrize("fields, servings", [
    ({"recipeServings": 6}, 6), ({"recipeServings": 0, "recipeYieldQuantity": 12}, 12),
    ({"recipeYield": "Makes 8 muffins"}, 8), ({"recipeYield": "a few"}, 1), ({}, 1),
])
def test_servings(fields, servings):
    assert mealie.servings_of(fields) == servings


def test_reading_the_meal_plan(server):
    server["/api/households/mealplans"] = {"total_pages": 1, "items": [
        {"date": "2026-12-24", "entryType": "dinner", "title": "Roast"},
        {"date": "2026-12-23", "entryType": "side", "title": "Salad"},
        {"date": "2026-12-23", "entryType": "breakfast", "title": "Oats"},
        # Older versions of Mealie don't filter by date
        {"date": "2027-01-15", "entryType": "lunch", "title": "Later"},
    ]}
    planned = mealie.meal_plan(date(2026, 12, 23), date(2026, 12, 29))
    assert [(item["date"], item["title"]) for item in planned] == [
        ("2026-12-23", "Oats"), ("2026-12-23", "Salad"), ("2026-12-24", "Roast"),
    ]


def test_adding_to_the_meal_plan(server, monkeypatch):
    sent = []

    def post(url, params=None, json=None, headers=None, timeout=None):
        sent.append((url, json))
        if json["entryType"] == "snack":
            return httpx2.Response(422, json={"detail": [{"msg": "Input should be 'breakfast', 'lunch', 'dinner' or 'side'"}]})
        return httpx2.Response(201, json={"id": "plan-1", **json})

    monkeypatch.setattr(httpx2, "post", post)
    assert mealie.add_to_meal_plan(date(2026, 12, 23), "dinner", "uuid-1")["id"] == "plan-1"
    assert sent[0] == ("http://mealie.test/api/households/mealplans", {
        "date": "2026-12-23", "entryType": "dinner", "title": "", "text": "", "recipeId": "uuid-1",
    })
    # What Mealie said is passed on, for an older version without snacks
    with pytest.raises(mealie.MealieError, match="answered with an error \\(422\\): Input should be 'breakfast'"):
        mealie.add_to_meal_plan(date(2026, 12, 23), "snack", title="Apple")
