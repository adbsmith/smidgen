"""Health data from phones, and the tokens they send it with."""
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import apple_health
from ..db import get_db, utcnow
from ..models import ApiToken, HealthSample, User, Workout
from ..profiles import get_profile
from ..schemas import FoodQuestion, NewToken
from ..security import api_token, current_user, hash_token, new_api_token
from ..sources.phone_health import Delivery, UnknownFormat, read, zone

router = APIRouter(prefix="/api/health", tags=["phone"])


def summarize(delivery: Delivery) -> str:
    """What a delivery held, for people: "12 step counts, 1 weight"."""
    names = {
        "steps": ("step count", "step counts"),
        "active_energy": ("active calorie reading", "active calorie readings"),
        "weight": ("weight", "weights"),
    }
    counts = [(sum(s.metric == metric for s in delivery.samples), *forms) for metric, forms in names.items()]
    counts.append((len(delivery.workouts), "workout", "workouts"))
    parts = [f"{count} {one if count == 1 else many}" for count, one, many in counts if count]
    return ", ".join(parts) or "nothing the app uses"


def save(db: Session, user_id: int, delivery: Delivery) -> None:
    """Add what's new, and update anything that was sent before."""
    # If a message has the same thing twice, the last one counts
    samples = {(s.metric, s.external_id): s for s in delivery.samples}
    workouts = {w.external_id: w for w in delivery.workouts}

    ids = [external_id for _, external_id in samples]
    known = {}
    for start in range(0, len(ids), 500):
        for row in db.scalars(select(HealthSample).where(
            HealthSample.user_id == user_id, HealthSample.external_id.in_(ids[start:start + 500])
        )):
            known[row.metric, row.external_id] = row
    for key, sample in samples.items():
        row = known.get(key) or HealthSample(user_id=user_id, metric=sample.metric, external_id=sample.external_id)
        row.day, row.start_at, row.end_at = sample.day, sample.start_at, sample.end_at
        row.value, row.source = sample.value, sample.source
        db.add(row)

    known_workouts = {
        row.external_id: row for row in db.scalars(select(Workout).where(
            Workout.user_id == user_id, Workout.external_id.in_(list(workouts))
        ))
    }
    for external_id, workout in workouts.items():
        row = known_workouts.get(external_id) or Workout(user_id=user_id, external_id=external_id)
        row.day, row.name, row.start_at, row.end_at = workout.day, workout.name, workout.start_at, workout.end_at
        row.energy_kcal, row.distance_m, row.source = workout.energy_kcal, workout.distance_m, workout.source
        db.add(row)

    for start in range(0, len(delivery.deleted), 500):
        gone = delivery.deleted[start:start + 500]
        db.execute(delete(HealthSample).where(HealthSample.user_id == user_id, HealthSample.external_id.in_(gone)))
        db.execute(delete(Workout).where(Workout.user_id == user_id, Workout.external_id.in_(gone)))


@router.post("/import")
def receive(
    data: Any = Body(), token: ApiToken = Depends(api_token), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Take in data from a phone. Uses a token rather than a signed-in browser."""
    user = db.get(User, token.user_id)
    try:
        delivery = read(data, get_profile(db, user).timezone)
    except UnknownFormat as error:
        raise HTTPException(422, str(error)) from error
    save(db, user.id, delivery)
    token.last_used_at = utcnow()
    token.last_summary = summarize(delivery)
    db.commit()
    return {"received": token.last_summary}


@router.post("/food")
def food_for_apple_health(
    body: FoodQuestion, token: ApiToken = Depends(api_token), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """What the iPhone app has to take out of Apple Health and add to it, so that it matches the diary."""
    if not token.reads_diary:
        raise HTTPException(403, "This key can only send data. It can't read the diary.")
    diary = apple_health.diary_id(db, token.user_id)
    # What it knows about another diary says nothing about this one
    known = body.known if body.diary == diary else {}
    result = {
        "diary": diary, "units": apple_health.UNITS,
        **apple_health.changes(db, token.user_id, known, body.since, zone(body.timezone)),
    }
    db.commit()
    return result


def describe_token(token: ApiToken) -> dict[str, Any]:
    return {
        "id": token.id, "name": token.name, "created_at": token.created_at,
        "last_used_at": token.last_used_at, "last_summary": token.last_summary, "reads_diary": token.reads_diary,
    }


@router.get("/tokens")
def list_tokens(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    tokens = db.scalars(select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.created_at))
    return [describe_token(token) for token in tokens]


@router.post("/tokens", status_code=201)
def add_token(
    body: NewToken, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Make a token. This is the only time it's shown, because only a hash of it is kept."""
    secret = new_api_token()
    token = ApiToken(
        user_id=user.id, name=body.name, token_hash=hash_token(secret), reads_diary=body.reads_diary,
    )
    db.add(token)
    db.commit()
    return {**describe_token(token), "token": secret}


@router.delete("/tokens/{token_id}", status_code=204)
def delete_token(token_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    token = db.get(ApiToken, token_id)
    if token is None or token.user_id != user.id:
        raise HTTPException(404, "That token doesn't exist anymore.")
    db.delete(token)
    db.commit()
