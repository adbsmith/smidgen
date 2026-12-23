"""Units: the ones every food has, and the cups and spoons worked out from a food's own measure."""
import pytest

from app.units import MILLILITERS, converted_units, measure_in, weight_units


def test_what_every_food_comes_in():
    assert [unit for unit, _ in weight_units("g")] == ["g", "oz", "lb", "kg"]
    assert [unit for unit, _ in weight_units("ml")] == ["ml", "fl oz", "cup", "tbsp", "tsp", "l"]
    assert weight_units("serving") == [("serving", 1.0)]
    assert dict(weight_units("g"))["lb"] == pytest.approx(453.59237)


def test_spoons_from_a_tablespoon():
    """Peanut butter: a tablespoon weighs 16 g"""
    units = dict(converted_units("g", [("tbsp", 16.0)]))
    assert list(units) == ["cup", "tsp", "fl oz", "ml"]
    assert units["cup"] == pytest.approx(256) and units["tsp"] == pytest.approx(16 / 3)
    assert units["ml"] == pytest.approx(16 / MILLILITERS["tbsp"])


def test_measures_that_say_how_the_food_was_cut():
    """A cup of chopped onion holds more than a cup of sliced, so each gives its own spoons"""
    units = converted_units("g", [("cup, chopped", 160.0), ("medium", 110.0), ("cup, sliced (1/4\" thick)", 115.0)])
    assert units == [
        ("tbsp, chopped", pytest.approx(10)), ("tsp, chopped", pytest.approx(10 / 3)),
        ("tbsp, sliced", pytest.approx(7.1875)), ("tsp, sliced", pytest.approx(7.1875 / 3)),
    ]
    # Fluid ounces of onion would be odd, so only a plain measure gives those
    assert converted_units("g", [("cup packed", 220.0)])[0] == ("tbsp, packed", pytest.approx(13.75))


def test_fluid_ounces_only_for_what_pours():
    """Granola is far lighter than water, and nobody measures it in milliliters. Oil is close enough."""
    assert [unit for unit, _ in converted_units("g", [("cup", 82.5)])] == ["tbsp", "tsp"]
    assert [unit for unit, _ in converted_units("g", [("tbsp", 13.6)])] == ["cup", "tsp", "fl oz", "ml"]


def test_measures_that_are_there_already():
    # Milk has its cup and its fluid ounce from the USDA
    units = dict(converted_units("g", [("cup", 244.0), ("fl oz", 30.5), ("quart", 976.0)]))
    assert list(units) == ["tbsp", "tsp", "ml"] and units["ml"] == pytest.approx(244 / MILLILITERS["cup"])
    # A note in brackets doesn't make it another measure
    assert [unit for unit, _ in converted_units("g", [("cup (8 fl oz)", 240.0)])] == ["tbsp", "tsp", "fl oz", "ml"]
    # Liquids come in every unit of volume anyway, and a slice is no measure of volume
    assert converted_units("ml", [("bottle", 500.0), ("cup", 240.0)]) == []
    assert converted_units("g", [("slice", 28.0), ("medium", 118.0)]) == []


@pytest.mark.parametrize(("label", "unit"), [
    ("cup", "cup"), ("cup, chopped", "cup"), ("Tbsp", "tbsp"), ("fl oz", "fl oz"), ("tablespoon", "tbsp"),
    ("slice", None), ("cupcake", None),
])
def test_telling_a_measure_of_volume(label, unit):
    assert measure_in(label) == unit


def test_logging_a_food_in_converted_units(client, foods):
    """Any food with a measure of volume can be logged in the others: here, butter by the teaspoon"""
    butter = client.post("/api/foods", json={
        "name": "Butter", "nutrients": {"energy": 717}, "servings": [{"label": "tbsp", "grams": 14.2}],
    }).json()
    units = {unit["label"]: unit for unit in butter["units"]}
    assert [label for label in units] == ["tbsp", "cup", "tsp", "fl oz", "ml", "g", "oz", "lb", "kg"]
    assert units["tbsp"]["own"] is True and units["tsp"]["own"] is False
    entry = client.post("/api/diary/2026-12-18/entries", json={
        "meal": "breakfast", "food_id": butter["id"], "amount": 2, "unit": "tsp",
    }).json()
    assert entry["unit"] == "tsp" and entry["nutrients"]["energy"] == pytest.approx(717 * 2 * 14.2 / 3 / 100, rel=1e-3)


def test_a_drinks_own_cup_stays(client):
    """A label's cup is 240 ml, a little more than a cup in a recipe"""
    juice = client.post("/api/foods", json={
        "name": "Orange juice", "base_unit": "ml", "nutrients": {"energy": 46},
        "servings": [{"label": "cup", "grams": 240}, {"label": "fl oz", "grams": 30}],
    }).json()
    units = {unit["label"]: unit["grams"] for unit in juice["units"]}
    assert units["cup"] == 240 and units["fl oz"] == pytest.approx(MILLILITERS["fl oz"])
    assert list(units) == ["cup", "ml", "fl oz", "tbsp", "tsp", "l"]


def test_a_serving_in_a_unit_every_food_has(client):
    """ "1 oz (28 g)" and "30 g" are serving sizes on labels. After the first, those units only say the same again."""
    def units(base_unit, *servings):
        food = client.post("/api/foods", json={
            "name": "Almonds", "base_unit": base_unit, "nutrients": {"energy": 579}, "servings": list(servings),
        }).json()
        return [(unit["label"], unit["grams"], unit["default_amount"], unit["own"]) for unit in food["units"]]

    almonds = units("g", {"label": "oz", "grams": 28, "default_amount": 1}, {"label": "almonds", "grams": 28 / 23})
    assert almonds[:3] == [("oz", 28, 1, True), ("almonds", pytest.approx(1.217, abs=0.001), 1, True), ("g", 1, 100, False)]
    assert [unit[0] for unit in almonds] == ["oz", "almonds", "g", "lb", "kg"]
    assert units("g", {"label": "g", "grams": 1, "default_amount": 30})[0] == ("g", 1, 30, True)
    assert units("g", {"label": "slice", "grams": 28}, {"label": "oz", "grams": 28})[1] == ("g", 1, 100, False)
    assert units("ml", {"label": "fl oz", "grams": 355 / 12, "default_amount": 12})[0][:3] == ("fl oz", 355 / 12, 12)
