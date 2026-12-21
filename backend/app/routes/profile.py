"""Someone's profile and daily targets."""
from dataclasses import asdict
from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..diets import AVOIDABLE
from ..models import TargetOverride, User, UserProfile
from ..nutrients import BY_KEY, NUTRIENTS
from ..profiles import for_calculation, get_overrides, get_profile, phone_weight, targets_for
from ..schemas import DietChange, ProfileChange, TargetChange
from ..security import current_user
from ..targets import ADULT_AGE, MIN_AGE, age_on, calculate_targets, estimate_energy

router = APIRouter(prefix="/api", tags=["profile"])

FIELDS = tuple(ProfileChange.model_fields)


def describe_profile(db: Session, row: UserProfile, day: date) -> dict[str, Any]:
    """A profile with the calories worked out from it."""
    profile = for_calculation(db, row, day)
    usable = profile.is_complete and age_on(profile.birth_date, day) >= MIN_AGE
    return {
        **{name: getattr(row, name) for name in FIELDS},
        "phone_weight_kg": phone_weight(db, row.user_id, day),
        "energy": asdict(estimate_energy(profile, day)) if usable else None,
    }


def check_profile(body: ProfileChange, day: date) -> None:
    if body.birth_date is None:
        return
    age = age_on(body.birth_date, day)
    if age < MIN_AGE or age > 120:
        raise HTTPException(422, f"Check the birth date. The recommended amounts start at age {MIN_AGE}.")
    if body.life_stage != "none" and not (body.sex == "female" and ADULT_AGE <= age <= 50):
        raise HTTPException(422, "The amounts for pregnancy and breastfeeding are for women from 19 to 50.")


@router.get("/profile")
def read_profile(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    row = get_profile(db, user)
    db.commit()
    return describe_profile(db, row, date.today())


@router.put("/profile")
def change_profile(
    body: ProfileChange, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    check_profile(body, date.today())
    row = get_profile(db, user)
    for name, value in body.model_dump().items():
        setattr(row, name, value)
    row.welcomed = True
    db.commit()
    return describe_profile(db, row, date.today())


@router.post("/profile/preview")
def preview_profile(
    body: ProfileChange, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """The targets a profile would give, without saving it."""
    today = date.today()
    check_profile(body, today)
    profile = for_calculation(db, UserProfile(user_id=user.id, **body.model_dump()), today)
    targets = calculate_targets(profile, today, overrides=get_overrides(db, user.id))
    return {
        "energy": asdict(estimate_energy(profile, today)) if profile.is_complete else None,
        "targets": {
            key: {"target": targets[key].target, "limit": targets[key].limit}
            for key in ("energy", "protein", "carbs", "fat", "fiber")
        },
    }


@router.get("/targets")
def read_targets(
    day: Optional[date] = None, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    """Every nutrient's target, with what it would be if it weren't set by hand."""
    day = day or date.today()
    targets = targets_for(db, user, day)
    # Some follow from the calories, also when those were set by hand
    calculated = targets_for(db, user, day, only={"energy"})
    calculated["energy"] = targets_for(db, user, day, only=set())["energy"]
    db.commit()
    return [
        {
            **asdict(targets[n.key]),
            "calculated": {
                name: getattr(calculated[n.key], name) for name in ("target", "limit", "supplement_limit")
            },
        }
        for n in NUTRIENTS
    ]


@router.put("/targets/{nutrient}", status_code=204)
def set_target(
    nutrient: str, body: TargetChange, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    if nutrient not in BY_KEY:
        raise HTTPException(404, "There's no nutrient by that name.")
    if nutrient == "energy" and not body.target:
        raise HTTPException(422, "Enter a calorie target.")
    db.merge(TargetOverride(user_id=user.id, nutrient=nutrient, target=body.target, limit=body.limit))
    db.commit()


@router.delete("/targets/{nutrient}", status_code=204)
def reset_target(nutrient: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    """Go back to the calculated target."""
    row = db.get(TargetOverride, (user.id, nutrient))
    if row:
        db.delete(row)
        db.commit()


@router.get("/diet")
def read_diet(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    """What someone doesn't eat, which suggestions leave out."""
    row = get_profile(db, user)
    db.commit()
    return {"diet": row.diet, "avoid": list(row.avoid), "words": list(row.avoid_words)}


@router.put("/diet")
def change_diet(body: DietChange, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    row = get_profile(db, user)
    row.diet = body.diet
    # In the order of the settings, once each
    row.avoid = [key for key in AVOIDABLE if key in body.avoid]
    row.avoid_words = body.words
    db.commit()
    return {"diet": row.diet, "avoid": list(row.avoid), "words": list(row.avoid_words)}
