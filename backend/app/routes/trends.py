"""Totals over time, and downloads of the diary."""
import csv
import io
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import groupby
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import SUPPLEMENTS, DiaryEntry, HealthSample, User
from ..nutrients import BY_KEY, NUTRIENTS
from ..profiles import daily_totals, targets_for
from ..security import current_user

router = APIRouter(prefix="/api", tags=["trends"])

MAX_DAYS = 366


@dataclass
class DayTotals:
    nutrients: dict[str, float]
    # How much of them came from supplements
    supplements: dict[str, float]
    has_food: bool = False


def add_up(parts: Iterable[dict[str, float]]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for part in parts:
        for key, amount in part.items():
            totals[key] = totals.get(key, 0) + amount
    return totals


def totals_by_day(db: Session, user: User, start: date, end: date) -> tuple[dict[date, DayTotals], set[str]]:
    """Each day's totals, and the nutrients that some of the foods have no data for."""
    rows = db.execute(
        select(DiaryEntry.day, DiaryEntry.meal, DiaryEntry.nutrients, DiaryEntry.incomplete)
        .where(DiaryEntry.user_id == user.id, DiaryEntry.day.between(start, end)).order_by(DiaryEntry.day)
    ).all()
    days = {}
    incomplete: set[str] = set()
    for day, entries in groupby(rows, key=lambda row: row.day):
        logged = list(entries)
        foods = [entry for entry in logged if entry.meal != SUPPLEMENTS]
        days[day] = DayTotals(
            add_up(entry.nutrients for entry in logged),
            add_up(entry.nutrients for entry in logged if entry.meal == SUPPLEMENTS), bool(foods),
        )
        for entry in foods:
            incomplete |= (BY_KEY.keys() - entry.nutrients.keys()) | set(entry.incomplete)
    return days, incomplete


@router.get("/trends")
def trends(
    start: date, end: date,
    nutrient: list[str] = Query(["energy", "protein", "carbs", "fat"], max_length=10),
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Each day's total of some nutrients, and the average of all of them.

    Averages only count days with food logged, so a day someone forgot doesn't
    pull them down.
    """
    if not 0 <= (end - start).days < MAX_DAYS:
        raise HTTPException(422, f"Pick a range of up to {MAX_DAYS} days.")
    totals, incomplete = totals_by_day(db, user, start, end)
    steps = daily_totals(db, user.id, "steps", start, end)
    active = daily_totals(db, user.id, "active_energy", start, end)
    # The last weight of each day
    weights = dict(db.execute(
        select(HealthSample.day, HealthSample.value)
        .where(HealthSample.user_id == user.id, HealthSample.metric == "weight", HealthSample.day.between(start, end))
        .order_by(HealthSample.start_at)
    ).all())

    logged = {day: total for day, total in totals.items() if total.has_food}

    def average(parts: Iterable[dict[str, float]]) -> dict[str, float]:
        return {key: amount / len(logged) for key, amount in add_up(parts).items()}

    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    result = {
        "days": [
            {
                "day": day,
                "logged": day in logged,
                "nutrients": {key: logged[day].nutrients.get(key, 0) for key in nutrient} if day in logged else {},
                "supplements": {key: logged[day].supplements.get(key, 0) for key in nutrient} if day in logged else {},
                "steps": steps.get(day),
                "active_kcal": active.get(day),
                "weight_kg": weights.get(day),
            }
            for day in days
        ],
        "days_logged": len(logged),
        "averages": average(total.nutrients for total in logged.values()),
        # How much of each average came from supplements
        "supplements": average(total.supplements for total in logged.values()),
        # Averages of these are probably too low
        "incomplete": sorted(incomplete),
        "targets": {
            key: {"target": t.target, "limit": t.limit, "supplement_limit": t.supplement_limit}
            for key, t in targets_for(db, user, end, active_kcal=0).items()
        },
    }
    db.commit()
    return result


def safe_cell(text: str) -> str:
    """Keep a spreadsheet from running a food's name as a formula."""
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def csv_response(rows: list[list[Any]], filename: str) -> Response:
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    # The byte order mark makes Excel read µ correctly
    return Response(
        "\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


NUTRIENT_COLUMNS = [f"{n.name} ({n.unit})" for n in NUTRIENTS]


def nutrient_cells(nutrients: dict[str, float]) -> list[Any]:
    return [round(nutrients[n.key], 4) if n.key in nutrients else "" for n in NUTRIENTS]


@router.get("/export/diary.csv")
def export_diary(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    """Everything someone has logged, one row each. Blank means there's no data for that nutrient."""
    entries = db.scalars(
        select(DiaryEntry).where(DiaryEntry.user_id == user.id)
        .order_by(DiaryEntry.day, DiaryEntry.meal, DiaryEntry.position, DiaryEntry.id)
    )
    rows: list[list[Any]] = [["Day", "Meal", "Food", "Brand", "Amount", "Unit", "Grams or ml", *NUTRIENT_COLUMNS]]
    for e in entries:
        rows.append([
            e.day.isoformat(), e.meal.capitalize(), safe_cell(e.name), safe_cell(e.brand or ""), e.amount,
            safe_cell(e.unit), "" if e.base_unit == "serving" else round(e.grams, 2), *nutrient_cells(e.nutrients),
        ])
    return csv_response(rows, "diary.csv")


@router.get("/export/days.csv")
def export_days(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    """Each day's totals."""
    totals, _ = totals_by_day(db, user, date.min, date.max)
    rows: list[list[Any]] = [["Day", *NUTRIENT_COLUMNS]]
    rows += [[day.isoformat(), *nutrient_cells(total.nutrients)] for day, total in totals.items()]
    return csv_response(rows, "days.csv")
