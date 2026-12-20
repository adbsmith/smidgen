"""
Works out daily targets and upper limits from someone's profile.

Vitamins, minerals, fiber, water, and omega fats use the Dietary Reference
Intakes for the United States and Canada: the Recommended Dietary Allowance
(RDA) where there is one, otherwise the Adequate Intake (AI). Source: National
Academies, "Dietary Reference Intakes for Sodium and Potassium" (2019),
appendix J, https://nap.nationalacademies.org/read/25353/chapter/28

Protein, carbohydrate, and fat make up the calories between them, so too much
of one is too little of another. They have a range.

Anyone who hasn't filled in a profile gets the FDA's Daily Values instead,
the same generic numbers food labels use.
"""
from dataclasses import dataclass
from datetime import date
from typing import Optional

from .nutrients import BY_KEY, NUTRIENTS

MIN_AGE = 14
ADULT_AGE = 19

# One column per life-stage group. Males and females: 14-18, 19-30, 31-50,
# 51-70, 71 and over. Pregnant and breastfeeding: 19-30, 31-50.
_COLUMNS = (
    "m14", "m19", "m31", "m51", "m71",
    "f14", "f19", "f31", "f51", "f71",
    "p19", "p31", "b19", "b31",
)

# fmt: off
_RECOMMENDED: dict[str, tuple[str, tuple[float, ...]]] = {
    # nutrient: (kind, one amount per column, in the nutrient's unit)
    "water":            ("ai",  (3300, 3700, 3700, 3700, 3700,  2300, 2700, 2700, 2700, 2700,  3000, 3000,  3800, 3800)),
    "fiber":            ("ai",  (38, 38, 38, 30, 30,            26, 25, 25, 21, 21,            28, 28,      29, 29)),
    "ala":              ("ai",  (1.6, 1.6, 1.6, 1.6, 1.6,       1.1, 1.1, 1.1, 1.1, 1.1,       1.4, 1.4,    1.3, 1.3)),
    "omega_6":          ("ai",  (16, 17, 17, 14, 14,            11, 12, 12, 11, 11,            13, 13,      13, 13)),

    "vitamin_a":        ("rda", (900, 900, 900, 900, 900,       700, 700, 700, 700, 700,       770, 770,    1300, 1300)),
    "thiamin":          ("rda", (1.2, 1.2, 1.2, 1.2, 1.2,       1.0, 1.1, 1.1, 1.1, 1.1,       1.4, 1.4,    1.4, 1.4)),
    "riboflavin":       ("rda", (1.3, 1.3, 1.3, 1.3, 1.3,       1.0, 1.1, 1.1, 1.1, 1.1,       1.4, 1.4,    1.6, 1.6)),
    "niacin":           ("rda", (16, 16, 16, 16, 16,            14, 14, 14, 14, 14,            18, 18,      17, 17)),
    "pantothenic_acid": ("ai",  (5, 5, 5, 5, 5,                 5, 5, 5, 5, 5,                 6, 6,        7, 7)),
    "vitamin_b6":       ("rda", (1.3, 1.3, 1.3, 1.7, 1.7,       1.2, 1.3, 1.3, 1.5, 1.5,       1.9, 1.9,    2.0, 2.0)),
    "biotin":           ("ai",  (25, 30, 30, 30, 30,            25, 30, 30, 30, 30,            30, 30,      35, 35)),
    "folate":           ("rda", (400, 400, 400, 400, 400,       400, 400, 400, 400, 400,       600, 600,    500, 500)),
    "vitamin_b12":      ("rda", (2.4, 2.4, 2.4, 2.4, 2.4,       2.4, 2.4, 2.4, 2.4, 2.4,       2.6, 2.6,    2.8, 2.8)),
    "choline":          ("ai",  (550, 550, 550, 550, 550,       400, 425, 425, 425, 425,       450, 450,    550, 550)),
    "vitamin_c":        ("rda", (75, 90, 90, 90, 90,            65, 75, 75, 75, 75,            85, 85,      120, 120)),
    "vitamin_d":        ("rda", (15, 15, 15, 15, 20,            15, 15, 15, 15, 20,            15, 15,      15, 15)),
    "vitamin_e":        ("rda", (15, 15, 15, 15, 15,            15, 15, 15, 15, 15,            15, 15,      19, 19)),
    "vitamin_k":        ("ai",  (75, 120, 120, 120, 120,        75, 90, 90, 90, 90,            90, 90,      90, 90)),

    "calcium":          ("rda", (1300, 1000, 1000, 1000, 1200,  1300, 1000, 1000, 1200, 1200,  1000, 1000,  1000, 1000)),
    "chromium":         ("ai",  (35, 35, 35, 30, 30,            24, 25, 25, 20, 20,            30, 30,      45, 45)),
    "copper":           ("rda", (0.89, 0.9, 0.9, 0.9, 0.9,      0.89, 0.9, 0.9, 0.9, 0.9,      1.0, 1.0,    1.3, 1.3)),
    "iodine":           ("rda", (150, 150, 150, 150, 150,       150, 150, 150, 150, 150,       220, 220,    290, 290)),
    "iron":             ("rda", (11, 8, 8, 8, 8,                15, 18, 18, 8, 8,              27, 27,      9, 9)),
    "magnesium":        ("rda", (410, 400, 420, 420, 420,       360, 310, 320, 320, 320,       350, 360,    310, 320)),
    "manganese":        ("ai",  (2.2, 2.3, 2.3, 2.3, 2.3,       1.6, 1.8, 1.8, 1.8, 1.8,       2.0, 2.0,    2.6, 2.6)),
    "molybdenum":       ("rda", (43, 45, 45, 45, 45,            43, 45, 45, 45, 45,            50, 50,      50, 50)),
    "phosphorus":       ("rda", (1250, 700, 700, 700, 700,      1250, 700, 700, 700, 700,      700, 700,    700, 700)),
    "potassium":        ("ai",  (3000, 3400, 3400, 3400, 3400,  2300, 2600, 2600, 2600, 2600,  2900, 2900,  2800, 2800)),
    "selenium":         ("rda", (55, 55, 55, 55, 55,            55, 55, 55, 55, 55,            60, 60,      70, 70)),
    "zinc":             ("rda", (11, 11, 11, 11, 11,            9, 8, 8, 8, 8,                 11, 11,      12, 12)),
}

# Tolerable Upper Intake Levels that count everything you eat. Sodium's is the
# Chronic Disease Risk Reduction intake. Vitamin A's is in _NOTES instead: it
# doesn't count the kind in plants, which the app can't tell apart.
_UPPER: dict[str, tuple[float, ...]] = {
    "vitamin_b6":       (80, 100, 100, 100, 100,                80, 100, 100, 100, 100,        100, 100,    100, 100),
    "choline":          (3000, 3500, 3500, 3500, 3500,          3000, 3500, 3500, 3500, 3500,  3500, 3500,  3500, 3500),
    "vitamin_c":        (1800, 2000, 2000, 2000, 2000,          1800, 2000, 2000, 2000, 2000,  2000, 2000,  2000, 2000),
    "vitamin_d":        (100, 100, 100, 100, 100,               100, 100, 100, 100, 100,       100, 100,    100, 100),
    "calcium":          (3000, 2500, 2500, 2000, 2000,          3000, 2500, 2500, 2000, 2000,  2500, 2500,  2500, 2500),
    "copper":           (8, 10, 10, 10, 10,                     8, 10, 10, 10, 10,             10, 10,      10, 10),
    "iodine":           (900, 1100, 1100, 1100, 1100,           900, 1100, 1100, 1100, 1100,   1100, 1100,  1100, 1100),
    "iron":             (45, 45, 45, 45, 45,                    45, 45, 45, 45, 45,            45, 45,      45, 45),
    "manganese":        (9, 11, 11, 11, 11,                     9, 11, 11, 11, 11,             11, 11,      11, 11),
    "molybdenum":       (1700, 2000, 2000, 2000, 2000,          1700, 2000, 2000, 2000, 2000,  2000, 2000,  2000, 2000),
    "phosphorus":       (4000, 4000, 4000, 4000, 3000,          4000, 4000, 4000, 4000, 3000,  3500, 3500,  4000, 4000),
    "selenium":         (400, 400, 400, 400, 400,               400, 400, 400, 400, 400,       400, 400,    400, 400),
    "sodium":           (2300, 2300, 2300, 2300, 2300,          2300, 2300, 2300, 2300, 2300,  2300, 2300,  2300, 2300),
    "zinc":             (34, 40, 40, 40, 40,                    34, 40, 40, 40, 40,            40, 40,      40, 40),
}

# Upper levels that don't count what's naturally in food. Some count fortified
# foods as well, but nothing says how much of a food's vitamins was added.
# Folate's is for folic acid, 1,000 µg of which are 1,700 µg the way labels
# and the app count folate.
_UPPER_SUPPLEMENTS: dict[str, tuple[float, ...]] = {
    "vitamin_e":        (800, 1000, 1000, 1000, 1000,           800, 1000, 1000, 1000, 1000,  1000, 1000,  1000, 1000),
    "niacin":           (30, 35, 35, 35, 35,                    30, 35, 35, 35, 35,            35, 35,      35, 35),
    "folate":           (1360, 1700, 1700, 1700, 1700,          1360, 1700, 1700, 1700, 1700,  1700, 1700,  1700, 1700),
    "magnesium":        (350, 350, 350, 350, 350,               350, 350, 350, 350, 350,       350, 350,    350, 350),
}

# fmt: on

# Essential amino acids for adults, in mg per kg of body weight per day. From
# "Dietary Reference Intakes for Energy, Carbohydrate, Fiber, Fat, Fatty Acids,
# Cholesterol, Protein, and Amino Acids" (2005). Needs are higher for
# teenagers and during pregnancy and breastfeeding, so they get no target.
_AMINO_ACIDS = {
    "histidine": 14, "isoleucine": 19, "leucine": 42, "lysine": 38, "threonine": 20, "tryptophan": 5, "valine": 24,
}

_NOTES = {
    "vitamin_a": "The upper limit (3,000 µg) only counts vitamin A from animal foods and supplements, "
                 "so it isn't shown here.",
    "vitamin_e": "The limit doesn't count what's naturally in food.",
    "niacin": "The limit doesn't count what's naturally in food.",
    "folate": "The limit is for folic acid, the kind that's added to supplements and fortified foods.",
    "magnesium": "The limit doesn't count what's in food, but medicines such as antacids and laxatives do count.",
    "water": "This counts all water, including the water in food.",
    "omega_3": "This adds up every kind. The recommended amount only counts ALA, the kind in plants.",
    "epa_dha": "These are in fish and other seafood. The body makes some from ALA, but only very small amounts.",
    "omega_6": "The target is for linoleic acid, the main omega-6 fat.",
    "saturated_fat": "The limit is 10% of your calories.",
    "added_sugars": "The limit is 10% of your calories.",
    "sodium": "Above this level, cutting back lowers the risk of heart disease. There's no target to reach, "
              "because nearly everyone gets more than the adequate intake of 1,500 mg.",
}

ACTIVITY_FACTORS = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "very": 1.725,
}

# Goal: kg of body weight per week. A kilogram is about 7,700 kcal.
GOALS = {
    "lose_faster": -0.5,
    "lose": -0.25,
    "maintain": 0.0,
    "gain": 0.25,
    "gain_faster": 0.5,
}
KCAL_PER_KG = 7700

# Calculated targets never go below these. Eating less than this is only for
# people under medical supervision.
MIN_CALORIES = {"male": 1500, "female": 1200}

DEFAULT_MACROS = {"protein": 20, "carbs": 50, "fat": 30}
KCAL_PER_GRAM = {"protein": 4, "carbs": 4, "fat": 9}

# The share of the calories that should come from each, in percent: the
# Acceptable Macronutrient Distribution Ranges, from the same report as the
# amino acids. Teenagers need a little more fat.
_RANGES = {"protein": (10, 35), "carbs": (45, 65), "fat": (20, 35)}
_RANGES_FOR_TEENAGERS = {"protein": (10, 30), "carbs": (45, 65), "fat": (25, 35)}
# With a split of their own, how many points more or less of each is still what someone wanted
LEEWAY = 5


@dataclass
class Profile:
    """What the calculations need to know about someone."""
    sex: Optional[str] = None            # "male" or "female"
    birth_date: Optional[date] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    activity: str = "light"
    goal: str = "maintain"
    life_stage: str = "none"             # "none", "pregnant", or "breastfeeding"
    macros: Optional[dict[str, float]] = None
    # Start from a sedentary day and add the active calories the phone reports
    use_phone_activity: bool = False

    @property
    def is_complete(self) -> bool:
        return bool(self.sex and self.birth_date and self.height_cm and self.weight_kg)


@dataclass
class Target:
    nutrient: str
    target: Optional[float] = None       # have at least this
    limit: Optional[float] = None        # and at most this
    supplement_limit: Optional[float] = None  # stay under this with supplements alone
    basis: str = "none"                  # rda, ai, calories, weight, guideline, daily_value, custom
    note: Optional[str] = None


@dataclass
class EnergyEstimate:
    calories: int
    bmr: int
    maintenance: int
    goal_adjustment: int
    # Why the goal wasn't applied in full: "minimum", "underweight", "age", or "life_stage"
    adjusted_for: Optional[str] = None


def age_on(birth_date: date, day: date) -> int:
    return day.year - birth_date.year - ((day.month, day.day) < (birth_date.month, birth_date.day))


def bmi(weight_kg: float, height_cm: float) -> float:
    return weight_kg / (height_cm / 100) ** 2


def column_for(profile: Profile, day: date) -> str:
    """The life-stage group someone's recommended amounts come from."""
    age = age_on(profile.birth_date, day)
    if profile.life_stage in ("pregnant", "breastfeeding") and profile.sex == "female":
        return ("p" if profile.life_stage == "pregnant" else "b") + ("19" if age <= 30 else "31")
    prefix = "m" if profile.sex == "male" else "f"
    for lower in (71, 51, 31, 19):
        if age >= lower:
            return f"{prefix}{lower}"
    return f"{prefix}14"


def estimate_energy(profile: Profile, day: date, active_kcal: Optional[float] = None) -> EnergyEstimate:
    """Daily calories from the Mifflin-St Jeor equation, activity, and goal."""
    age = age_on(profile.birth_date, day)
    bmr = 10 * profile.weight_kg + 6.25 * profile.height_cm - 5 * age + (5 if profile.sex == "male" else -161)

    if profile.use_phone_activity:
        # Activity comes from the phone, so counting an activity level as well
        # would count the same exercise twice
        maintenance = bmr * ACTIVITY_FACTORS["sedentary"] + (active_kcal or 0)
    else:
        maintenance = bmr * ACTIVITY_FACTORS.get(profile.activity, ACTIVITY_FACTORS["light"])

    change = GOALS.get(profile.goal, 0.0) * KCAL_PER_KG / 7
    adjusted_for = None
    if change < 0:
        if age < ADULT_AGE:
            change, adjusted_for = 0, "age"
        elif profile.life_stage != "none":
            change, adjusted_for = 0, "life_stage"
        elif bmi(profile.weight_kg, profile.height_cm) < 18.5:
            change, adjusted_for = 0, "underweight"

    calories = maintenance + change
    minimum = MIN_CALORIES[profile.sex]
    if calories < minimum:
        calories = minimum
        adjusted_for = adjusted_for or "minimum"

    return EnergyEstimate(
        calories=round(calories / 10) * 10,
        bmr=round(bmr),
        maintenance=round(maintenance),
        goal_adjustment=round(change),
        adjusted_for=adjusted_for,
    )


def macro_range(key: str, macros: dict[str, float], teenager: bool = False) -> tuple[float, float, str]:
    """From how much to how much of the calories should come from this, in percent, and why."""
    share = macros[key]
    low, high = (_RANGES_FOR_TEENAGERS if teenager else _RANGES)[key]
    if key == "protein":
        # More than planned is fine, up to what's recommended
        most = max(high, share + LEEWAY)
        why = f", beginning with the share in your profile. The recommended range is {low}% to {high}%."
        return share, most, f"This is {share:g}% to {most:g}% of your calories{why}"
    if macros == DEFAULT_MACROS:
        return low, high, f"This is {low}% to {high}% of your calories, which is the recommended range."
    least, most = max(share - LEEWAY, 0), share + LEEWAY
    reach = f"{least:g}% to {most:g}%" if least else f"up to {most:g}%"
    return least, most, f"This is {reach} of your calories, around the {share:g}% in your profile."


def _macro_targets(calories: float, macros: dict[str, float], teenager: bool = False) -> list[Target]:
    def grams(key: str, percent: float) -> Optional[float]:
        return round(calories * percent / 100 / KCAL_PER_GRAM[key]) or None

    targets = []
    for key in DEFAULT_MACROS:
        low, high, why = macro_range(key, macros, teenager)
        targets.append(Target(key, target=grams(key, low), limit=grams(key, high), basis="calories", note=why))
    return targets


def _limits_from_calories(calories: float) -> list[Target]:
    return [
        Target("saturated_fat", limit=round(calories * 0.10 / 9), basis="guideline"),
        Target("added_sugars", limit=round(calories * 0.10 / 4), basis="guideline"),
    ]


def daily_value_targets(calories: float = 2000) -> dict[str, Target]:
    """Generic targets for someone without a profile."""
    limits = {"sodium": 2300, "cholesterol": 300}
    targets = {"energy": Target("energy", target=calories, basis="daily_value")}
    for n in NUTRIENTS:
        if n.key in limits:
            targets[n.key] = Target(n.key, limit=limits[n.key], basis="daily_value")
        elif n.daily_value and n.key not in ("energy", "saturated_fat", "added_sugars"):
            targets[n.key] = Target(n.key, target=n.daily_value, basis="daily_value")
    for t in _macro_targets(calories, DEFAULT_MACROS) + _limits_from_calories(calories):
        targets[t.nutrient] = t
    return targets


def calculate_targets(
    profile: Profile,
    day: date,
    active_kcal: Optional[float] = None,
    overrides: Optional[dict[str, tuple[Optional[float], Optional[float]]]] = None,
) -> dict[str, Target]:
    """
    Every nutrient's target and limit for one day.

    `overrides` holds the amounts someone set by hand, as {nutrient: (target, limit)}.
    A calorie target set by hand also sets the macros, which are shares of it.
    """
    overrides = overrides or {}
    custom_calories = overrides.get("energy", (None, None))[0]

    if not profile.is_complete or age_on(profile.birth_date, day) < MIN_AGE:
        targets = daily_value_targets(custom_calories or 2000)
    else:
        calories = custom_calories or estimate_energy(profile, day, active_kcal).calories
        if custom_calories and profile.use_phone_activity:
            calories += active_kcal or 0
        column = column_for(profile, day)
        index = _COLUMNS.index(column)

        targets = {"energy": Target("energy", target=calories, basis="calories")}
        macros = _macro_targets(calories, profile.macros or DEFAULT_MACROS, teenager=column.endswith("14"))
        for t in macros + _limits_from_calories(calories):
            targets[t.nutrient] = t
        for key, (basis, amounts) in _RECOMMENDED.items():
            upper, from_supplements = _UPPER.get(key), _UPPER_SUPPLEMENTS.get(key)
            targets[key] = Target(
                key, target=amounts[index], limit=upper[index] if upper else None,
                supplement_limit=from_supplements[index] if from_supplements else None, basis=basis,
            )
        targets["sodium"] = Target("sodium", limit=_UPPER["sodium"][index], basis="guideline")
        if column[0] in "mf" and not column.endswith("14"):
            for key, mg_per_kg in _AMINO_ACIDS.items():
                targets[key] = Target(key, target=round(mg_per_kg * profile.weight_kg / 1000, 2), basis="weight")

    for key, (target, limit) in overrides.items():
        if key not in BY_KEY:
            continue
        if key == "energy":
            # Already used above, where active calories were added to it
            targets["energy"].basis = "custom"
            targets["energy"].limit = limit
            continue
        targets[key] = Target(key, target=target, limit=limit, basis="custom")

    for n in NUTRIENTS:
        t = targets.setdefault(n.key, Target(n.key))
        if t.basis not in ("custom", "daily_value"):
            t.note = t.note or _NOTES.get(n.key)
    return targets
