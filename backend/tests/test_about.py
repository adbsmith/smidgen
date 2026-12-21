"""
The few sentences that a nutrient's panel says about it.
"""
import re
from datetime import date

import pytest

from app.about import ABOUT, FACT_SHEETS, fact_sheet
from app.nutrients import BY_KEY, NUTRIENTS
from app.targets import Profile, calculate_targets, daily_value_targets


def test_every_nutrient_has_one():
    assert list(ABOUT) == [n.key for n in NUTRIENTS], "the same order makes them easy to find"
    assert set(FACT_SHEETS) <= set(BY_KEY)


@pytest.mark.parametrize("key", ABOUT)
def test_it_is_a_few_plain_sentences(key):
    text = ABOUT[key]
    assert 100 <= len(text) <= 400
    assert re.fullmatch(r"[A-Z].*[.”]", text)
    assert not re.search(r"[\'\"]", text), "the app's pages have curly quotes and apostrophes"
    assert not re.search(r"\s\s|—", text)


# These say why there's no recommended amount, which has to stay true
WITHOUT_TARGET = ("caffeine", "sugars", "monounsaturated_fat", "cystine", "methionine", "phenylalanine", "tyrosine")


@pytest.mark.parametrize("profile", [
    None,
    Profile(sex="male", birth_date=date(1990, 5, 1), height_cm=178, weight_kg=80),
    Profile(sex="female", birth_date=date(1960, 5, 1), height_cm=165, weight_kg=60),
    Profile(sex="female", birth_date=date(1995, 5, 1), height_cm=165, weight_kg=60, life_stage="pregnant"),
])
def test_what_they_say_about_targets_stays_true(profile):
    targets = calculate_targets(profile, date(2026, 12, 21)) if profile else daily_value_targets()
    for key in WITHOUT_TARGET:
        assert key not in targets or (targets[key].target, targets[key].limit) == (None, None), key


def test_the_list_of_nutrients_has_them(anonymous):
    listed = {n["key"]: n for n in anonymous.get("/api/nutrients").json()["nutrients"]}
    assert listed["vitamin_d"]["about"] == ABOUT["vitamin_d"]
    assert listed["vitamin_d"]["fact_sheet"] == "https://ods.od.nih.gov/factsheets/VitaminD-Consumer/"
    assert listed["epa_dha"]["fact_sheet"] == fact_sheet("omega_3")
    assert listed["protein"]["fact_sheet"] is None
