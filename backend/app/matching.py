"""
Finds the food, and the weight, behind words such as "2 cups cooked rice".

The words come from a recipe in Mealie or from a photo of a meal. They rarely
are a food's exact name, so this also says how far a match can be trusted.
"""
import re
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

from .foods import unit_options
from .models import Food
from .search import normalize, rank_foods, singular, words
from .units import GRAMS, MILLILITERS, canonical


@dataclass
class Ingredient:
    """What goes into a recipe or onto a plate, such as "2 cups rice", split into its parts."""
    # The whole line, as it was written
    text: str
    name: str
    quantity: float
    unit: Optional[str]
    note: str = ""


# Words that say how an ingredient is prepared or sold, not what it is
DESCRIPTIONS = {
    "fresh", "freshly", "large", "small", "medium", "extra", "ripe", "organic", "chopped", "diced", "minced", "sliced",
    "grated", "shredded", "peeled", "cooked", "raw", "frozen", "dried", "dry", "boneless", "skinless", "lean", "plain",
    "pure", "good", "quality", "whole", "halved", "packed", "melted", "softened", "optional", "divided", "thinly",
    "finely", "roughly", "skinny", "thin", "thick", "cut", "style",
}

# A match that scores lower than this has little to do with the ingredient
WORTH_SUGGESTING = 7


def find_food(
    db: Session, name: str, user_id: Optional[int] = None, cooking: bool = False
) -> tuple[Optional[Food], bool]:
    """The likeliest food for a name, and whether the match is a confident one. Set `cooking` when it's for a recipe."""
    ranked = rank_foods(db, name, user_id, cooking=cooking)
    if ranked:
        food_id, points = ranked[0]
        food = db.get(Food, food_id)
        # An everyday name, or the food's own name is what was asked for
        sure = points >= 25 or (points >= 14 and normalize(name) in normalize(food.name))
        if sure or points >= WORTH_SUGGESTING:
            return food, sure
    return None, False


# A can that doesn't say how big it is: most are 15 oz. Someone's asked to check it.
LIKELY_CAN_GRAMS = 425

# Ways of preparing a food that change how much fits in a cup. A measure with
# one of these is only right if the recipe says so.
_STATES = {"whipped", "melted", "mashed", "pureed", "ground", "condensed", "crumb", "unpacked", "dehydrated", "heaping"}


def _labels(food: Food) -> list[tuple[str, set[str], float]]:
    return [(o["label"], {singular(w) for w in words(o["label"])}, o["grams"]) for o in unit_options(food)]


def suggest_weight(food: Food, ingredient: Ingredient) -> tuple[str, Optional[float], bool]:
    """
    The unit to measure an ingredient in, the weight of one, and whether that's reliable.

    The weight is None when there's no telling, as with "1 pack".
    """
    labels = _labels(food)
    unit = ingredient.unit
    described = {singular(w) for w in words(f"{ingredient.name} {ingredient.note}")}

    if unit in GRAMS:
        options = {label: grams for label, _, grams in labels}
        return (unit, options[unit], True) if unit in options else (unit, GRAMS[unit], True)

    if unit in MILLILITERS:
        # The food's own measure in this unit. Where there are several, such as
        # "cup, shredded" and "cup, diced", the one the recipe describes.
        def fit(tokens: set[str]) -> tuple[int, bool, int, int]:
            return len(tokens & described), "fluid" in tokens, -len((tokens & _STATES) - described), -len(tokens)

        same = [(fit(tokens), label, grams) for label, tokens, grams in labels if measure_in(label) == unit]
        if same:
            _, label, grams = max(same)
            return label, grams, True
        # Another measure of volume, converted: 16 tablespoons are a cup
        volumes = [(fit(tokens), grams / MILLILITERS[measure])
                   for label, tokens, grams in labels if (measure := measure_in(label))]
        if volumes:
            return unit, max(volumes)[1] * MILLILITERS[unit], True
        # Near enough for anything watery
        return unit, MILLILITERS[unit], False

    if unit:
        wanted = {singular(w) for w in words(unit)}
        for label, tokens, grams in labels:
            if wanted <= tokens:
                return label, grams, True
        return unit, LIKELY_CAN_GRAMS if wanted == {"can"} else None, False

    # A plain count, such as "2 onions". The likeliest size is listed first.
    counted = [(label, tokens, grams) for label, tokens, grams in labels
               if not measure_in(label) and not tokens & {"serving", "oz", "lb", "package", "can", "container", "g"}]
    for size in {"small", "medium", "large"} & described:
        for label, tokens, grams in counted:
            if size in tokens:
                return label, grams, True
    if counted:
        label, _, grams = counted[0]
        return label, grams, True
    return "whole", None, False


def measure_in(label: str) -> Optional[str]:
    """The unit of volume a household measure starts with: "cup" for "cup, chopped" or "cup packed"."""
    if label.lower().startswith("fl oz"):
        return "fl oz"
    unit = canonical(re.split(r"[\s,(]", label)[0])
    return unit if unit in MILLILITERS else None
