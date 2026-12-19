"""
What the iPhone app puts into Apple Health: the food someone logged.

The app says which entries it has put there already, and this works out what's
new, what has changed, and what's gone. Doing that here keeps the app small.
That matters, because updating an app on a phone is more work than updating a
server, and this part can be tested without a phone.
"""
import secrets
from datetime import date, datetime, time, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .models import AppState, DiaryEntry
from .nutrients import NUTRIENTS

# The diary knows the day and the meal, but Apple Health wants a time
USUAL_TIMES = {
    "breakfast": time(8), "lunch": time(12, 30), "dinner": time(18, 30), "snacks": time(15, 30), "supplements": time(8),
}
# Between these hours, a meal was probably eaten around the time it was logged
LIKELY_HOURS = {
    "breakfast": (4, 11), "lunch": (11, 16), "dinner": (16, 24), "snacks": (0, 24), "supplements": (0, 24),
}


def eaten_at(entry: DiaryEntry, home: ZoneInfo) -> datetime:
    """When an entry was eaten, as far as anyone can tell, in UTC."""
    logged = entry.created_at.replace(tzinfo=timezone.utc).astimezone(home)
    first, last = LIKELY_HOURS[entry.meal]
    if logged.date() == entry.day and first <= logged.hour < last:
        return entry.created_at
    usual = datetime.combine(entry.day, USUAL_TIMES[entry.meal], home)
    return usual.astimezone(timezone.utc).replace(tzinfo=None)


def version_of(entry: DiaryEntry) -> int:
    """Goes up each time an entry changes."""
    return int(entry.updated_at.replace(tzinfo=timezone.utc).timestamp() * 1000)


def diary_id(db: Session, user_id: int) -> str:
    """
    Tells one person's diary on this server from every other.

    Every server numbers its entries from 1. Without this, the app would take
    entry 12 of a new server for entry 12 of the one before.
    """
    installation = db.get(AppState, "installation")
    if installation is None:
        installation = AppState(key="installation", value=secrets.token_hex(8))
        db.add(installation)
        db.flush()
    return f"{installation.value}-{user_id}"


def describe(entry: DiaryEntry, at: datetime) -> dict[str, Any]:
    return {
        "id": entry.id,
        "version": version_of(entry),
        "day": entry.day,
        "name": f"{entry.name} ({entry.brand})" if entry.brand else entry.name,
        "at": at.replace(microsecond=0, tzinfo=timezone.utc),
        "nutrients": entry.nutrients,
    }


def changes(
    db: Session, user_id: int, known: dict[int, int], since: date, home: ZoneInfo, now: Optional[datetime] = None,
) -> dict[str, list[Any]]:
    """What to take out of Apple Health and what to add, in that order, to match the diary."""
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    entries = db.scalars(
        select(DiaryEntry)
        .where(DiaryEntry.user_id == user_id, or_(DiaryEntry.day >= since, DiaryEntry.id.in_(known)))
        .order_by(DiaryEntry.day, DiaryEntry.id)
    )
    add, up_to_date = [], set()
    for entry in entries:
        at = eaten_at(entry, home)
        if at > now:
            # Planned for later. It's added once the time has come.
            continue
        if known.get(entry.id) == version_of(entry):
            up_to_date.add(entry.id)
        else:
            add.append(describe(entry, at))
    return {"remove": sorted(known.keys() - up_to_date), "add": add}


UNITS = {nutrient.key: nutrient.unit for nutrient in NUTRIENTS}
