"""
Reads USDA's survey foods (FNDDS): what people say they ate, such as "Pad Thai with chicken".

USDA's other files mostly have ingredients. This one has dishes, sandwiches,
and drinks the way they're served, with the amounts people usually have. It
knows fewer nutrients, 65 of them, so a food that's in the others as well is
taken from there.
"""
import io
import json
import re
from collections.abc import Iterator
from typing import IO, Any, Optional

# What's for babies, and what's only there to make the survey's other foods with
_SKIPPED = ("Baby", "Formula", "Human milk", "Not included", "Vegetables on a sandwich")

# The survey's way of saying that nobody said more: "not further specified", and "not specified as to"
_UNSPECIFIED = re.compile(r",?(?: or)? (?:\(NFS\)|NFS\b|NS as to (?:light, heavy, or half and half|[^,()]+))")

# Measures nobody would pick: ounces are there for every food already, and the rest take a ruler
_UNUSED = re.compile(r"^(?:oz\b|lb\b)|\b(?:cubic|surface) inch")

# Other names for a food that say nothing on their own, such as "any 2 or more meats"
_VAGUE = re.compile(r"\b(?:any|all|NFS|NS|excluding|including|homemade|home recipe|plain or)\b", re.IGNORECASE)


def read_foods(file: IO[bytes]) -> Iterator[dict[str, Any]]:
    """The foods, with "amounts" of nutrients by USDA's numbers."""
    names = set()
    decoder = json.JSONDecoder()
    for line in io.TextIOWrapper(file, "utf-8-sig"):
        # Each food has a line of its own. All of them at once would take up half a gigabyte of memory.
        try:
            food = _food(decoder.raw_decode(line.strip())[0])
        except (ValueError, LookupError, TypeError):
            # The start of the list. Its end comes after the last food, on the same line.
            continue
        if food and food["name"].lower() not in names:
            names.add(food["name"].lower())
            yield food


def _food(item: dict[str, Any]) -> Optional[dict[str, Any]]:
    category = (item.get("wweiaFoodCategory") or {}).get("wweiaFoodCategoryDescription") or ""
    if not item.get("foodCode") or category.startswith(_SKIPPED):
        return None
    other_names = [
        attribute["value"] for attribute in item.get("foodAttributes", [])
        if (attribute.get("foodAttributeType") or {}).get("name") == "Additional Description" and attribute.get("value")
    ]
    return {
        # This code stays the same from one survey to the next
        "ref": f"survey:{item['foodCode']}",
        "name": _UNSPECIFIED.sub("", item["description"]).strip(" ,"),
        "category": category or None,
        "aliases": ", ".join(name for name in other_names if not _VAGUE.search(name)) or None,
        "amounts": {
            nutrient["nutrient"]["number"]: nutrient["amount"]
            for nutrient in item.get("foodNutrients", []) if nutrient.get("amount") is not None
        },
        "servings": _servings(item.get("foodPortions", [])),
    }


def _servings(portions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The food's measures, with the one that comes closest to a usual amount first."""
    usual = None
    servings: dict[str, dict[str, Any]] = {}
    for portion in sorted(portions, key=lambda p: p.get("sequenceNumber") or 0):
        text, grams = portion.get("portionDescription") or "", portion.get("gramWeight")
        if text == "Quantity not specified":
            usual = grams
        label = _UNSPECIFIED.sub("", text).removeprefix("1 ").strip()
        # What doesn't start with 1 is something like "10 chips" or "Guideline amount per cup"
        if grams and text.startswith("1 ") and label and not label[0].isdigit() and not _UNUSED.search(label):
            servings.setdefault(label, {"label": label, "grams": grams})
    return _usual_first(list(servings.values()), usual)


def _usual_first(servings: list[dict[str, Any]], usual: Optional[float]) -> list[dict[str, Any]]:
    """
    Put the measure that people usually have at the top, with how many of it.

    The survey has that as a weight. For a burrito, it's the same as a medium
    one. For sushi, it's 6 pieces.
    """
    if not usual:
        return servings
    best = None
    for serving in servings:
        amount = usual / serving["grams"]
        # Half a cup is fine, but nobody has half a burrito as a rule
        parts = (0.25, 0.5, 0.75, 1.5, 2.5) if serving["label"].startswith("cup") else ()
        nearest = min((*range(1, 17), *parts), key=lambda n: abs(amount - n))
        if abs(amount / nearest - 1) < 0.03:
            rank = (abs(nearest - 1), len(serving["label"]))
            if best is None or rank < best[0]:
                best = rank, serving, nearest
    if best is None:
        return [{"label": "typical serving", "grams": usual}, *servings]
    _, first, amount = best
    if amount != 1:
        first["amount"] = amount
    return [first, *(serving for serving in servings if serving is not first)]
