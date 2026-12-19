"""
The nutrients the app tracks, and how each food source names them.

Foods store their nutrients per 100 g (or 100 ml) as {key: amount}, in the
unit given here. A key that's missing means "no data", which isn't the same
as zero: totals report it, so a low total isn't mistaken for a low intake.
"""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Nutrient:
    key: str
    name: str
    unit: str
    group: str
    # USDA nutrient numbers, best first. Foundation Foods reports some
    # nutrients under newer numbers than SR Legacy does.
    usda: tuple[str, ...] = ()
    # Open Food Facts name. Its API v2 gives every weight in grams.
    off: Optional[str] = None
    # FDA Daily Value for adults, so a label's "15%" can be turned into an amount
    daily_value: Optional[float] = None
    # The nutrient this one is part of, for indenting
    parent: Optional[str] = None


GROUPS = [
    ("general", "General"),
    ("carbohydrates", "Carbohydrates"),
    ("fats", "Fats"),
    ("protein", "Protein and amino acids"),
    ("vitamins", "Vitamins"),
    ("minerals", "Minerals"),
]

NUTRIENTS: list[Nutrient] = [
    # 208 is measured or label energy. Foundation Foods often gives only the
    # calculated ones: 958 (food-specific factors), then 957 (general factors).
    Nutrient("energy", "Calories", "kcal", "general", ("208", "958", "957"), "energy-kcal", 2000),
    Nutrient("water", "Water", "g", "general", ("255",), "water"),
    Nutrient("caffeine", "Caffeine", "mg", "general", ("262",), "caffeine"),
    Nutrient("alcohol", "Alcohol", "g", "general", ("221",), "alcohol"),

    Nutrient("carbs", "Total carbohydrate", "g", "carbohydrates", ("205", "205.2"), "carbohydrates", 275),
    Nutrient("fiber", "Fiber", "g", "carbohydrates", ("291", "293"), "fiber", 28, "carbs"),
    Nutrient("starch", "Starch", "g", "carbohydrates", ("209",), "starch", None, "carbs"),
    Nutrient("sugars", "Sugars", "g", "carbohydrates", ("269", "269.3"), "sugars", None, "carbs"),
    Nutrient("added_sugars", "Added sugars", "g", "carbohydrates", ("539",), "added-sugars", 50, "sugars"),

    Nutrient("fat", "Total fat", "g", "fats", ("204", "298"), "fat", 78),
    Nutrient("saturated_fat", "Saturated fat", "g", "fats", ("606",), "saturated-fat", 20, "fat"),
    Nutrient("trans_fat", "Trans fat", "g", "fats", ("605",), "trans-fat", None, "fat"),
    Nutrient("monounsaturated_fat", "Monounsaturated fat", "g", "fats", ("645",), "monounsaturated-fat", None, "fat"),
    Nutrient("polyunsaturated_fat", "Polyunsaturated fat", "g", "fats", ("646",), "polyunsaturated-fat", None, "fat"),
    # Added up from individual fatty acids; see OMEGA_3 and OMEGA_6
    Nutrient("omega_3", "Omega-3", "g", "fats", (), "omega-3-fat", None, "polyunsaturated_fat"),
    # Its two kinds, because the recommended amount only counts the first. Fish oil comes in mg.
    Nutrient("ala", "ALA (plant omega-3)", "g", "fats", ("851", "619"), "alpha-linolenic-acid", None, "omega_3"),
    Nutrient("epa_dha", "EPA and DHA (fish omega-3)", "mg", "fats", (), None, None, "omega_3"),
    Nutrient("omega_6", "Omega-6", "g", "fats", (), "omega-6-fat", None, "polyunsaturated_fat"),
    Nutrient("cholesterol", "Cholesterol", "mg", "fats", ("601",), "cholesterol", 300),

    Nutrient("protein", "Protein", "g", "protein", ("203",), "proteins", 50),
    Nutrient("cystine", "Cystine", "g", "protein", ("507", "526"), None, None, "protein"),
    Nutrient("histidine", "Histidine", "g", "protein", ("512",), None, None, "protein"),
    Nutrient("isoleucine", "Isoleucine", "g", "protein", ("503",), None, None, "protein"),
    Nutrient("leucine", "Leucine", "g", "protein", ("504",), None, None, "protein"),
    Nutrient("lysine", "Lysine", "g", "protein", ("505",), None, None, "protein"),
    Nutrient("methionine", "Methionine", "g", "protein", ("506",), None, None, "protein"),
    Nutrient("phenylalanine", "Phenylalanine", "g", "protein", ("508",), None, None, "protein"),
    Nutrient("threonine", "Threonine", "g", "protein", ("502",), None, None, "protein"),
    Nutrient("tryptophan", "Tryptophan", "g", "protein", ("501",), None, None, "protein"),
    Nutrient("tyrosine", "Tyrosine", "g", "protein", ("509",), None, None, "protein"),
    Nutrient("valine", "Valine", "g", "protein", ("510",), None, None, "protein"),

    Nutrient("vitamin_a", "Vitamin A", "µg", "vitamins", ("320",), "vitamin-a", 900),
    Nutrient("thiamin", "Thiamin (B1)", "mg", "vitamins", ("404",), "vitamin-b1", 1.2),
    Nutrient("riboflavin", "Riboflavin (B2)", "mg", "vitamins", ("405",), "vitamin-b2", 1.3),
    Nutrient("niacin", "Niacin (B3)", "mg", "vitamins", ("406",), "vitamin-pp", 16),
    Nutrient("pantothenic_acid", "Pantothenic acid (B5)", "mg", "vitamins", ("410",), "pantothenic-acid", 5),
    Nutrient("vitamin_b6", "Vitamin B6", "mg", "vitamins", ("415",), "vitamin-b6", 1.7),
    Nutrient("biotin", "Biotin (B7)", "µg", "vitamins", ("416",), "biotin", 30),
    # Dietary folate equivalents, which is what the recommended amount is in.
    # 417 is total folate, the same thing for foods without added folic acid.
    Nutrient("folate", "Folate (B9)", "µg", "vitamins", ("435", "417"), "vitamin-b9", 400),
    Nutrient("vitamin_b12", "Vitamin B12", "µg", "vitamins", ("418",), "vitamin-b12", 2.4),
    Nutrient("choline", "Choline", "mg", "vitamins", ("421",), "choline", 550),
    Nutrient("vitamin_c", "Vitamin C", "mg", "vitamins", ("401",), "vitamin-c", 90),
    Nutrient("vitamin_d", "Vitamin D", "µg", "vitamins", ("328",), "vitamin-d", 20),
    Nutrient("vitamin_e", "Vitamin E", "mg", "vitamins", ("323",), "vitamin-e", 15),
    Nutrient("vitamin_k", "Vitamin K", "µg", "vitamins", ("430",), "vitamin-k", 120),

    Nutrient("calcium", "Calcium", "mg", "minerals", ("301",), "calcium", 1300),
    Nutrient("chromium", "Chromium", "µg", "minerals", ("310",), "chromium", 35),
    Nutrient("copper", "Copper", "mg", "minerals", ("312",), "copper", 0.9),
    Nutrient("iodine", "Iodine", "µg", "minerals", ("314",), "iodine", 150),
    Nutrient("iron", "Iron", "mg", "minerals", ("303",), "iron", 18),
    Nutrient("magnesium", "Magnesium", "mg", "minerals", ("304",), "magnesium", 420),
    Nutrient("manganese", "Manganese", "mg", "minerals", ("315",), "manganese", 2.3),
    Nutrient("molybdenum", "Molybdenum", "µg", "minerals", ("316",), "molybdenum", 45),
    Nutrient("phosphorus", "Phosphorus", "mg", "minerals", ("305",), "phosphorus", 1250),
    Nutrient("potassium", "Potassium", "mg", "minerals", ("306",), "potassium", 4700),
    Nutrient("selenium", "Selenium", "µg", "minerals", ("317",), "selenium", 55),
    Nutrient("sodium", "Sodium", "mg", "minerals", ("307",), "sodium", 2300),
    Nutrient("zinc", "Zinc", "mg", "minerals", ("309",), "zinc", 11),
]

BY_KEY: dict[str, Nutrient] = {n.key: n for n in NUTRIENTS}

# Fatty acids that add up to each total, as USDA numbers. Where a food has a
# specific form (such as 851, the plant omega-3 ALA), it's used instead of the
# broader measurement that may include others (619, every 18:3 fat).
OMEGA_3: tuple[tuple[str, ...], ...] = (
    ("851", "619"),  # ALA
    ("629",),        # EPA
    ("631",),        # DPA
    ("621",),        # DHA
    ("627",),        # stearidonic acid
    ("852",),        # 20:3 n-3
)
OMEGA_6: tuple[tuple[str, ...], ...] = (
    ("675", "618"),  # linoleic acid
    ("855", "620"),  # arachidonic acid
    ("685",),        # GLA
    ("672",),        # 20:2 n-6
    ("853",),        # 20:3 n-6
)
EPA_AND_DHA = ("629", "621")

GRAMS_PER_UNIT = {"g": 1.0, "mg": 1e-3, "µg": 1e-6}


def convert_mass(amount: float, from_unit: str, to_unit: str) -> float:
    """Convert between g, mg, and µg."""
    if from_unit == to_unit:
        return amount
    return amount * GRAMS_PER_UNIT[from_unit] / GRAMS_PER_UNIT[to_unit]


def scale(nutrients: dict[str, float], factor: float) -> dict[str, float]:
    """The same nutrients for a different amount of food."""
    return {key: amount * factor for key, amount in nutrients.items()}


def clean(nutrients: dict[str, float]) -> dict[str, float]:
    """Drop unknown keys and impossible amounts, and round away float noise."""
    result = {}
    for key, amount in nutrients.items():
        if key not in BY_KEY or amount is None:
            continue
        amount = float(amount)
        if amount != amount or amount < 0 or amount == float("inf"):
            continue
        result[key] = float(f"{amount:.5g}")
    return result
