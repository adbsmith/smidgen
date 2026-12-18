"""Totals over time, and downloads of the diary."""
import csv
import io
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import DiaryEntry, HealthSample, User
from ..nutrients import NUTRIENTS
from ..profiles import daily_totals, targets_for
from ..security import current_user

router = APIRouter(prefix="/api", tags=["trends"])

MAX_DAYS = 366


def totals_by_day(db: Session, user: User, start: date, end: date) -> tuple[dict[date, dict[str, float]], set[str]]:
    """Each day's totals, and the nutrients that some of the foods have no data for."""
    rows = db.execute(
        select(DiaryEntry.day, DiaryEntry.nutrients, DiaryEntry.incomplete)
        .where(DiaryEntry.user_id == user.id, DiaryEntry.day.between(start, end)).order_by(DiaryEntry.day)
    ).all()
    days: dict[date, dict[str, float]] = {}
    for day, nutrients, _ in rows:
        totals = days.setdefault(day, {})
        for key, amount in nutrients.items():
            totals[key] = totals.get(key, 0) + amount
    logged = {key for totals in days.values() for key in totals}
    incomplete: set[str] = set()
    for _, nutrients, unsure in rows:
        incomplete |= (logged - nutrients.keys()) | (logged & set(unsure))
    return days, incomplete


@router.get("/trends")
def trends(
    start: date, end: date,
    nutrient: list[str] = Query(["energy", "protein", "carbs", "fat"], max_length=10),
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Each day's total of some nutrients, and the average of all of them.

    Averages only count days with something logged, so a day someone forgot
    doesn't pull them down.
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

    logged = list(totals.values())
    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    result = {
        "days": [
            {
                "day": day,
                "logged": day in totals,
                "nutrients": {key: totals[day].get(key, 0) for key in nutrient} if day in totals else {},
                "steps": steps.get(day),
                "active_kcal": active.get(day),
                "weight_kg": weights.get(day),
            }
            for day in days
        ],
        "days_logged": len(logged),
        "averages": {
            n.key: sum(t.get(n.key, 0) for t in logged) / len(logged)
            for n in NUTRIENTS if any(n.key in t for t in logged)
        },
        # Averages of these are probably too low
        "incomplete": sorted(incomplete),
        "targets": {
            key: {"target": t.target, "limit": t.limit} for key, t in targets_for(db, user, end, active_kcal=0).items()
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
    rows += [[day.isoformat(), *nutrient_cells(nutrients)] for day, nutrients in totals.items()]
    return csv_response(rows, "days.csv")
