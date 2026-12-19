"""
Turns what an iPhone sees on a photo of a meal into foods.

The photo itself never gets here. The phone sends a list, such as "chicken
breast, 1 piece, 150 grams in all". Both the names and the amounts are
guesses, so someone checks the result before it's logged.
"""
import re
from math import log
from typing import Any, Optional

from sqlalchemy.orm import Session

from .foods import describe, unit_options
from .matching import Ingredient, find_food, suggest_weight
from .models import Food, User
from .schemas import SeenFood
from .search import common_foods, normalize, rank_foods, singular, words
from .units import MILLILITERS, canonical

# Words that say how a food was made or served. They rarely change what's in
# it much, unlike "fried", "dried", or "mashed".
_SERVED = {
    "grilled", "baked", "roasted", "roast", "steamed", "boiled", "broiled", "sauteed", "sautéed", "seared", "braised",
    "toasted", "cooked", "warm", "hot", "cold", "fresh", "freshly", "homemade", "plain", "simple", "crispy", "sliced",
    "chopped", "diced", "shredded", "grated", "cubed", "crumbled", "melted", "halved", "large", "small", "medium",
    "thin", "thick", "slice", "piece", "wedge", "strip", "chunk", "cube", "half", "leaf", "stalk", "spear", "floret",
    "fillet", "filet", "glass", "cup", "mug", "bowl", "plate", "side", "serving", "portion", "handful", "garnish",
    "topping", "of", "a", "an", "the", "some",
}

# What one food comes with, such as the butter on "toast with butter"
_ALONG = re.compile(r"\s(?:with|and|in|on|topped|served)\s|[,(]")

# First parts of USDA names that make it something else: cookies, in "Cookies, peanut butter sandwich"
_SOMETHING_ELSE = {"babyfood", "candies", "cookies", "crackers", "salad dressing", "snacks", "spices"}


def _plain(name: str) -> str:
    return " ".join(word for word in words(name) if word not in _SERVED and singular(word) not in _SERVED)


def _has_all(food: Food, name: str) -> bool:
    have = [singular(word) for word in words(f"{food.name} {food.brand or ''} {food.aliases or ''}")]
    return all(any(word.startswith(singular(asked)) for word in have) for asked in words(name))


def _find(db: Session, name: str) -> tuple[Optional[Food], bool]:
    """The likeliest food for something on a photo, and whether that's a confident match."""
    name = name.lower().strip()
    main = _ALONG.split(name)[0]
    everyday = common_foods()
    likely = []
    for attempt in dict.fromkeys(filter(None, (name, _plain(name)))):
        # Someone's own food or recipe with just this name
        for food_id, _ in rank_foods(db, attempt)[:10]:
            food = db.get(Food, food_id)
            if food.source in ("custom", "recipe") and normalize(food.name) == normalize(attempt):
                return food, True
        food, sure = find_food(db, attempt)
        if food is None:
            continue
        if normalize(attempt) in everyday:
            return food, True
        misleading = food.source == "usda" and food.name.split(",")[0].lower() in _SOMETHING_ELSE
        if sure and main == name and not misleading:
            return food, True
        if _has_all(food, attempt) and not misleading:
            likely.append(food)
    if main != name:
        # "Toast with butter" is at least toast
        food, _ = _find(db, main)
        likely = [food, *likely] if food else likely
    else:
        # A Caesar salad is at least a salad
        rest = _plain(name).split()[1:]
        kinds = (" ".join(rest[start:]) for start in range(len(rest)))
        if kind := next((kind for kind in kinds if normalize(kind) in everyday), None):
            likely = [find_food(db, kind)[0], *likely]
    return next((food for food in likely if food), None), False


def _measure(food: Food, seen: SeenFood) -> tuple[float, str]:
    """
    The amount in one of the food's own units, or else in grams.

    The photo says both "2 slices" and "60 grams". Slices are easier to check,
    but only if this food's slices weigh about as much.
    """
    unit = canonical(seen.unit)
    options = unit_options(food)
    if unit in MILLILITERS:
        label, _, reliable = suggest_weight(food, Ingredient(seen.name, seen.name, seen.amount, unit))
        if reliable and label in {option["label"] for option in options}:
            return seen.amount, label
    else:
        each = seen.grams / seen.amount
        sizes = [
            (abs(log(option["grams"] / each)), option["label"]) for option in options
            if _counts(option["label"], singular(seen.unit.lower()))
        ]
        if sizes and min(sizes)[0] < log(1.5):
            return seen.amount, min(sizes)[1]
    if food.base_unit == "serving":
        return seen.amount if unit is None else 1, "serving"
    # A guess, so it shouldn't look exact
    return max(round(seen.grams / 5) * 5 if seen.grams >= 20 else round(seen.grams), 1), food.base_unit


def _counts(label: str, unit: str) -> bool:
    """Whether a food's unit can be counted on a photo, such as "large" or "slice", unlike a measure or a package"""
    tokens = {singular(word) for word in words(label)}
    if unit == "slice":
        return "slice" in tokens
    return not tokens & {
        "g", "ml", "oz", "fl", "lb", "cup", "tbsp", "tsp", "pint", "quart", "package", "container", "can", "bottle",
        "jar", "box", "slice", "cubic", "inch", "yield",
    }


def match(db: Session, user: User, seen: SeenFood) -> dict[str, Any]:
    """The food and amount for something on a photo, in the form that ingredients from Mealie have."""
    food, sure = _find(db, seen.name)
    if food and food.name.startswith("Spices,") and seen.grams > 10:
        # A cup of curry isn't a cup of curry powder
        food, sure = None, False
    amount, unit = _measure(food, seen) if food else (round(seen.grams), "g")
    name = seen.name[:1].upper() + seen.name[1:]
    return {
        "name": seen.name, "text": f"{name}, {seen.amount:g} {seen.unit}{'s' if seen.amount > 1 else ''}",
        "amount": amount, "unit": unit, "unit_grams": None, "food": describe(food, user) if food else None,
        "check": [] if sure else ["food"],
    }
