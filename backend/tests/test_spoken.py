"""Taking apart what someone says they had."""
import pytest

from app.spoken import take_apart, when

ONE_FOOD = {"mac and cheese", "ham and cheese sandwich", "bacon, egg and cheese", "gin and tonic", "coffee with milk"}


@pytest.mark.parametrize("text, foods", [
    ("two eggs, toast with butter, and a large coffee", [
        (2, "", "eggs"), (1, "", "toast"), (1, "", "butter"), (1, "", "large coffee"),
    ]),
    ("I had a chicken burrito bowl with guacamole and a Diet Coke", [
        (1, "", "chicken burrito bowl"), (1, "", "guacamole"), (1, "", "Diet Coke"),
    ]),
    ("Mac and cheese and a side of broccoli", [(1, "", "Mac and cheese"), (1, "", "broccoli")]),
    ("bacon, egg and cheese, and a coffee with milk", [(1, "", "bacon, egg and cheese"), (1, "", "coffee with milk")]),
    ("a burger without the bun and a Coke, no ice", [(1, "", "burger"), (1, "", "Coke")]),
    ("chips and salsa and a gin and tonic", [(1, "", "tortilla chips"), (1, "", "salsa"), (1, "", "gin and tonic")]),
    ("Please log half a dozen oysters.", [(6, "", "oysters")]),
    ("I’d like to add a couple of tacos", [(2, "", "tacos")]),
    ("an 8-ounce steak, medium rare, with a baked potato", [(8, "oz", "steak"), (1, "", "baked potato")]),
    ("200 grams of chicken breast, 150g rice, and 12oz cola", [
        (200, "g", "chicken breast"), (150, "g", "rice"), (12, "oz", "cola"),
    ]),
    ("a cup and a half of rice", [(1.5, "cup", "rice")]),
    ("one and a half cups of soup, 1 1/2 cups milk, and ½ avocado", [
        (1.5, "cup", "soup"), (1.5, "cup", "milk"), (0.5, "", "avocado"),
    ]),
    ("half of a turkey sandwich, a quarter of a pizza, and three quarters of a cup of yogurt", [
        (0.5, "", "turkey sandwich"), (0.25, "", "pizza"), (0.75, "cup", "yogurt"),
    ]),
    ("two glasses of wine and an order of fries", [(2, "glass", "wine"), (1, "serving", "fries")]),
    ("a large bowl of soup and a 10 piece chicken nuggets", [(1, "bowl", "large soup"), (10, "piece", "chicken nuggets")]),
    # These only look like amounts and units
    ("7up, 2% milk, a quarter pounder, a 6 inch sub, glass noodles, and a 5-grain bagel", [
        (1, "", "7up"), (1, "", "2% milk"), (1, "", "quarter pounder"), (1, "", "sub"), (1, "", "glass noodles"),
        (1, "", "5-grain bagel"),
    ]),
    ("cream of mushroom soup", [(1, "", "cream of mushroom soup")]),
    ("...", []), ("12", []), ("and", []), ("9" * 50 + " eggs", []),
])
def test_finds_foods_and_amounts(text, foods):
    found = take_apart(text, lambda name: name.lower() in ONE_FOOD)
    assert [(food.amount, food.unit, food.name) for food in found] == foods


@pytest.mark.parametrize("text, expected", [
    ("a banana", (None, False)),
    ("For breakfast I had a banana", ("breakfast", False)),
    ("a burger for a late lunch", ("lunch", False)),
    ("Lunch was a burger", ("lunch", False)),
    ("dinner: soup", ("dinner", False)),
    ("I had nuts as a snack", ("snacks", False)),
    ("I had soup for supper yesterday", ("dinner", True)),
    ("last night I had pizza", ("dinner", True)),
    ("this morning I had eggs", ("breakfast", False)),
    ("a burger for brunch", (None, False)),
    # A dish, not a meal
    ("a breakfast burrito", (None, False)),
])
def test_knows_when_it_was(text, expected):
    assert when(text) == expected
    assert "burger" not in text or [food.name for food in take_apart(text, lambda name: False)] == ["burger"]
