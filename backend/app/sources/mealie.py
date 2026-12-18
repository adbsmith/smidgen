"""
Brings recipes over from Mealie.

Mealie knows a recipe's ingredients, but not their nutrients. This matches
each ingredient to a food and works out its weight; someone then checks the
result before it's saved, because "1 pack" can't be turned into grams without
asking.
"""
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Optional

import httpx2
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..foods import describe, recipe_unit, unit_options
from ..models import Food, MealieMatch, Recipe
from ..search import normalize, rank_foods, singular, words
from ..units import GRAMS, MILLILITERS, canonical


class MealieError(Exception):
    """Mealie couldn't be reached or didn't answer as expected. The message is for the person using the app."""


def _request(path: str, params: Optional[dict[str, Any]] = None) -> httpx2.Response:
    if not settings.mealie_configured:
        raise MealieError("Mealie isn't connected. Set MEALIE_URL and MEALIE_API_TOKEN on the server.")
    headers = {"Authorization": f"Bearer {settings.mealie_api_token}"}
    try:
        response = httpx2.get(f"{settings.mealie_url}{path}", params=params, headers=headers, timeout=15)
    except httpx2.HTTPError as error:
        raise MealieError(f"Couldn't reach Mealie at {settings.mealie_url}. Check that it's running.") from error
    if response.status_code in (401, 403):
        raise MealieError("Mealie didn't accept the API token. Make a new one in Mealie and update MEALIE_API_TOKEN.")
    if response.status_code == 404:
        raise MealieError("Mealie doesn't have that recipe anymore.")
    if response.is_error:
        raise MealieError(f"Mealie answered with an error ({response.status_code}).")
    return response


def _json(path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    try:
        data = _request(path, params).json()
    except ValueError as error:
        raise MealieError(f"The answer from {settings.mealie_url} isn't from Mealie. Check MEALIE_URL.") from error
    if not isinstance(data, dict):
        raise MealieError(f"The answer from {settings.mealie_url} isn't from Mealie. Check MEALIE_URL.")
    return data


def list_recipes(search: str = "", page: int = 1, per_page: int = 30) -> dict[str, Any]:
    params: dict[str, Any] = {"page": page, "perPage": per_page, "orderBy": "name", "orderDirection": "asc"}
    if search:
        params["search"] = search
    data = _json("/api/recipes", params)
    if "items" not in data:
        raise MealieError(f"The answer from {settings.mealie_url} isn't from Mealie. Check MEALIE_URL.")
    return data


@lru_cache(maxsize=256)
def fetch_image(recipe_id: str, _version: str) -> bytes:
    """A recipe's small picture. Kept in memory until Mealie gives it a new version."""
    return _request(f"/api/media/recipes/{recipe_id}/images/min-original.webp").content


def fetch_recipe(slug: str) -> dict[str, Any]:
    return _json(f"/api/recipes/{slug}")


# --- Servings and the recipe's own nutrition facts ---

def servings_of(recipe: dict[str, Any]) -> float:
    """How many servings a recipe makes. Mealie keeps it in different places, depending on its version."""
    for value in (recipe.get("recipeServings"), recipe.get("recipeYieldQuantity")):
        if isinstance(value, (int, float)) and value > 0:
            return float(value)
    found = re.search(r"\d+(?:\.\d+)?", str(recipe.get("recipeYield") or ""))
    return float(found.group()) if found and float(found.group()) > 0 else 1.0


# Mealie's nutrition fields, and the unit each is in
_LABEL = {
    "calories": ("energy", 1), "carbohydrateContent": ("carbs", 1), "cholesterolContent": ("cholesterol", 1),
    "fatContent": ("fat", 1), "fiberContent": ("fiber", 1), "proteinContent": ("protein", 1),
    "saturatedFatContent": ("saturated_fat", 1), "sodiumContent": ("sodium", 1), "sugarContent": ("sugars", 1),
    "transFatContent": ("trans_fat", 1),
}


def label_nutrients(recipe: dict[str, Any]) -> dict[str, float]:
    """The nutrients in one serving, from the nutrition facts that came with a recipe."""
    result = {}
    for name, (key, factor) in _LABEL.items():
        # Usually just "690", but some sites write "690 kcal"
        found = re.search(r"\d+(?:[.,]\d+)?", str((recipe.get("nutrition") or {}).get(name) or "").replace(",", ""))
        if found:
            result[key] = float(found.group()) * factor
    return result


# --- Matching ingredients ---

@dataclass
class Ingredient:
    """An ingredient line from Mealie."""
    text: str
    name: str
    quantity: float
    unit: Optional[str]
    note: str


_FRACTIONS = {"½": 0.5, "⅓": 1 / 3, "⅔": 2 / 3, "¼": 0.25, "¾": 0.75, "⅛": 0.125, "⅜": 0.375, "⅝": 0.625, "⅞": 0.875}
_QUANTITY = re.compile(rf"^\s*(\d+(?:\.\d+)?)?\s*(?:(\d+)\s*/\s*(\d+)|([{''.join(_FRACTIONS)}]))?\s*")


# A package and its size, such as "(14.5 oz) can" or "15-ounce can"
_PACKAGE = r"(?:cans?|jars?|packages?|packs?|packets?|pkgs?|bags?|boxe?s?|bottles?|containers?|tins?|cartons?)"
_SIZE = re.compile(
    r"(\d+(?:\.\d+)?)\s*-?\s*(fl\.? oz|fluid ounces?|oz|ounces?|lbs?|pounds?|grams?|g|kg|ml|l)\b\.?", re.I
)
_SIZED_PACKAGES = (
    re.compile(rf"^\(?\s*{_SIZE.pattern}[^)a-z]*\)?\s*{_PACKAGE}\s+(?:of\s+)?", re.I),   # (15 oz) can beans
    re.compile(rf"^{_PACKAGE}\s*\(\s*{_SIZE.pattern}[^)]*\)\s*(?:of\s+)?", re.I),        # can (15 oz) beans
)


def parse_line(text: str) -> tuple[float, Optional[str], str]:
    """Split a plain line such as "1 1/2 cups flour, sifted" into its amount, unit, and food."""
    text = re.sub(r"(\d)\s+(\d+\s*/)", r"\1 \2", text.strip())
    found = _QUANTITY.match(text)
    whole, top, bottom, symbol = found.groups()
    if top is None and whole and (fraction := re.match(r"\s*(\d+)\s*/\s*(\d+)\s*", text)):
        # "1/2": the first number isn't a whole number but the top of a fraction
        quantity, rest = int(fraction[1]) / max(int(fraction[2]), 1), text[fraction.end():]
    else:
        quantity = float(whole or 0)
        if top:
            quantity += int(top) / max(int(bottom), 1)
        elif symbol:
            quantity += _FRACTIONS[symbol]
        rest = text[found.end():]
    for pattern in _SIZED_PACKAGES:
        if package := pattern.match(rest):
            # "2 (15 oz) cans beans" is 30 oz of beans
            size, unit, name = float(package[1]), canonical(package[2]), rest[package.end():]
            return (quantity or 1) * size, unit, re.split(r"[,(]", name)[0].strip()
    first, _, after = rest.partition(" ")
    if after and re.fullmatch(_PACKAGE, first, re.I):
        return quantity, singular(first.lower()), re.split(r"[,(]", after)[0].strip()
    unit = canonical(first) if after else None
    name = re.sub(rf"^{_PACKAGE}\s+(?:of\s+)?", "", after, flags=re.I) if unit else rest
    return quantity, unit, re.split(r"[,(]", name)[0].strip()


def read_ingredient(item: dict[str, Any]) -> Optional[Ingredient]:
    """An ingredient from Mealie's API, or None if the line is only a heading."""
    food, unit, note = item.get("food"), item.get("unit"), str(item.get("note") or "").strip()
    text = str(item.get("originalText") or item.get("display") or note).strip()
    if isinstance(food, dict) and food.get("name"):
        unit_name = None
        if isinstance(unit, dict):
            unit_name = canonical(unit.get("name")) or canonical(unit.get("abbreviation")) or unit.get("name")
        quantity = float(item.get("quantity") or 0)
        if unit_name and re.fullmatch(_PACKAGE, unit_name, re.I) and (size := _SIZE.search(f"{note} {text}")):
            quantity, unit_name = (quantity or 1) * float(size[1]), canonical(size[2])
        return Ingredient(text or food["name"], food["name"], quantity, unit_name, note)
    if not note and not text:
        return None
    # Mealie hasn't split this line into its parts
    quantity, unit_name, name = parse_line(note or text)
    return Ingredient(note or text, name, quantity, unit_name, "") if name else None


# Words that say how an ingredient is prepared or sold, not what it is
_DESCRIPTIONS = {
    "fresh", "freshly", "large", "small", "medium", "extra", "ripe", "organic", "chopped", "diced", "minced", "sliced",
    "grated", "shredded", "peeled", "cooked", "raw", "frozen", "dried", "dry", "boneless", "skinless", "lean", "plain",
    "pure", "good", "quality", "whole", "halved", "packed", "melted", "softened", "optional", "divided", "thinly",
    "finely", "roughly", "skinny", "thin", "thick", "cut", "style",
}


def suggest_food(db: Session, name: str) -> tuple[Optional[Food], bool]:
    """The likeliest food for an ingredient, and whether the match is a confident one."""
    remembered = db.get(MealieMatch, name.lower())
    if remembered:
        food = db.get(Food, remembered.food_id)
        if food and not food.hidden:
            return food, True

    attempts = [name]
    core = " ".join(word for word in words(name) if word not in _DESCRIPTIONS)
    if core and core != name.lower():
        attempts.append(core)
    for attempt in attempts:
        ranked = rank_foods(db, attempt, cooking=True)
        if ranked:
            food_id, points = ranked[0]
            food = db.get(Food, food_id)
            # An everyday name, or the food's own name is what was asked for
            sure = points >= 30 or (points >= 14 and normalize(attempt) in normalize(food.name))
            if sure or points >= WORTH_SUGGESTING:
                return food, sure
    return None, False


# A match that scores lower than this has little to do with the ingredient
WORTH_SUGGESTING = 7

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


def match_ingredient(db: Session, item: dict[str, Any]) -> Optional[dict[str, Any]]:
    """One ingredient, with the food and weight suggested for it."""
    ingredient = read_ingredient(item)
    if ingredient is None:
        return None
    result: dict[str, Any] = {
        "name": ingredient.name, "text": ingredient.text, "amount": ingredient.quantity,
        "unit": ingredient.unit, "unit_grams": None, "food": None,
        # What someone should check: "food", "weight", or "amount" (none given, as in "salt to taste")
        "check": [],
    }
    food, sure = suggest_food(db, ingredient.name)
    if food is None or not (sure or ingredient.quantity):
        result["check"] = ["food"]
        return result
    if not sure:
        result["check"].append("food")

    if ingredient.quantity or ingredient.unit:
        unit, grams, reliable = suggest_weight(food, ingredient)
    else:
        # "Salt, to taste": whatever it's usually measured in
        usual = unit_options(food)[0]
        unit, grams, reliable = usual["label"], usual["grams"], True
    remembered = db.get(MealieMatch, ingredient.name.lower())
    if remembered and remembered.food_id == food.id and (ingredient.unit or "whole") in remembered.unit_grams:
        unit = ingredient.unit or "whole"
        grams, reliable = remembered.unit_grams[unit], True
    if not ingredient.quantity:
        result["check"].append("amount")
    elif not reliable:
        result["check"].append("weight")
    units = unit_options(food)
    if unit not in {option["label"] for option in units}:
        units.insert(0, recipe_unit(unit, grams))
    result |= {"food": {**describe(food), "units": units}, "unit": unit, "unit_grams": grams}
    return result


def draft(db: Session, slug: str) -> dict[str, Any]:
    """A Mealie recipe with a food suggested for each ingredient, for someone to check."""
    recipe = fetch_recipe(slug)
    existing = db.scalar(
        select(Recipe).join(Recipe.food).where(Recipe.mealie_id == str(recipe.get("id")), Food.hidden.is_(False))
    )
    label = label_nutrients(recipe)
    return {
        "mealie_id": recipe.get("id"),
        "slug": recipe.get("slug") or slug,
        "name": recipe.get("name") or slug,
        "servings": servings_of(recipe),
        "ingredients": [
            matched for item in recipe.get("recipeIngredient") or [] if (matched := match_ingredient(db, item))
        ],
        # What the recipe says about itself, per serving
        "label": label if "energy" in label else None,
        "recipe_id": existing.food_id if existing else None,
    }


def remember(db: Session, matches: dict[str, int], ingredients: list[dict[str, Any]]) -> None:
    """Keep the foods someone picked, and the weights they filled in, for the next recipe."""
    weights: dict[int, dict[str, float]] = {}
    for item in ingredients:
        own = {option["label"] for option in unit_options(db.get(Food, item["food_id"]))}
        if item.get("unit_grams") and item["unit"] not in own:
            weights.setdefault(item["food_id"], {})[item["unit"]] = item["unit_grams"]
    for name, food_id in matches.items():
        key = name.lower()
        match = db.get(MealieMatch, key)
        if match is None or match.food_id != food_id:
            match = db.merge(MealieMatch(name=key, food_id=food_id, unit_grams={}))
        match.unit_grams = {**match.unit_grams, **weights.get(food_id, {})}
