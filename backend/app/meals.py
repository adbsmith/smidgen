"""
Turns what an iPhone sees on a photo of a meal, or hears someone say, into foods.

The photo itself never gets here. The phone sends a list, such as "chicken pad
thai, 2 cups, 400 grams in all". Both the names and the amounts are guesses, so
someone checks the result before it's logged.
"""
import re
from collections.abc import Iterator
from itertools import combinations
from math import log
from typing import Any, Optional

from sqlalchemy.orm import Session

from .foods import describe, unit_options
from .matching import Ingredient, find_food, measure_in, suggest_weight
from .models import Food, User, UserProfile
from .schemas import SeenFood
from .search import Candidate, common_foods, find_candidates, normalize, rank_foods, score, singular, stand_ins, words
from .units import MILLILITERS, canonical

# Words that say how a food was made or served. They rarely change what's in
# it much, unlike "fried", "dried", or "mashed".
_SERVED = {
    "grilled", "baked", "roasted", "roast", "steamed", "boiled", "broiled", "sauteed", "sautéed", "seared", "braised",
    "toasted", "cooked", "warm", "hot", "cold", "fresh", "freshly", "homemade", "plain", "simple", "crispy", "sliced",
    "chopped", "diced", "shredded", "grated", "cubed", "crumbled", "melted", "halved", "large", "small", "medium",
    "thin", "thick", "slice", "piece", "wedge", "strip", "chunk", "cube", "half", "leaf", "stalk", "spear", "floret",
    "fillet", "filet", "glass", "cup", "mug", "bowl", "plate", "side", "serving", "portion", "handful", "garnish",
    "topping", "order", "of", "a", "an", "the", "some",
}

# What one food comes with, such as the butter on "toast with butter"
_ALONG = re.compile(r"\s(?:with|and|in|on|topped|served)\s|[,(]")

# First parts of USDA names that make it something else: cookies, in "Cookies, peanut butter sandwich"
_SOMETHING_ELSE = {"babyfood", "candies", "cookies", "crackers", "salad dressing", "sauce", "snacks", "spices"}

# Words in the name of a dish that go without saying: where it's from, and what kind of thing it is
_GOES_WITHOUT_SAYING = {
    "with", "and", "or", "in", "on", "from", "of", "a", "the", "to", "any", "fast", "food", "restaurant", "regular",
    "plain", "type", "style", "bakery", "brewed", "coffee", "tea", "soup", "sushi", "fish", "potato", "egg", "cheese",
    "sandwich", "bun", "cake", "korean", "steak",
}

_SIZES = ("extra large", "large", "medium", "small", "miniature")

# How far the phone's guess of the weight may be off from a unit for that unit to be the likelier amount
_CLOSE = 1.35


def _plain(name: str) -> str:
    return " ".join(word for word in words(name) if word not in _SERVED and singular(word) not in _SERVED)


def _has_all(food: Food, name: str) -> bool:
    have = [singular(word) for word in words(f"{food.name} {food.brand or ''} {food.aliases or ''}")]
    return all(any(word.startswith(singular(asked)) for word in have) for asked in words(name))


def _is_dish(food: Food | Candidate) -> bool:
    """Whether it's from the USDA's survey, which has names for whole dishes"""
    return (food.source_ref or "").startswith("survey:")


def _has(have: list[str], asked: str) -> bool:
    return any(word == asked or (len(asked) > 3 and word.startswith(asked)) for word in have)


def _unasked(name: str, asked: list[str], mentioned: list[str]) -> Optional[int]:
    """
    How much there is to a dish that nobody mentioned, such as the rice in "Burrito, with rice".

    None if it's another dish, because it doesn't have everything that was asked for.
    """
    have = [singular(word) for word in words(name)]
    if not all(_has(have, word) for word in asked):
        return None
    known = [any(_has([word], one) for one in mentioned) for word in have]
    extra = {word for word, is_known in zip(have, known, strict=True) if not is_known} - _GOES_WITHOUT_SAYING
    for at, word in enumerate(have):
        # "Chicken or turkey" is fine for someone who had chicken
        if word == "or" and 0 < at < len(have) - 1 and (known[at - 1] or known[at + 1]):
            extra -= {have[at - 1], have[at + 1]}
    return len(extra)


def _dish(db: Session, name: str, whole_name: str) -> tuple[Optional[Food], int]:
    """The survey food that has all the words and the fewest others, and how much it has that nobody mentioned."""
    asked, mentioned = (
        [singular(word) for word in words(text) if word not in {"with", "and", "in", "on", "of", "a", "the"}]
        for text in (name, whole_name)
    )
    found = []
    for food in find_candidates(db, " ".join(asked), ["usda"], all_words=True) if asked else []:
        if not _is_dish(food):
            continue
        # What's in parentheses is whose it is: "Big Mac (McDonalds)"
        main, *brand = food.name.split(" (")
        by_name = [number for text in (main, food.name) if (number := _unasked(text, asked, mentioned)) is not None]
        by_alias = [
            # "Bread and butter" is also a kind of pickles, so another name has to have everything that was mentioned
            number if all(_has([singular(w) for w in words(text)], word) for word in mentioned) else number + 1
            for text in (food.aliases or "").split(", ") if (number := _unasked(text, asked, mentioned)) is not None
        ]
        if not by_name and not by_alias:
            continue
        extra = min(by_name + [number + (1 if _ALONG.search(whole_name) else 0) for number in by_alias])
        have = {singular(word) for word in words(food.name)}
        found.append((
            extra,
            not by_name,
            # Not some chain's version if nobody said so
            bool(brand) and not any(word in mentioned for word in words(brand[0])),
            # A crab cake rather than a crab cake sandwich
            "sandwich" in have and "sandwich" not in mentioned and "sub" not in mentioned,
            # Restaurants use more fat and salt than people do at home, and those are the meals this is for
            "restaurant" not in have and "fast" not in have,
            -score(asked, food), food.id,
        ))
    if not found:
        return None, 0
    extra, *_, food_id = min(found)
    return db.get(Food, food_id), extra


def _exact(db: Session, name: str) -> tuple[Optional[Food], bool]:
    """A food that's called this, and whether it's really that or only comes close"""
    # Someone's own food or recipe
    for food_id, _ in rank_foods(db, name)[:10]:
        food = db.get(Food, food_id)
        if food.source in ("custom", "recipe") and normalize(food.name) == normalize(name):
            return food, True
    if normalize(name) in common_foods():
        return find_food(db, name)[0], normalize(name) not in stand_ins()
    return None, False


def _misleading(food: Food) -> bool:
    return food.source == "usda" and food.name.split(",")[0].lower() in _SOMETHING_ELSE


def _find(db: Session, name: str) -> tuple[Optional[Food], bool]:
    """The likeliest food for something in a meal, and whether that's a confident match."""
    name = " ".join(words(name))
    names = list(dict.fromkeys(filter(None, (name, _plain(name)))))
    for attempt in names:
        food, sure = _exact(db, attempt)
        if food:
            return food, sure
    likely = []
    for attempt in names:
        dish, extra = _dish(db, attempt, name)
        if dish and not extra:
            return dish, True
        # The USDA's other foods are single things, so one that has "toast" and "butter" in its name is something else
        food, sure = (None, False) if _ALONG.search(name) else find_food(db, attempt)
        if food and not _misleading(food) and not _is_dish(food):
            if sure:
                return food, True
            if _has_all(food, attempt):
                likely.append(food)
        # A dish with more than that in its name is another dish
        likely += [dish] if dish and extra <= 2 else []
    if likely:
        return likely[0], False
    for shorter in _shorter(name):
        food = _exact(db, shorter)[0] or _dish(db, shorter, name)[0]
        if food is None:
            food, sure = find_food(db, shorter)
            # The "pot" in "hot pot" isn't a potato
            exact = food and set(normalize(shorter).split()) <= set(normalize(food.name).split())
            food = food if sure and exact and not _misleading(food) and not _is_dish(food) else None
        if food:
            return food, False
    return None, False


def _shorter(name: str) -> Iterator[str]:
    """Names that say less, best ones first: "toast with butter" is at least toast, a "spicy tuna roll" a tuna roll."""
    main = _ALONG.split(name)[0]
    if main != name:
        yield from filter(None, dict.fromkeys((main, _plain(main))))
    parts = main.split()[:5]
    for kept in range(len(parts) - 1, 0, -1):
        # What it is usually comes last, as in "Cobb salad"
        for some in sorted(combinations(parts, kept), key=lambda some: some[-1] != parts[-1]):
            # "Chicken katsu" is at least chicken, but "banana bread pudding" isn't a banana
            if kept > 1 or some[0] == parts[-1] or len(parts) == 2:
                yield " ".join(some)


def _measure(food: Food, seen: SeenFood, metric: bool) -> tuple[float, str]:
    """
    The amount in one of the food's own units, or else by weight.

    The phone says both "2 slices" and "60 grams". Slices are easier to check,
    but only if this food's slices weigh about as much.
    """
    unit = canonical(seen.unit)
    options = unit_options(food)
    counted = [option for option in options if _counts(option["label"], singular(seen.unit.lower()))]
    size = next((size for size in _SIZES if size in seen.name.lower()), None)
    if size and (sized := [option for option in counted if option["label"].lower().startswith(size)]):
        return seen.amount, sized[0]["label"]

    def off(grams: float) -> float:
        return abs(log(grams / (seen.grams / seen.amount)))

    if unit in MILLILITERS:
        label, grams, reliable = suggest_weight(food, Ingredient(seen.name, seen.name, seen.amount, unit))
        # "1 cup" of coffee may well be a mug that holds much more
        if reliable and label in {option["label"] for option in options} and (off(grams) < log(_CLOSE) or metric):
            return seen.amount, label
    elif counted:
        nearest = min(counted, key=lambda option: off(option["grams"]))
        if off(nearest["grams"]) < log(_CLOSE):
            return seen.amount, nearest["label"]
    if food.base_unit == "serving":
        return seen.amount if unit is None else 1, "serving"
    if not metric and (unit or seen.unit.lower()) in {*MILLILITERS, "bowl", "plate", "glass", "can", "bottle"}:
        # "1 1/2 cups" is easier to picture than "350 g"
        for measure, parts in (("cup", 4), ("fl oz", 1)):
            own = next((option for option in options if measure_in(option["label"]) == measure), None)
            amount = round(seen.grams / own["grams"] * parts) / parts if own else 0
            if amount and off(amount * own["grams"] / seen.amount) < log(_CLOSE):
                return amount, own["label"]
    # A guess, so it shouldn't look exact
    return max(round(seen.grams / 5) * 5 if seen.grams >= 20 else round(seen.grams), 1), food.base_unit


def _counts(label: str, unit: str) -> bool:
    """Whether a food's unit can be counted on a plate, such as "large" or "slice", unlike a measure or a package"""
    tokens = {singular(word) for word in words(label)}
    if unit in ("can", "bottle", "glass"):
        return bool(tokens & {unit, "drink"})
    if unit == "slice":
        return bool(tokens & {"slice", "piece"})
    return not tokens & {
        "g", "ml", "oz", "fl", "lb", "cup", "tbsp", "tablespoon", "tsp", "teaspoon", "pint", "quart", "package",
        "container", "can", "bottle", "jar", "box", "slice", "cubic", "inch", "yield",
    }


def match(db: Session, user: User, seen: SeenFood) -> dict[str, Any]:
    """The food and amount for one thing in a meal, in the form that ingredients from Mealie have."""
    food, sure = _find(db, seen.name)
    if food and food.name.startswith("Spices,") and seen.grams > 10:
        # A cup of curry isn't a cup of curry powder
        food, sure = None, False
    profile = db.get(UserProfile, user.id)
    amount, unit = (
        _measure(food, seen, metric=bool(profile and profile.units == "metric")) if food else (round(seen.grams), "g")
    )
    name = seen.name[:1].upper() + seen.name[1:]
    return {
        "name": seen.name, "text": f"{name}, {seen.amount:g} {seen.unit}{'s' if seen.amount > 1 else ''}",
        "amount": amount, "unit": unit, "unit_grams": None, "food": describe(food, user) if food else None,
        "check": [] if sure else ["food"],
    }
