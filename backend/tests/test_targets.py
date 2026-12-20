"""
The recommended amounts, checked against the published tables.

Source: National Academies, "Dietary Reference Intakes for Sodium and
Potassium" (2019), appendix J.
"""
from datetime import date

import pytest

from app.targets import Profile, calculate_targets, column_for, estimate_energy

TODAY = date(2026, 12, 18)


def profile(**changes) -> Profile:
    values = {"sex": "male", "birth_date": date(1990, 5, 1), "height_cm": 178, "weight_kg": 80}
    return Profile(**(values | changes))


def born(age: int) -> date:
    return date(TODAY.year - age, 1, 1)


@pytest.mark.parametrize("sex, age, stage, expected", [
    # nutrient: (target, limit)
    ("male", 25, "none", {
        "vitamin_a": (900, None), "vitamin_c": (90, 2000), "vitamin_d": (15, 100), "vitamin_k": (120, None),
        "calcium": (1000, 2500), "iron": (8, 45), "magnesium": (400, None), "potassium": (3400, None),
        "sodium": (None, 2300), "zinc": (11, 40), "fiber": (38, None), "ala": (1.6, None),
        "omega_3": (None, None), "epa_dha": (None, None), "water": (3700, None),
    }),
    ("male", 75, "none", {
        "vitamin_d": (20, 100), "vitamin_b6": (1.7, 100), "calcium": (1200, 2000), "magnesium": (420, None),
        "chromium": (30, None), "phosphorus": (700, 3000), "fiber": (30, None),
    }),
    ("female", 35, "none", {
        "vitamin_a": (700, None), "vitamin_c": (75, 2000), "iron": (18, 45), "magnesium": (320, None),
        "choline": (425, 3500), "potassium": (2600, None), "fiber": (25, None), "folate": (400, None),
        "thiamin": (1.1, None), "niacin": (14, None), "manganese": (1.8, 11),
    }),
    ("female", 60, "none", {"iron": (8, 45), "calcium": (1200, 2000), "vitamin_b6": (1.5, 100), "fiber": (21, None)}),
    ("female", 16, "none", {"calcium": (1300, 3000), "iron": (15, 45), "zinc": (9, 34), "copper": (0.89, 8)}),
    ("female", 28, "pregnant", {
        "folate": (600, None), "iron": (27, 45), "iodine": (220, 1100), "vitamin_a": (770, None),
        "choline": (450, 3500), "phosphorus": (700, 3500), "magnesium": (350, None),
    }),
    ("female", 33, "breastfeeding", {
        "vitamin_a": (1300, None), "vitamin_c": (120, 2000), "iron": (9, 45), "iodine": (290, 1100),
        "zinc": (12, 40), "magnesium": (320, None), "selenium": (70, 400), "water": (3800, None),
    }),
])
def test_recommended_amounts(sex, age, stage, expected):
    targets = calculate_targets(profile(sex=sex, birth_date=born(age), life_stage=stage), TODAY)
    assert {key: (targets[key].target, targets[key].limit) for key in expected} == expected


@pytest.mark.parametrize("age, column", [(14, "m14"), (18, "m14"), (19, "m19"), (30, "m19"), (31, "m31"), (51, "m51"),
                                         (70, "m51"), (71, "m71")])
def test_age_groups_change_on_the_right_birthday(age, column):
    assert column_for(profile(birth_date=born(age)), TODAY) == column


def test_energy_follows_mifflin_st_jeor():
    # 10 x 80 kg + 6.25 x 178 cm - 5 x 36 years + 5 = 1,737.5
    energy = estimate_energy(profile(activity="sedentary"), TODAY)
    assert energy.bmr == 1738
    assert energy.maintenance == 2085   # x 1.2
    assert energy.calories == 2080      # to the nearest 10
    # The same for a woman is 166 less
    assert estimate_energy(profile(sex="female"), TODAY).bmr == 1738 - 166


def test_losing_half_a_kilo_a_week_is_550_calories_a_day():
    energy = estimate_energy(profile(goal="lose_faster"), TODAY)
    assert energy.goal_adjustment == -550
    assert energy.adjusted_for is None


@pytest.mark.parametrize("changes, reason", [
    ({"sex": "female", "height_cm": 155, "weight_kg": 50, "activity": "sedentary"}, "minimum"),
    ({"height_cm": 185, "weight_kg": 60}, "underweight"),
    ({"birth_date": born(17)}, "age"),
    ({"sex": "female", "life_stage": "breastfeeding"}, "life_stage"),
])
def test_weight_loss_targets_have_safe_limits(changes, reason):
    energy = estimate_energy(profile(goal="lose_faster", **changes), TODAY)
    assert energy.adjusted_for == reason
    assert energy.calories >= (1500 if changes.get("sex") != "female" else 1200)
    if reason != "minimum":
        assert energy.goal_adjustment == 0


# The ranges are in the same report, "Macronutrients and Healthful Diets"
@pytest.mark.parametrize("split, age, expected", [
    # The share of the calories, in percent: (from, to)
    (None, 35, {"protein": (20, 35), "carbs": (45, 65), "fat": (20, 35)}),
    (None, 16, {"protein": (20, 30), "carbs": (45, 65), "fat": (25, 35)}),
    # Around someone's own split. Protein can go up to what's recommended, and beyond it with a share above that.
    ((30, 40, 30), 35, {"protein": (30, 35), "carbs": (35, 45), "fat": (25, 35)}),
    ((40, 30, 30), 35, {"protein": (40, 45), "carbs": (25, 35), "fat": (25, 35)}),
    ((25, 5, 70), 35, {"protein": (25, 35), "carbs": (None, 10), "fat": (65, 75)}),
])
def test_macros_have_a_range(split, age, expected):
    macros = dict(zip(("protein", "carbs", "fat"), split, strict=True)) if split else None
    targets = calculate_targets(profile(macros=macros, birth_date=born(age)), TODAY)
    calories = targets["energy"].target
    for key, (low, high) in expected.items():
        kcal = 9 if key == "fat" else 4
        assert targets[key].target == (round(calories * low / 100 / kcal) if low else None), key
        assert targets[key].limit == round(calories * high / 100 / kcal), key
        assert f"{high}% of your calories" in targets[key].note
    assert ("recommended range" in targets["fat"].note) == (split is None)
    assert targets["saturated_fat"].limit == round(calories * 0.10 / 9)


def test_amino_acids_follow_body_weight():
    # 42 mg of leucine per kg
    assert calculate_targets(profile(weight_kg=100), TODAY)["leucine"].target == 4.2
    # Teenagers need more than that, and these are only the adult amounts
    assert calculate_targets(profile(birth_date=born(16)), TODAY)["leucine"].target is None


def test_phone_activity_replaces_the_activity_level():
    person = profile(activity="very", use_phone_activity=True)
    resting = estimate_energy(person, TODAY, 0)
    assert resting.maintenance == 2085, "an activity level as well would count exercise twice"
    assert estimate_energy(person, TODAY, 400).maintenance == 2485


def test_amounts_set_by_hand_win():
    targets = calculate_targets(profile(), TODAY, overrides={
        "energy": (2000, None), "iron": (12, None), "sodium": (None, 2000),
    })
    assert targets["energy"].target == 2000
    assert targets["energy"].basis == "custom"
    assert (targets["protein"].target, targets["protein"].limit) == (100, 175), "macros follow the calories"
    assert (targets["iron"].target, targets["iron"].limit) == (12, None)
    assert (targets["sodium"].target, targets["sodium"].limit) == (None, 2000)


def test_calories_set_by_hand_still_grow_with_phone_activity():
    targets = calculate_targets(profile(use_phone_activity=True), TODAY, 300, {"energy": (2000, None)})
    assert targets["energy"].target == 2300


def test_without_a_profile_targets_are_the_fda_daily_values():
    targets = calculate_targets(Profile(), TODAY)
    assert targets["energy"].target == 2000
    assert targets["calcium"].target == 1300
    assert targets["vitamin_d"].target == 20
    assert targets["sodium"].limit == 2300
    assert targets["iron"].basis == "daily_value"


@pytest.mark.parametrize("age, expected", [
    (35, {"magnesium": 350, "niacin": 35, "folate": 1700, "vitamin_e": 1000}),
    (16, {"magnesium": 350, "niacin": 30, "folate": 1360, "vitamin_e": 800}),
])
def test_limits_that_only_count_supplements(age, expected):
    targets = calculate_targets(profile(birth_date=born(age)), TODAY)
    assert {key: t.supplement_limit for key, t in targets.items() if t.supplement_limit} == expected
    for key in expected:
        assert targets[key].limit is None
        assert "The limit" in targets[key].note
    # This one counts food as well, but not all of it, and nothing says how much
    assert targets["vitamin_a"].limit is None and "isn't shown here" in targets["vitamin_a"].note


def test_a_limit_set_by_hand_takes_the_place_of_the_one_for_supplements():
    target = calculate_targets(profile(), TODAY, overrides={"magnesium": (420, None)})["magnesium"]
    assert (target.target, target.limit, target.supplement_limit) == (420, None, None)
