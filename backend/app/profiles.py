"""Someone's profile, and the targets that follow from it."""
from datetime import date
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import HealthSample, TargetOverride, User, UserProfile
from .targets import Profile, Target, calculate_targets


def get_profile(db: Session, user: User) -> UserProfile:
    """Someone's profile. A new one is made the first time."""
    profile = db.get(UserProfile, user.id)
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    return profile


def get_overrides(db: Session, user_id: int) -> dict[str, tuple[Optional[float], Optional[float]]]:
    rows = db.scalars(select(TargetOverride).where(TargetOverride.user_id == user_id))
    return {row.nutrient: (row.target, row.limit) for row in rows}


def phone_weight(db: Session, user_id: int, day: date) -> Optional[float]:
    """The last weight a phone sent, up to a certain day."""
    return db.scalar(
        select(HealthSample.value)
        .where(HealthSample.user_id == user_id, HealthSample.metric == "weight", HealthSample.day <= day)
        .order_by(HealthSample.start_at.desc()).limit(1)
    )


def daily_totals(db: Session, user_id: int, metric: str, start: date, end: date) -> dict[date, float]:
    """
    Steps or active calories per day.

    Phones can be set to send a whole day as one reading, or many small ones.
    If a day has both (the setting changed, or a day was sent again), adding
    them would count it twice, so the larger of the two is used.
    """
    seconds = func.unixepoch(HealthSample.end_at) - func.unixepoch(HealthSample.start_at)
    rows = db.execute(
        select(HealthSample.day, HealthSample.value, seconds)
        .where(HealthSample.user_id == user_id, HealthSample.metric == metric, HealthSample.day.between(start, end))
    )
    whole_days: dict[date, float] = {}
    parts: dict[date, float] = {}
    for day, value, length in rows:
        if length >= 20 * 3600:
            whole_days[day] = max(whole_days.get(day, 0), value)
        else:
            parts[day] = parts.get(day, 0) + value
    return {day: max(whole_days.get(day, 0), parts.get(day, 0)) for day in whole_days.keys() | parts.keys()}


def for_calculation(db: Session, row: UserProfile, day: date) -> Profile:
    """A profile in the form the target calculations take, with the weight for that day."""
    weight = row.weight_kg
    if row.use_phone_weight:
        weight = phone_weight(db, row.user_id, day) or weight
    return Profile(
        sex=row.sex, birth_date=row.birth_date, height_cm=row.height_cm, weight_kg=weight,
        activity=row.activity, goal=row.goal, life_stage=row.life_stage,
        macros={"protein": row.protein_pct, "carbs": row.carbs_pct, "fat": row.fat_pct},
        use_phone_activity=row.use_phone_activity,
    )


def targets_for(
    db: Session, user: User, day: date, active_kcal: Optional[float] = None, only: Optional[set[str]] = None
) -> dict[str, Target]:
    """
    Someone's targets for a day, including the calories their phone says they
    burned. `only` leaves out what they set by hand for anything else.
    """
    row = get_profile(db, user)
    if row.use_phone_activity and active_kcal is None:
        active_kcal = daily_totals(db, user.id, "active_energy", day, day).get(day)
    overrides = get_overrides(db, user.id)
    if only is not None:
        overrides = {key: value for key, value in overrides.items() if key in only}
    return calculate_targets(for_calculation(db, row, day), day, active_kcal, overrides)
