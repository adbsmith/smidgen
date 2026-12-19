"""The food diary."""
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict
from datetime import date, timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..foods import get_food, grams_in, unit_options
from ..models import SECTIONS, SUPPLEMENTS, DiaryEntry, Food, User, Workout
from ..nutrients import NUTRIENTS, clean, scale
from ..profiles import daily_totals, phone_weight, targets_for
from ..schemas import CopyMeals, DeletedEntry, EntryChange, EntryIn, FoodAmount, MealIn, QuickEntryIn
from ..security import current_user

router = APIRouter(prefix="/api/diary", tags=["diary"])


def describe_entry(entry: DiaryEntry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "day": entry.day,
        "meal": entry.meal,
        "position": entry.position,
        "food_id": entry.food_id,
        "name": entry.name,
        "brand": entry.brand,
        "amount": entry.amount,
        "unit": entry.unit,
        "unit_grams": entry.unit_grams,
        "base_unit": entry.base_unit,
        "nutrients": entry.nutrients,
        "incomplete": entry.incomplete,
    }


def add_up(entries: list[DiaryEntry]) -> dict[str, dict[str, Any]]:
    """
    A day's total of each nutrient, how much of that came from supplements, and
    the entries each total is missing.

    A food with no data for a nutrient isn't a food without it, so the totals
    come with the IDs of the entries that could have added more. Supplements
    aren't among those: what their label doesn't list isn't in them.
    """
    totals: dict[str, float] = defaultdict(float)
    supplements: dict[str, float] = defaultdict(float)
    for entry in entries:
        for key, amount in entry.nutrients.items():
            totals[key] += amount
            if entry.meal == SUPPLEMENTS and amount:
                supplements[key] += amount
    foods = [e for e in entries if e.meal != SUPPLEMENTS]
    missing = {
        n.key: ids for n in NUTRIENTS
        if (ids := [e.id for e in foods if n.key not in e.nutrients or n.key in e.incomplete])
    }
    return {"totals": totals, "supplements": supplements, "missing": missing}


def usual_supplements(db: Session, user: User, day: date, entries: list[DiaryEntry]) -> Optional[dict[str, Any]]:
    """The supplements from the last day that had any, as far as they aren't on this day yet."""
    last = db.scalar(
        select(func.max(DiaryEntry.day)).where(
            DiaryEntry.user_id == user.id, DiaryEntry.meal == SUPPLEMENTS,
            DiaryEntry.day.between(day - timedelta(days=30), day - timedelta(days=1)),
        )
    )
    if last is None:
        return None
    before = db.scalars(
        select(DiaryEntry).where(
            DiaryEntry.user_id == user.id, DiaryEntry.day == last, DiaryEntry.meal == SUPPLEMENTS
        ).order_by(DiaryEntry.position, DiaryEntry.id)
    )
    left = without_repeats(before, entries)
    return {"day": last, "names": [entry.name for entry in left]} if left else None


def without_repeats(entries: Iterable[DiaryEntry], others: Iterable[DiaryEntry]) -> list[DiaryEntry]:
    """The entries whose food isn't among the others' for the same meal."""
    def what(entry: DiaryEntry) -> tuple[str, int | str]:
        return entry.meal, entry.food_id or entry.name

    there = {what(entry) for entry in others}
    return [entry for entry in entries if what(entry) not in there]


def own_entry(entry_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> DiaryEntry:
    entry = db.get(DiaryEntry, entry_id)
    if entry is None or entry.user_id != user.id:
        raise HTTPException(404, "That entry isn't in your diary anymore.")
    return entry


def next_position(db: Session, user: User, day: date, meal: str) -> int:
    last = db.scalar(
        select(func.max(DiaryEntry.position))
        .where(DiaryEntry.user_id == user.id, DiaryEntry.day == day, DiaryEntry.meal == meal)
    )
    return 0 if last is None else last + 1


def change_amount(entry: DiaryEntry, amount: float, unit: str, unit_grams: float) -> None:
    """
    Change how much an entry is for.

    This scales the nutrients it was logged with, so an entry stays the way it
    was even if its food has been changed since.
    """
    entry.nutrients = clean(scale(entry.nutrients, amount * unit_grams / entry.grams))
    entry.amount, entry.unit, entry.unit_grams = amount, unit, unit_grams


@router.get("/{day}")
def read_day(day: date, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    """One day: what was eaten, the totals, the targets, and what the phone sent."""
    entries = list(db.scalars(
        select(DiaryEntry).where(DiaryEntry.user_id == user.id, DiaryEntry.day == day)
        .order_by(DiaryEntry.position, DiaryEntry.id)
    ))
    active_kcal = daily_totals(db, user.id, "active_energy", day, day).get(day)
    workouts = db.scalars(
        select(Workout).where(Workout.user_id == user.id, Workout.day == day).order_by(Workout.start_at)
    )
    result = {
        "day": day,
        "meals": {meal: [describe_entry(e) for e in entries if e.meal == meal] for meal in SECTIONS},
        **add_up(entries),
        "usual_supplements": usual_supplements(db, user, day, entries),
        "grams": sum(e.grams for e in entries if e.base_unit != "serving"),
        "targets": {key: asdict(t) for key, t in targets_for(db, user, day, active_kcal).items()},
        "activity": {
            "steps": daily_totals(db, user.id, "steps", day, day).get(day),
            "active_kcal": active_kcal,
            "weight_kg": phone_weight(db, user.id, day),
            "workouts": [
                {
                    "id": w.id, "name": w.name, "energy_kcal": w.energy_kcal, "distance_m": w.distance_m,
                    "minutes": round((w.end_at - w.start_at).total_seconds() / 60),
                }
                for w in workouts
            ],
        },
    }
    db.commit()
    return result


def new_entry(db: Session, user: User, day: date, meal: str, item: EntryIn | FoodAmount) -> DiaryEntry:
    """Adds a food to the end of a meal"""
    food = get_food(db, item.food_id)
    unit_grams = grams_in(food, item.unit)
    entry = DiaryEntry(
        user_id=user.id, day=day, meal=meal, position=next_position(db, user, day, meal),
        food_id=food.id, name=food.name, brand=food.brand,
        amount=item.amount, unit=item.unit, unit_grams=unit_grams, base_unit=food.base_unit,
        nutrients=clean(scale(food.nutrients, item.amount * unit_grams / 100)), incomplete=food.incomplete,
    )
    db.add(entry)
    db.flush()
    return entry


@router.post("/{day}/entries", status_code=201)
def add_entry(
    day: date, body: EntryIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    entry = new_entry(db, user, day, body.meal, body)
    db.commit()
    return describe_entry(entry)


@router.post("/{day}/meal", status_code=201)
def add_meal(
    day: date, body: MealIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    """
    Log several foods at once: all of them, or none if there's something wrong with one.

    Supplements among them go to their own section.
    """
    entries = [
        new_entry(db, user, day, SUPPLEMENTS if get_food(db, item.food_id).supplement else body.meal, item)
        for item in body.foods
    ]
    db.commit()
    return [describe_entry(entry) for entry in entries]


@router.post("/{day}/quick-entries", status_code=201)
def add_quick_entry(
    day: date, body: QuickEntryIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Log calories, and any nutrients you know, without a food."""
    entry = DiaryEntry(
        user_id=user.id, day=day, meal=body.meal, position=next_position(db, user, day, body.meal),
        name=body.name, amount=1, unit="serving", unit_grams=1, base_unit="serving",
        nutrients=clean(body.nutrients), incomplete=[],
    )
    db.add(entry)
    db.commit()
    return describe_entry(entry)


@router.post("/{day}/restore", status_code=201)
def restore_entry(
    day: date, body: DeletedEntry, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Put back an entry that was just deleted, as it was."""
    values = body.model_dump()
    if body.food_id and db.get(Food, body.food_id) is None:
        values["food_id"] = None
    entry = DiaryEntry(user_id=user.id, day=day, **values)
    db.add(entry)
    db.commit()
    return describe_entry(entry)


@router.patch("/entries/{entry_id}")
def change_entry(
    body: EntryChange, entry: DiaryEntry = Depends(own_entry),
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict[str, Any]:
    if body.amount is not None or body.unit is not None:
        unit_grams = entry.unit_grams
        if body.unit and body.unit != entry.unit:
            if not entry.food_id:
                raise HTTPException(422, "This entry can't be measured another way.")
            unit_grams = grams_in(get_food(db, entry.food_id), body.unit)
        change_amount(entry, body.amount or entry.amount, body.unit or entry.unit, unit_grams)
    day, meal = body.day or entry.day, body.meal or entry.meal
    if (day, meal) != (entry.day, entry.meal):
        entry.position = next_position(db, user, day, meal)
        entry.day, entry.meal = day, meal
    db.commit()
    return describe_entry(entry)


@router.get("/entries/{entry_id}/units")
def entry_units(entry: DiaryEntry = Depends(own_entry), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """The units an entry can be changed to."""
    food = db.get(Food, entry.food_id) if entry.food_id else None
    options = unit_options(food) if food else []
    if entry.unit not in {option["label"] for option in options}:
        options.insert(0, {"label": entry.unit, "grams": entry.unit_grams, "default_amount": 1})
    return options


@router.delete("/entries/{entry_id}")
def delete_entry(entry: DiaryEntry = Depends(own_entry), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Delete an entry. Returns it, so the app can offer to put it back."""
    deleted = describe_entry(entry)
    db.delete(entry)
    db.commit()
    return deleted


@router.post("/{day}/copy", status_code=201)
def copy_meals(
    day: date, body: CopyMeals, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, int]:
    """Add everything from another day, or one of its meals, to this one."""
    query = select(DiaryEntry).where(DiaryEntry.user_id == user.id, DiaryEntry.day == body.from_day)
    if body.meal:
        query = query.where(DiaryEntry.meal == body.meal)
    entries = list(db.scalars(query.order_by(DiaryEntry.meal, DiaryEntry.position, DiaryEntry.id)))
    if body.only_missing:
        entries = without_repeats(entries, db.scalars(
            select(DiaryEntry).where(DiaryEntry.user_id == user.id, DiaryEntry.day == day)
        ))
    positions = {meal: next_position(db, user, day, meal) for meal in SECTIONS}
    for entry in entries:
        db.add(DiaryEntry(
            user_id=user.id, day=day, meal=entry.meal, position=positions[entry.meal], food_id=entry.food_id,
            name=entry.name, brand=entry.brand, amount=entry.amount, unit=entry.unit, unit_grams=entry.unit_grams,
            base_unit=entry.base_unit, nutrients=entry.nutrients, incomplete=entry.incomplete,
        ))
        positions[entry.meal] += 1
    db.commit()
    return {"copied": len(entries)}
