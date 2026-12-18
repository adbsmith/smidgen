"""Units of weight and volume, as people and recipes write them."""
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
_CANONICAL |= {"fl oz": "fl oz", "fluid ounce": "fl oz", "fluid ounces": "fl oz", "fluid_ounce": "fl oz", "floz": "fl oz"}


def canonical(unit: Optional[str]) -> Optional[str]:
    """The app's name for a unit of weight or volume, or None if it isn't one."""
    return _CANONICAL.get((unit or "").strip().lower().rstrip("."))


def weight_units(base_unit: str) -> list[tuple[str, float]]:
    """The units any food can be logged in, whatever its servings."""
    if base_unit == "ml":
        return [("ml", 1.0), ("fl oz", MILLILITERS["fl oz"])]
    if base_unit == "serving":
        return [("serving", 1.0)]
    return [("g", 1.0), ("oz", GRAMS["oz"])]
