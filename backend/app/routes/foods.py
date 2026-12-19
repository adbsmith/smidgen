"""Finding foods, and adding your own."""
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..barcodes import normalize_barcode
from ..db import get_db
from ..foods import describe, get_food, require_editable, set_servings, update_past_entries, update_recipes_using
from ..labels import read_label
from ..meals import match_meal
from ..models import SUPPLEMENTS, DiaryEntry, Food, User
from ..nutrients import clean
from ..schemas import FoodChange, FoodIn, LabelIn, MealToMatch
from ..search import search_foods
from ..security import current_user
from ..sources.barcode_lookup import look_up

router = APIRouter(prefix="/api", tags=["foods"])


@router.get("/foods/search")
def search(
    q: str = Query(max_length=100),
    limit: int = Query(30, ge=1, le=100),
    # For a recipe, "rice" means dry rice; in a diary, it's cooked
    cooking: bool = False,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return [describe(food, user, detail=False) for food in search_foods(db, q, user.id, limit, cooking=cooking)]


@router.post("/foods/match")
def match_foods(
    body: MealToMatch, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """A food and an amount for each thing an iPhone saw on a photo, or someone said they had, for them to check."""
    return match_meal(db, user, body)


@router.post("/foods/label", dependencies=[Depends(current_user)])
def make_out_label(body: LabelIn) -> dict[str, Any]:
    """What a Nutrition Facts or Supplement Facts label says, from the text an iPhone read on a photo of it."""
    return read_label([[(line.text, line.corners) for line in look] for look in body.looks])


@router.get("/foods/recent")
def recent(
    meal: Optional[str] = None,
    limit: int = Query(30, ge=1, le=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """
    What someone has logged lately, with the amount from last time.

    Foods they've had for the meal they're adding to come first. Supplements
    only come up for their own section.
    """
    last = (
        select(DiaryEntry.food_id, func.max(DiaryEntry.id).label("entry_id"))
        .where(DiaryEntry.user_id == user.id, DiaryEntry.food_id.is_not(None))
        .group_by(DiaryEntry.food_id)
    )
    had_for_meal = set(db.scalars(
        select(DiaryEntry.food_id).where(DiaryEntry.user_id == user.id, DiaryEntry.meal == meal).distinct()
    )) if meal else set()
    latest = last.subquery()
    rows = db.execute(
        select(DiaryEntry, Food)
        .join(latest, latest.c.entry_id == DiaryEntry.id)
        .join(Food, Food.id == DiaryEntry.food_id)
        .where(
            Food.hidden.is_(False),
            DiaryEntry.meal == SUPPLEMENTS if meal == SUPPLEMENTS else DiaryEntry.meal != SUPPLEMENTS,
        )
        .order_by(DiaryEntry.day.desc(), DiaryEntry.id.desc())
        .limit(200)
    ).all()
    rows.sort(key=lambda row: row[1].id not in had_for_meal)
    return [
        {
            **describe(food, user, detail=False),
            "last": {"amount": entry.amount, "unit": entry.unit, "calories": entry.nutrients.get("energy")},
        }
        for entry, food in rows[:limit]
    ]


@router.get("/foods")
def library(
    kind: Literal["custom", "scanned", "supplements"] = "custom",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Foods people on this server have added by hand, or by scanning a barcode. Supplements are apart from both."""
    sources = {"custom": ["custom"], "scanned": ["openfoodfacts", "usda_branded"]}
    which = Food.supplement if kind == "supplements" else Food.source.in_(sources[kind]) & ~Food.supplement
    foods = db.scalars(select(Food).where(which, ~Food.hidden).order_by(func.lower(Food.name)).limit(2000))
    return [describe(food, user, detail=False) for food in foods]


@router.get("/foods/{food_id}")
def read_food(food_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return describe(get_food(db, food_id), user)


def apply(food: Food, body: FoodIn) -> None:
    barcode = None
    if body.barcode:
        barcode = normalize_barcode(body.barcode)
        if barcode is None:
            raise HTTPException(422, "That barcode isn't right. Check the number under the bars.")
    food.name, food.brand, food.barcode = body.name, body.brand or None, barcode
    food.base_unit, food.supplement = body.base_unit, body.supplement
    food.nutrients = clean(body.nutrients)
    set_servings(food, [serving.model_dump() for serving in body.servings])


@router.post("/foods", status_code=201)
def add_food(
    body: FoodIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    food = Food(source="custom", created_by=user.id, incomplete=[])
    apply(food, body)
    db.add(food)
    db.commit()
    return describe(food, user)


@router.put("/foods/{food_id}")
def change_food(
    food_id: int, body: FoodChange, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    food = get_food(db, food_id)
    require_editable(food, user)
    if food.source == "recipe":
        raise HTTPException(422, "Change the recipe instead.")
    now_a_supplement = body.supplement and not food.supplement
    apply(food, body)
    food.checked = True
    db.flush()
    update_recipes_using(db, food.id)
    if body.update_diary:
        update_past_entries(db, food, SUPPLEMENTS if now_a_supplement else None)
    db.commit()
    return describe(food, user)


@router.delete("/foods/{food_id}", status_code=204)
def delete_food(food_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    """Take a food or recipe out of search. Diaries and recipes that use it keep it."""
    food = get_food(db, food_id)
    require_editable(food, user)
    food.hidden = True
    db.commit()


@router.get("/barcode/{code}")
def scan(code: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    """The food with a barcode, from this server or the online databases."""
    barcode = normalize_barcode(code)
    if barcode is None:
        raise HTTPException(422, "That barcode isn't right. Check the number under the bars.")
    food, problem = look_up(db, barcode, user)
    db.commit()
    found = describe(food, user) if food else None
    return {
        "barcode": barcode,
        "food": None if problem else found,
        # What's known about a product that can't be logged yet, to start from
        "known": found if problem else None,
        "problem": problem,
    }
