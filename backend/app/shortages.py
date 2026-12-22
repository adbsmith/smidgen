"""
What someone is short on, and which foods would help.

This compares their average over the last two weeks with their targets. Many
foods have no data for a nutrient, above all scanned ones, whose labels only
have to list a few. A low average may just come from that, so each one also says
how much of what they ate has data for it, and counts as unclear if that's too
little to tell.
"""
import json
import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .diets import avoided_by, fits
from .foods import describe, find_unit
from .models import SUPPLEMENTS, DiaryEntry, Food, User
from .nutrients import NUTRIENTS
from .profiles import get_profile, targets_for
from .targets import Target

# Everyday foods with a normal portion of each. Ranked by weight, the USDA's
# best sources of iron are dried thyme and whale meat.
HELPFUL_FOODS = Path(__file__).parent / "data" / "helpful_foods.json"

DAYS = 14
# Fewer than this say little about how someone eats
ENOUGH_DAYS = 3
# Recommended amounts are more than most people need, so a little less isn't a shortage
SHORT = 0.8
# How much of what someone ate has to have data for a nutrient, before a low average means anything
KNOWN = 0.5

GROUPS = {"vitamins", "minerals"}
OTHERS = {"fiber", "protein", "ala"}
# Most water isn't logged, and nobody runs out of omega-6. Carbohydrate and fat follow from the calories.
NEVER = {"energy", "carbs", "fat", "water", "omega_6"}


@dataclass
class Standing:
    """How someone's average of one nutrient compares with their target"""
    target: float
    food: float
    supplements: float
    # How much of what they ate has data for it, from 0 to 1
    known: float

    @property
    def average(self) -> float:
        return self.food + self.supplements

    @property
    def verdict(self) -> str:
        """Whether it's "enough", "short", or "unclear"."""
        if self.average >= SHORT * self.target:
            return "enough"
        if self.known < KNOWN:
            return "unclear"
        # What it would be if the foods without data were like the others
        likely = self.food / self.known + self.supplements
        return "unclear" if likely >= SHORT * self.target else "short"


@dataclass
class Review:
    """The last two weeks"""
    start: date
    end: date
    days: int
    # Days with so little on them that something wasn't logged
    left_out: int
    targets: dict[str, Target]
    averages: dict[str, float]
    standings: dict[str, Standing]


def share_known(foods: list[DiaryEntry], key: str) -> float:
    """How much of what was eaten has data for a nutrient. It's measured in calories, or in fat for a kind of fat."""
    def size(entry: DiaryEntry) -> float:
        calories = entry.nutrients.get("energy", 0)
        # Without a number for fat, it's about a third of the calories
        return entry.nutrients.get("fat", calories * 0.035) if key == "ala" else calories

    total = sum(size(entry) for entry in foods)
    known = sum(size(entry) * (0.5 if key in entry.incomplete else 1) for entry in foods if key in entry.nutrients)
    return known / total if total else 0


def look_back(db: Session, user: User, today: date) -> Review:
    """The averages of the days before this one, which isn't over yet."""
    start, end = today - timedelta(days=DAYS), today - timedelta(days=1)
    targets = targets_for(db, user, today, active_kcal=0)
    by_day: dict[date, list[DiaryEntry]] = {}
    for entry in db.scalars(
        select(DiaryEntry).where(DiaryEntry.user_id == user.id, DiaryEntry.day.between(start, end))
    ):
        by_day.setdefault(entry.day, []).append(entry)

    def total(entries: Iterable[DiaryEntry], key: str) -> float:
        return sum(entry.nutrients.get(key, 0) for entry in entries)

    # Half of the calories or less means that a meal is missing, which would make everything look short
    least = targets["energy"].target / 2
    whole = [entries for entries in by_day.values() if total(entries, "energy") > least]
    entries = [entry for day in whole for entry in day]
    foods = [entry for entry in entries if entry.meal != SUPPLEMENTS]
    pills = [entry for entry in entries if entry.meal == SUPPLEMENTS]
    count = len(whole) or 1

    standings = {}
    for n in NUTRIENTS:
        target = targets[n.key]
        considered = n.group in GROUPS or n.key in OTHERS or target.basis == "custom"
        if target.target and considered and n.key not in NEVER:
            standings[n.key] = Standing(
                target.target, total(foods, n.key) / count, total(pills, n.key) / count, share_known(foods, n.key)
            )
    return Review(
        start, end, len(whole), sum(any(e.meal != SUPPLEMENTS for e in day) for day in by_day.values()) - len(whole),
        targets, {n.key: total(entries, n.key) / count for n in NUTRIENTS}, standings,
    )


# --- What would help ---

@dataclass
class Portion:
    """An amount of a food that someone would have"""
    food: Food
    amount: float
    unit: str
    grams: float
    # "eaten" before, a "recipe", or an "idea"
    why: str
    name: Optional[str] = None
    last: Optional[date] = None

    def amount_of(self, key: str) -> float:
        return self.food.nutrients.get(key, 0) * self.grams / 100


def eaten_before(db: Session, user: User, today: date) -> list[Portion]:
    """What someone had in the last few months, in the amount of the last time."""
    latest = (
        select(func.max(DiaryEntry.id)).where(
            DiaryEntry.user_id == user.id, DiaryEntry.meal != SUPPLEMENTS, DiaryEntry.food_id.is_not(None),
            DiaryEntry.day > today - timedelta(days=120),
        ).group_by(DiaryEntry.food_id)
    )
    rows = db.execute(
        select(DiaryEntry, Food).join(Food, Food.id == DiaryEntry.food_id)
        .where(DiaryEntry.id.in_(latest), ~Food.hidden, ~Food.supplement)
    )
    return [Portion(food, e.amount, e.unit, e.grams, "eaten", last=e.day) for e, food in rows]


def recipes(db: Session) -> list[Portion]:
    """A serving of each recipe on this server."""
    foods = db.scalars(select(Food).where(Food.source == "recipe", ~Food.hidden))
    servings = [(food, food.servings[0]) for food in foods if food.servings]
    return [Portion(food, 1, serving.label, serving.grams, "recipe") for food, serving in servings]


@lru_cache(maxsize=1)
def helpful_foods() -> list[dict[str, Any]]:
    return json.loads(HELPFUL_FOODS.read_text())


def ideas(db: Session) -> list[Portion]:
    """Everyday foods that are good sources of something."""
    wanted = {item["ref"]: item for item in helpful_foods()}
    foods = db.scalars(select(Food).where(Food.source == "usda", Food.source_ref.in_(wanted), ~Food.hidden))
    result = []
    for food in foods:
        item = wanted[food.source_ref]
        if unit := find_unit(food, item["unit"]):
            name = item["name"][0].upper() + item["name"][1:]
            result.append(Portion(food, item["amount"], unit["label"], item["amount"] * unit["grams"], "idea", name))
    return result


# They may have some potassium, but nobody should be told to eat more chips. These are words from the USDA's groups.
_TREATS = re.compile(
    r"\b(?:chips|snacks?|pretzels|sweets|candy|cookies?|brownies?|cakes and pies|doughnuts?|pastries|puddings?|"
    r"ice cream|frozen dairy desserts|gelatins|syrups|soft drinks?|sodas?|(?:fruit|energy) drinks|french fries|"
    r"fried white potatoes|fast foods)\b", re.I,
)
# Too much vitamin A or mercury for a child on the way, or one who's breastfed
_NOT_FOR_TWO = re.compile(r"\b(?:liver|swordfish|shark|marlin|tilefish|king mackerel|bigeye|orange roughy)\b", re.I)


def is_sensible(portion: Portion, review: Review, for_two: bool) -> bool:
    """Whether someone should have more of this, whatever else is in it."""
    for key in ("sodium", "saturated_fat", "added_sugars"):
        limit = review.targets[key].limit
        # Less of it for someone who has too much already
        if limit and portion.amount_of(key) > limit / (6 if review.averages[key] > limit else 3):
            return False
    return (
        portion.amount_of("energy") <= review.targets["energy"].target / 2
        and portion.amount_of("alcohol") < 1 and portion.amount_of("caffeine") < 40
        and (portion.why == "idea" or not _TREATS.search(f"{portion.food.category} {portion.food.name}"))
        and not (for_two and _NOT_FOR_TWO.search(portion.food.name))
    )


# What people already eat is the easiest to have more of
_LIKING = {"eaten": 1.25, "recipe": 1.15, "idea": 1}


def suggest(db: Session, user: User, today: date, review: Review, gaps: dict[str, float], count: int) -> list[Portion]:
    """
    Foods that bring someone closer to their targets, the most useful first.

    `gaps` has what's missing of each nutrient. The calories count against a
    food, and what one has plenty of counts for less in the next, so that the
    list helps with everything and still leaves a choice.
    """
    profile = get_profile(db, user)
    for_two = profile.life_stage != "none"
    # Leaving out what someone doesn't eat, and what nobody can tell
    avoided = avoided_by(profile)
    options: dict[int, Portion] = {}
    for portion in [*eaten_before(db, user, today), *recipes(db), *ideas(db)]:
        if is_sensible(portion, review, for_two) and fits(portion.food, avoided, portion.name):
            options.setdefault(portion.food.id, portion)

    left = dict(gaps)

    def worth(portion: Portion) -> float:
        helps = [min(portion.amount_of(key), gap) / review.targets[key].target for key, gap in left.items()]
        if max(helps) < 0.08:
            return 0
        return sum(helps) / math.sqrt(max(portion.amount_of("energy"), 40)) * _LIKING[portion.why]

    chosen: list[Portion] = []
    kinds: Counter[str] = Counter()
    while options and len(chosen) < count:
        best = max(options.values(), key=worth)
        if not worth(best):
            break
        del options[best.food.id]
        kind = best.food.category or best.food.name
        if kinds[kind] == 2:
            continue
        kinds[kind] += 1
        chosen.append(best)
        if len(gaps) > 1:
            left = {key: gap - min(best.amount_of(key), gap) / 2 for key, gap in left.items()}
    return chosen


def describe_portion(portion: Portion, gaps: Iterable[str], targets: dict[str, Target]) -> dict[str, Any]:
    return {
        "food": describe(portion.food, detail=False),
        "name": portion.name or portion.food.name,
        "amount": portion.amount, "unit": portion.unit, "calories": portion.amount_of("energy"),
        "why": portion.why, "last": portion.last,
        # Only what's worth mentioning
        "adds": {
            key: amount for key in gaps if (amount := portion.amount_of(key)) >= targets[key].target * 0.05
        },
    }


def overview(db: Session, user: User, today: date) -> dict[str, Any]:
    """The nutrients someone has had too little of lately, and foods that have them."""
    review = look_back(db, user, today)
    result: dict[str, Any] = {
        "start": review.start, "end": review.end, "days": review.days, "days_needed": ENOUGH_DAYS,
        "left_out": review.left_out, "short": [], "unclear": [], "covered": [], "foods": [],
    }
    if review.days < ENOUGH_DAYS:
        return result

    def describe(key: str) -> dict[str, Any]:
        standing = review.standings[key]
        return {
            "nutrient": key, "average": standing.average, "supplements": standing.supplements,
            "target": standing.target, "known": round(standing.known, 2),
        }

    verdicts = {key: standing.verdict for key, standing in review.standings.items()}
    short = sorted(
        (key for key, verdict in verdicts.items() if verdict == "short"),
        key=lambda key: review.standings[key].average / review.standings[key].target,
    )
    gaps = {key: review.standings[key].target - review.standings[key].average for key in short}
    portions = suggest(db, user, today, review, gaps, count=8) if gaps else []
    return result | {
        "short": [describe(key) for key in short],
        "unclear": [key for key, verdict in verdicts.items() if verdict == "unclear"],
        # Food alone wouldn't be enough of these
        "covered": [
            describe(key) for key, verdict in verdicts.items()
            if verdict == "enough" and review.standings[key].food < SHORT * review.standings[key].target
        ],
        "foods": [describe_portion(portion, gaps, review.targets) for portion in portions],
    }
