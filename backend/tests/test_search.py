"""Which food comes first."""
import pytest

from app.models import Food
from app.search import normalize, search_foods


@pytest.mark.parametrize("query, first", [
    ("banana", "Bananas, raw"),
    ("bananas", "Bananas, raw"),
    ("ban", "Bananas, raw"),
    ("egg", "Egg, whole, cooked, hard-boiled"),
    ("olive oil", "Oil, olive, salad or cooking"),
    ("cheddar", "Cheese, cheddar"),
    ("white rice", "Rice, white, long-grain, regular, cooked, enriched"),
    ("kosher salt", "Salt, table"),
])
def test_everyday_words_find_everyday_foods(session, foods, query, first):
    assert search_foods(session, query)[0].name == first


@pytest.mark.parametrize("query, first", [
    ("burrito", "Burrito"),
    ("chicken pad thai", "Pad Thai with chicken"),
    ("white bread", "Bread, white"),
    ("sweet potato fry", "Sweet potato fries"),
    ("whopper", "Whopper (Burger King)"),
    # The survey has a banana as well, but with fewer nutrients
    ("banana", "Bananas, raw"),
    # Phones turn ' into ’
    ("grandma’s california roll", "Sushi roll, California"),
])
def test_finds_dishes_and_not_only_ingredients(session, dishes, query, first):
    assert search_foods(session, query)[0].name == first


def test_recipes_get_the_uncooked_version(session, foods):
    assert search_foods(session, "rice", cooking=True)[0].name.startswith("Rice, white, long-grain, regular, raw")
    assert search_foods(session, "egg", cooking=True)[0].name == "Egg, whole, raw, fresh"


def test_baby_food_is_last(session, foods):
    assert search_foods(session, "banana")[-1].name.startswith("Babyfood")


def test_what_you_usually_eat_comes_first(client, foods, log):
    for day in ("2026-12-16", "2026-12-17"):
        log("Egg, whole, raw", 1, "large", day=day)
    names = [food["name"] for food in client.get("/api/foods/search", params={"q": "egg"}).json()]
    assert names[0] == "Egg, whole, raw, fresh"
    # ...but a food you eat doesn't push its way into other searches
    log("Pepper, banana", 100, "g")
    assert client.get("/api/foods/search", params={"q": "ban"}).json()[0]["name"] == "Pepper, banana, raw"
    assert client.get("/api/foods/search", params={"q": "salt"}).json()[0]["name"] == "Salt, table"


def test_accents_and_punctuation_do_not_matter(session, foods):
    session.add(Food(source="custom", name="Jalapeño & crème fraîche dip", nutrients={"energy": 200}, incomplete=[]))
    session.commit()
    for query in ("jalapeno", "creme fraiche", "JALAPEÑO dip", "dip (jalapeño)"):
        assert search_foods(session, query)[0].name.startswith("Jalapeño"), query


@pytest.mark.parametrize("query", ["", "   ", '"', "* OR", "AND", "name:", "a\" OR \"b", "🍌", "-", "(", "NEAR("])
def test_odd_searches_do_no_harm(client, foods, query):
    assert client.get("/api/foods/search", params={"q": query}).status_code == 200


def test_settles_for_some_of_the_words(session, foods):
    assert search_foods(session, "banana xyzzy")[0].name == "Bananas, raw"
    assert search_foods(session, "xyzzy") == []


@pytest.mark.parametrize("text, expected", [
    ("Strawberries", "strawberry"), ("Tomatoes, diced", "tomato diced"), ("Swiss cheese", "swiss cheese"),
    ("Brussels sprouts", "brussel sprout"), ("Asparagus", "asparagus"), ("Radishes", "radish"),
])
def test_normalize(text, expected):
    assert normalize(text) == expected
