"""
Finds foods by name.

SQLite's full-text index finds every food that matches; this module then puts
the likeliest first. USDA names need the help: they read like "Chicken,
broilers or fryers, breast, meat only, cooked, roasted", and a search for
"egg" matches 200 foods.
"""
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

from sqlalchemy import bindparam, func, select, text
from sqlalchemy.orm import Session

from .models import DiaryEntry, Food

COMMON_FOODS = Path(__file__).parent / "data" / "common_foods.json"

# First parts of USDA names that say what kind of thing it is, not what it is:
# in "Nuts, almonds", the food is the second part
KINDS = {
    "alcoholic beverage", "alcoholic beverages", "babyfood", "beverages", "candies", "cereals", "cereals ready-to-eat",
    "cheese", "cookies", "crackers", "crustaceans", "fast foods", "fish", "fish oil", "leavening agents", "lettuce",
    "mollusks", "nuts", "oil", "restaurant", "salad dressing", "sauce", "seeds", "snacks", "spices", "squash",
    "sweeteners", "syrups", "game meat", "seaweed", "peppers", "beans", "mushrooms", "cabbage", "sugars", "frostings",
}

# Words that make a food less likely to be what someone means, unless they typed them
UNLIKELY = {
    "babyfood": 14, "infant": 14, "toddler": 14, "formula": 4, "industrial": 6, "imported": 3, "commodity": 4,
    "imitation": 3, "substitute": 3, "dehydrated": 3, "dried": 2, "freeze": 3, "powder": 2, "powdered": 2, "mix": 2,
    "dry": 1.5, "canned": 1, "frozen": 1, "restaurant": 3, "fast": 3, "low": 1, "reduced": 1, "free": 1, "light": 0.5,
    "unprepared": 2, "concentrate": 2, "formulated": 4, "alaska": 4, "school": 3, "pickled": 2, "candied": 2,
    "flavored": 1, "sweetened": 1, "juice": 2, "soup": 2, "pie": 2, "filling": 2, "leaves": 1, "peel": 3,
    "separable": 0.5, "variety": 1, "bread": 1, "cake": 1.5, "cookies": 1.5, "seasoned": 1,
}

# How each kind of food is usually eaten
USUALLY_RAW = ("Fruits", "Vegetables", "Nut and Seed")
USUALLY_COOKED = ("Beef", "Pork", "Poultry", "Lamb", "Finfish", "Cereal Grains", "Legumes")

_CAPITALS = re.compile(r"\b[A-Z][A-Z'.&]{2,}\b")
_SURVEY_PARTS = re.compile(r",| \(| (?:with|on|in|from|made) ")
_WORD = re.compile(r"[^\W_]+(?:'[a-z]+)?", re.UNICODE)


def words(text_: str) -> list[str]:
    # Phones type ’ instead of '
    return _WORD.findall(text_.lower().replace("’", "'"))


@lru_cache(maxsize=20_000)
def singular(word: str) -> str:
    """Good enough to see that "berries" and "berry" are the same word."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("oes", "ches", "shes", "sses", "xes")):
        return word[:-2]
    if word.endswith("'s"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def normalize(name: str) -> str:
    """A name in a form that can be compared: lowercase, singular, no punctuation."""
    return " ".join(singular(word) for word in words(name))


@lru_cache(maxsize=2)
def common_foods(cooking: bool = False) -> dict[str, str]:
    """
    Everyday names for USDA foods, as {name: reference}, such as {"scallion": "sr:11291"}.

    The same word can mean different things in a diary and a recipe: "rice" is
    cooked in one and dry in the other.
    """
    entries = json.loads(COMMON_FOODS.read_text())
    return {
        normalize(name): (cooking and entry.get("cooking")) or entry["ref"]
        for entry in entries for name in entry["names"]
    }


@lru_cache(maxsize=1)
def stand_ins() -> frozenset[str]:
    """Everyday names for something USDA doesn't have, which lead to the closest thing it does have"""
    entries = json.loads(COMMON_FOODS.read_text())
    return frozenset(normalize(name) for entry in entries if entry.get("close") for name in entry["names"])


@dataclass
class Candidate:
    """What the ranking needs to know about a food, so it needn't load all of it."""
    id: int
    name: str
    brand: Optional[str]
    category: Optional[str]
    aliases: Optional[str]
    source: str
    source_ref: Optional[str]
    # How much nutrient data it has, as the length of its JSON
    detail: int


def _fts_query(query: str, operator: str) -> Optional[str]:
    """A safe full-text query. Every word can be the start of a longer one."""
    # Without its ending, "fry" finds "fries", "berries" finds "berry", and "Tso's" finds "Tso"
    terms = [f'"{re.sub(r"(?<=..)y$", "", singular(word))}"*' for word in words(query)]
    return f" {operator} ".join(terms) if terms else None


def _matches(term: str, word: str) -> bool:
    return word.startswith(term) if len(term) >= 3 else word == term


def score(query_words: list[str], food: Candidate, cooking: bool = False) -> float:
    """How likely a food is to be what someone typed. Higher is better."""
    in_survey = (food.source_ref or "").startswith("survey:")
    # The survey has names such as "Egg sandwich on white bread", which isn't what "white bread" means
    pieces = _SURVEY_PARTS.split(food.name) if in_survey else food.name.split(",")
    parts = [[singular(w) for w in words(part)] for part in pieces]
    parts = [part for part in parts if part]
    if not parts:
        return 0
    kind = None
    if len(parts) > 1 and normalize(" ".join(parts[0])) in _KINDS:
        kind, parts = parts[0], parts[1:]
    head = parts[0]
    rest = [word for part in parts[1:] for word in part]
    extra = [singular(w) for w in words(" ".join(filter(None, (food.brand, food.aliases))))] + (kind or [])

    if kind and set(query_words) <= set(kind):
        # They typed the kind itself, such as "lettuce" or "cheese"
        head, rest, kind = kind, head + rest, None

    result = 0.0
    in_head = 0
    for term in query_words:
        if term in head:
            result += 5
            in_head += 1
        elif any(_matches(term, word) for word in head):
            result += 3.5
            in_head += 1
        elif term in rest:
            result += 3
        elif any(_matches(term, word) for word in rest):
            result += 1.5
        elif any(_matches(term, word) for word in extra):
            result += 2
    if in_head == len(query_words):
        # The food itself is what was typed, not something made with it
        result += 4
        if len(head) == len(query_words):
            result += 3
        if _matches(query_words[0], head[0]):
            result += 1

    typed = set(query_words)
    for word in {*head, *rest, *(kind or [])} - typed:
        result -= 0.12
        result -= UNLIKELY.get(word, 0)

    if cooking and in_survey:
        # Dishes don't go into recipes, as a rule
        result -= 5
    if food.source == "usda":
        # Brand and restaurant names are in capitals
        brand = {singular(word.lower()) for word in _CAPITALS.findall(food.name)}
        if brand and (cooking or not any(_matches(term, word) for term in typed for word in brand)):
            result -= 5
        all_words = {*head, *rest}
        category = food.category or ""
        if category.startswith(USUALLY_RAW) and "raw" in all_words:
            result += 1
        if any(name in category for name in USUALLY_COOKED) and {"cooked", "boiled", "roasted"} & all_words:
            result += 1
        # Foods with more data make for better totals
        result += min(food.detail, FULL_DETAIL) / FULL_DETAIL
    elif food.source in ("custom", "recipe"):
        result += 3
    else:
        result += 1.5
    return result


_KINDS = {normalize(kind) for kind in KINDS}
# About the length of a USDA food's nutrients when all of them are known
FULL_DETAIL = 1000


def usage(db: Session, user_id: int) -> dict[int, int]:
    """How often someone has logged each food."""
    return dict(db.execute(
        select(DiaryEntry.food_id, func.count())
        .where(DiaryEntry.user_id == user_id, DiaryEntry.food_id.is_not(None))
        .group_by(DiaryEntry.food_id)
    ).all())


_FIND = """
    SELECT foods.id, name, brand, category, aliases, source, source_ref, length(nutrients)
    FROM foods
    JOIN (SELECT rowid, bm25(foods_fts, 10, 5, 4, 1) AS rank FROM foods_fts WHERE foods_fts MATCH :query) AS found
        ON found.rowid = foods.id
    WHERE NOT hidden {sources}
    ORDER BY found.rank
    LIMIT 800
"""


def find_candidates(
    db: Session, query: str, sources: Optional[list[str]] = None, all_words: bool = False
) -> list[Candidate]:
    """Foods with all of the words, or with some of them if there are none and that's fine."""
    statement = text(_FIND.format(sources="AND source IN :sources" if sources else ""))
    if sources:
        statement = statement.bindparams(bindparam("sources", sources, expanding=True))
    for operator in ("AND",) if all_words else ("AND", "OR"):
        rows = db.execute(statement, {"query": _fts_query(query, operator)}).all()
        if rows:
            return [Candidate(*row) for row in rows]
    return []


def rank_foods(
    db: Session,
    query: str,
    user_id: Optional[int] = None,
    sources: Optional[list[str]] = None,
    cooking: bool = False,
) -> list[tuple[int, float]]:
    """Every match as (food ID, score), best first. Set `cooking` when it's for a recipe."""
    query_words = [singular(word) for word in words(query)]
    if not query_words:
        return []

    used = usage(db, user_id) if user_id else {}
    everyday = common_foods(cooking).get(" ".join(query_words))
    ranked = []
    for food in find_candidates(db, query, sources):
        points = score(query_words, food, cooking)
        good_match = points >= 10
        if everyday and food.source_ref == everyday:
            points += 30
            everyday = None
        if food.id in used:
            # What someone usually eats comes first, as long as it's really what they typed
            points += (35 if good_match else 6) + min(used[food.id], 20) * 0.5
        ranked.append((points, -len(food.name), food.name, food.id))
    if everyday and not sources:
        # The everyday name isn't part of the USDA name at all
        food_id = db.scalar(
            select(Food.id).where(Food.source == "usda", Food.source_ref == everyday, Food.hidden.is_(False))
        )
        if food_id:
            ranked.append((100, 0, "", food_id))
    ranked.sort(reverse=True)
    return [(food_id, points) for points, _, _, food_id in ranked]


def search_foods(
    db: Session,
    query: str,
    user_id: Optional[int] = None,
    limit: int = 30,
    sources: Optional[list[str]] = None,
    cooking: bool = False,
) -> list[Food]:
    """The foods that match best, best first."""
    ids = [food_id for food_id, _ in rank_foods(db, query, user_id, sources, cooking)[:limit]]
    foods = {food.id: food for food in db.scalars(select(Food).where(Food.id.in_(ids)))}
    return [foods[food_id] for food_id in ids]
