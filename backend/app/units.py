"""Units of weight and volume, as people and recipes write them."""
import re
from typing import Optional

GRAMS = {"g": 1.0, "kg": 1000.0, "mg": 0.001, "oz": 28.349523, "lb": 453.59237}
MILLILITERS = {
    "ml": 1.0, "l": 1000.0, "tsp": 4.928922, "tbsp": 14.786765, "fl oz": 29.573530,
    "cup": 236.588236, "pint": 473.176473, "quart": 946.352946, "gallon": 3785.411784,
    "pinch": 0.308, "dash": 0.616,
}

_ALIASES = {
    "g": "g gram grams gr",
    "kg": "kg kilogram kilograms kilo kilos",
    "mg": "mg milligram milligrams",
    "oz": "oz ounce ounces",
    "lb": "lb lbs pound pounds",
    "ml": "ml milliliter milliliters millilitre millilitres",
    "l": "l liter liters litre litres",
    "tsp": "tsp tsps teaspoon teaspoons",
    "tbsp": "tbsp tbsps tbs tablespoon tablespoons",
    "cup": "c cup cups",
    "pint": "pint pints pt",
    "quart": "quart quarts qt",
    "gallon": "gallon gallons gal",
    "pinch": "pinch pinches",
    "dash": "dash dashes",
}
_CANONICAL = {alias: unit for unit, aliases in _ALIASES.items() for alias in aliases.split()}
_CANONICAL |= dict.fromkeys(("fl oz", "fl. oz", "floz", "fluid ounce", "fluid ounces", "fluid_ounce"), "fl oz")


def canonical(unit: Optional[str]) -> Optional[str]:
    """The app's name for a unit of weight or volume, or None if it isn't one."""
    return _CANONICAL.get((unit or "").strip().lower().rstrip("."))


# Any food that's weighed comes in these, and any liquid in those
WEIGHTS = ("g", "oz", "lb", "kg")
VOLUMES = ("ml", "fl oz", "cup", "tbsp", "tsp", "l")


def weight_units(base_unit: str) -> list[tuple[str, float]]:
    """The units any food can be logged in, whatever its own measures."""
    if base_unit == "ml":
        return [(unit, MILLILITERS[unit]) for unit in VOLUMES]
    if base_unit == "serving":
        return [("serving", 1.0)]
    return [(unit, GRAMS[unit]) for unit in WEIGHTS]


def basic_units(base_unit: str) -> tuple[str, ...]:
    """Units that are only another way to say the base unit, so a food's own measures don't repeat them."""
    return {"ml": ("ml", "fl oz"), "serving": ("serving",)}.get(base_unit, ("g", "oz"))


def measure_in(label: str) -> Optional[str]:
    """The unit of volume a household measure starts with: "cup" for "cup, chopped" or "cup packed"."""
    if label.lower().startswith("fl oz"):
        return "fl oz"
    unit = canonical(re.split(r"[\s,(]", label)[0])
    return unit if unit in MILLILITERS else None


def _how(label: str, unit: str) -> str:
    """
    What a measure of volume says about the food: "chopped" in "cup, chopped",
    or "packed" in "cup packed". A note in brackets says nothing about it.
    """
    first = "fl oz" if unit == "fl oz" else re.split(r"[\s,(]", label, maxsplit=1)[0]
    rest = re.sub(r"\([^)]*\)", " ", label[len(first):])
    return " ".join(rest.replace(",", " ").split())


def converted_units(base_unit: str, measures: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """
    Cups and spoons worked out from a food's own measure of volume, with what
    one weighs: a tablespoon holds a sixteenth of a cup. "cup, chopped" gives
    "tbsp, chopped", because chopping changes how much fits in one. Fluid
    ounces and milliliters only come from a plain measure of something about
    as heavy as water, such as milk or oil, and not from granola. Liquids have
    every unit of volume already.
    """
    if base_unit == "ml":
        return []
    found: dict[str, tuple[str, float, set[str]]] = {}
    for label, grams in measures:
        unit = measure_in(label)
        if unit is None or not grams:
            continue
        how = _how(label, unit)
        if how not in found:
            found[how] = (unit, grams / MILLILITERS[unit], set())
        found[how][2].add(unit)
    converted = []
    for how, (_, per_ml, present) in found.items():
        poured = not how and 0.7 <= per_ml <= 1.4
        for unit in ("cup", "tbsp", "tsp") + (("fl oz", "ml") if poured else ()):
            if unit not in present:
                converted.append((f"{unit}, {how}" if how else unit, per_ml * MILLILITERS[unit]))
    return converted
