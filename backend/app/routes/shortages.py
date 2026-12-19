"""What someone is short on, and what would help."""
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..security import current_user
from ..shortages import ENOUGH_DAYS, SHORT, describe_portion, look_back, suggest

router = APIRouter(prefix="/api/shortages", tags=["shortages"])


@router.get("")
def shortages(
    today: date, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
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
    db.commit()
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


@router.get("/{nutrient}")
def foods_for(
    nutrient: str, today: date, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    """Foods with a lot of one nutrient."""
    review = look_back(db, user, today)
    target = review.targets.get(nutrient)
    if target is None:
        raise HTTPException(404, "There's no nutrient by that name.")
    if not target.target:
        return []
    portions = suggest(db, user, today, review, {nutrient: target.target}, count=6)
    db.commit()
    return [describe_portion(portion, [nutrient], review.targets) for portion in portions]
