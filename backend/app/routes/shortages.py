"""What someone is short on, and what would help."""
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..security import current_user
from ..shortages import describe_portion, look_back, overview, suggest

router = APIRouter(prefix="/api/shortages", tags=["shortages"])


@router.get("")
def shortages(
    today: date, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """The nutrients someone has had too little of lately, and foods that have them."""
    result = overview(db, user, today)
    db.commit()
    return result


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
