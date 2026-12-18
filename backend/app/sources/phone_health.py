"""
Reads steps, weight, active calories, and workouts sent by a phone.

Apple Health and Health Connect only share data with apps on the phone, so an
app there has to send it on. These formats are understood:

- Health Connect Webhook (Android): docs/webhook.md in
  https://github.com/mcnaveen/health-connect-webhook
- Health Auto Export (iPhone): its JSON format
- Smidgen's own iPhone app, in ios/
- A short one for an Apple Shortcut or a script, with a day's totals:
  {"date": "2026-12-18", "steps": 8234, "active_calories": 410, "weight": 181.2, "weight_unit": "lb"}
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

KJ_PER_KCAL = 4.184
KG_PER_LB = 0.45359237


class UnknownFormat(ValueError):
    """The data isn't in a format this module knows."""


@dataclass
class Sample:
    metric: str                 # "steps", "active_energy" (kcal), or "weight" (kg)
    external_id: str
    day: date
    start_at: datetime          # UTC, without a time zone, like everything in the database
    end_at: datetime
    value: float
    source: Optional[str] = None


@dataclass
class WorkoutRecord:
    external_id: str
    day: date
    name: str
    start_at: datetime
    end_at: datetime
    energy_kcal: Optional[float] = None
    distance_m: Optional[float] = None
    source: Optional[str] = None


@dataclass
class Delivery:
    """What one message from a phone held."""
    samples: list[Sample] = field(default_factory=list)
    workouts: list[WorkoutRecord] = field(default_factory=list)
    # IDs of things that were deleted on the phone
    deleted: list[str] = field(default_factory=list)


# --- Times ---

# iPhones set to a 12-hour clock write "2026-12-18 3:04:05 PM -0500", sometimes
# with a special space before PM
_TIME_FORMATS = ("%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %I:%M:%S %p %z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %I:%M:%S %p")


@dataclass
class Moment:
    utc: datetime
    local: datetime


def parse_time(text: Any, home: ZoneInfo) -> Optional[Moment]:
    """
    A time from a phone, in UTC and in local time.

    A time with an offset was written where the phone was, so that's its local
    time, even away from home. A time in UTC says nothing about where, so it's
    taken to be at home.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    text = re.sub(r"[\u202f\u00a0]", " ", text.strip())
    parsed = None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        for pattern in _TIME_FORMATS:
            try:
                parsed = datetime.strptime(text, pattern)
                break
            except ValueError:
                continue
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=home)
    local = parsed if parsed.utcoffset() else parsed.astimezone(home)
    return Moment(parsed.astimezone(timezone.utc).replace(tzinfo=None), local)


def number(value: Any) -> Optional[float]:
    """A number, also from text such as "8,234"."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.replace(",", "").strip()
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if 0 <= result < 1e9 else None


def to_kcal(value: float, unit: Optional[str]) -> float:
    return value / KJ_PER_KCAL if (unit or "").lower() in ("kj", "kilojoules") else value


def to_kg(value: float, unit: Optional[str]) -> float:
    return value * KG_PER_LB if (unit or "").lower() in ("lb", "lbs", "pounds") else value


def to_meters(value: float, unit: Optional[str]) -> float:
    return value * {"km": 1000, "mi": 1609.344, "ft": 0.3048, "yd": 0.9144}.get((unit or "m").lower(), 1)


# --- Health Connect Webhook ---

# Health Connect's numbers for workout types. The app sends the number as text.
# https://developer.android.com/reference/kotlin/androidx/health/connect/client/records/ExerciseSessionRecord
_HEALTH_CONNECT_WORKOUTS = {
    "0": "Workout", "2": "Badminton", "4": "Baseball", "5": "Basketball", "8": "Biking", "9": "Stationary biking",
    "10": "Boot camp", "11": "Boxing", "13": "Calisthenics", "14": "Cricket", "16": "Dancing", "25": "Elliptical",
    "26": "Exercise class", "27": "Fencing", "28": "American football", "29": "Australian football",
    "31": "Frisbee", "32": "Golf", "33": "Guided breathing", "34": "Gymnastics", "35": "Handball",
    "36": "Interval training", "37": "Hiking", "38": "Ice hockey", "39": "Ice skating", "44": "Martial arts",
    "46": "Paddling", "47": "Paragliding", "48": "Pilates", "50": "Racquetball", "51": "Rock climbing",
    "52": "Roller hockey", "53": "Rowing", "54": "Rowing machine", "55": "Rugby", "56": "Running",
    "57": "Treadmill running", "58": "Sailing", "59": "Scuba diving", "60": "Skating", "61": "Skiing",
    "62": "Snowboarding", "63": "Snowshoeing", "64": "Soccer", "65": "Softball", "66": "Squash",
    "68": "Stair climbing", "69": "Stair machine", "70": "Strength training", "71": "Stretching", "72": "Surfing",
    "73": "Open water swimming", "74": "Pool swimming", "75": "Table tennis", "76": "Tennis", "78": "Volleyball",
    "79": "Walking", "80": "Water polo", "81": "Weightlifting", "82": "Wheelchair", "83": "Yoga",
}


def _records(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = data.get(key)
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _record_id(record: dict[str, Any]) -> Optional[str]:
    metadata = record.get("metadata")
    return str(metadata["id"]) if isinstance(metadata, dict) and metadata.get("id") else None


def _record_source(record: dict[str, Any]) -> Optional[str]:
    metadata = record.get("metadata")
    return str(metadata["data_origin"])[:200] if isinstance(metadata, dict) and metadata.get("data_origin") else None


def read_health_connect(data: dict[str, Any], home: ZoneInfo) -> Delivery:
    delivery = Delivery()
    for key, metric, amount in (("steps", "steps", "count"), ("active_calories", "active_energy", "calories")):
        for record in _records(data, key):
            start, value = parse_time(record.get("start_time"), home), number(record.get(amount))
            if start is None or value is None:
                continue
            end = parse_time(record.get("end_time"), home) or start
            delivery.samples.append(Sample(
                metric, _record_id(record) or f"hc:{start.utc.isoformat()}", start.local.date(),
                start.utc, end.utc, value, _record_source(record),
            ))
    for record in _records(data, "weight"):
        at, value = parse_time(record.get("time"), home), number(record.get("kilograms"))
        if at and value:
            delivery.samples.append(Sample(
                "weight", _record_id(record) or f"hc:{at.utc.isoformat()}", at.local.date(),
                at.utc, at.utc, value, _record_source(record),
            ))
    for record in _records(data, "exercise"):
        start, end = parse_time(record.get("start_time"), home), parse_time(record.get("end_time"), home)
        if start is None or end is None:
            continue
        kind = str(record.get("type") or "0")
        delivery.workouts.append(WorkoutRecord(
            _record_id(record) or f"hc:{start.utc.isoformat()}", start.local.date(),
            _HEALTH_CONNECT_WORKOUTS.get(kind, "Workout" if kind.isdigit() else kind.replace("_", " ").capitalize()),
            start.utc, end.utc, distance_m=number(record.get("distance_meters")), source=_record_source(record),
        ))
    delivery.deleted = [str(record["id"]) for record in _records(data, "deleted") if record.get("id")]
    return delivery


# --- Health Auto Export ---

_AUTO_EXPORT_METRICS = {
    "step_count": "steps",
    "active_energy": "active_energy",
    "weight_body_mass": "weight",
    "body_mass": "weight",
}


def _quantity(value: Any) -> tuple[Optional[float], Optional[str]]:
    """The amount and unit in {"qty": 226.2, "units": "kJ"}."""
    if isinstance(value, dict):
        return number(value.get("qty")), value.get("units")
    return None, None


def read_auto_export(data: dict[str, Any], home: ZoneInfo) -> Delivery:
    delivery = Delivery()
    for item in _records(data, "metrics"):
        metric = _AUTO_EXPORT_METRICS.get(str(item.get("name")))
        if metric is None:
            continue
        points = []
        for point in _records(item, "data"):
            at, value = parse_time(point.get("date"), home), number(point.get("qty"))
            if at is not None and value is not None:
                points.append((at, value, point.get("source")))
        # The app can add up whole days, which it dates at midnight
        whole_days = metric != "weight" and bool(points) and all(p[0].local.time() == time() for p in points)
        for at, value, source in points:
            if metric == "active_energy":
                value = to_kcal(value, item.get("units"))
            elif metric == "weight":
                value = to_kg(value, item.get("units"))
            if metric == "weight" and not value:
                continue
            delivery.samples.append(Sample(
                metric, f"hae:{at.utc.isoformat()}", at.local.date(), at.utc,
                at.utc + timedelta(days=1) if whole_days else at.utc, value, str(source)[:200] if source else None,
            ))
    for item in _records(data, "workouts"):
        start, end = parse_time(item.get("start"), home), parse_time(item.get("end"), home)
        if start is None or end is None:
            continue
        energy, unit = _quantity(item.get("activeEnergyBurned"))
        if energy is None:
            energy, unit = _quantity(item.get("activeEnergy"))
        distance, distance_unit = _quantity(item.get("distance"))
        delivery.workouts.append(WorkoutRecord(
            str(item.get("id") or f"hae:{start.utc.isoformat()}"), start.local.date(),
            str(item.get("name") or "Workout")[:200], start.utc, end.utc,
            to_kcal(energy, unit) if energy is not None else None,
            to_meters(distance, distance_unit) if distance is not None else None,
        ))
    return delivery


# --- A day's totals ---

def whole_day(metric: str, day: date, value: float, home: ZoneInfo, source: str) -> Sample:
    """A day's total. A full 24 hours marks it as one. There's one for each day, so sending it again replaces it."""
    start = datetime.combine(day, time(), home).astimezone(timezone.utc).replace(tzinfo=None)
    return Sample(metric, f"day:{day.isoformat()}", day, start, start + timedelta(hours=24), value, source)


def read_day_totals(data: dict[str, Any], home: ZoneInfo, now: datetime) -> Delivery:
    """The short format. Sending the same day again replaces what was there."""
    text = data.get("date")
    if text:
        at = parse_time(text, home)
        if at is None:
            raise UnknownFormat("The date isn't right. Write it like 2026-12-18.")
        # A plain date has no time zone to convert
        day = date.fromisoformat(text.strip()) if re.fullmatch(r"\s*\d{4}-\d\d-\d\d\s*", text) else at.local.date()
    else:
        day = now.astimezone(home).date()

    delivery = Delivery()
    for key, metric in (("steps", "steps"), ("active_calories", "active_energy"), ("weight", "weight")):
        value = number(data.get(key))
        if value is None:
            continue
        if metric == "weight" and not value:
            continue
        sample = whole_day(metric, day, value, home, "Shortcut")
        if metric == "weight":
            sample.value, sample.end_at = to_kg(value, data.get("weight_unit")), sample.start_at
        delivery.samples.append(sample)
    return delivery


# --- Smidgen's iPhone app ---

def read_iphone_app(data: dict[str, Any], home: ZoneInfo) -> Delivery:
    """
    Totals for days, which Apple Health has already added up without counting
    the same steps twice, and each weight and workout with the ID it has there:

    {"days": [{"date": "2026-12-18", "steps": 8234, "active_calories": 410}],
     "weights": [{"id": "5F…", "time": "2026-12-18T07:12:00-05:00", "kg": 82.2}],
     "workouts": [{"id": "A1…", "name": "Running", "start": "…", "end": "…", "active_calories": 320, "meters": 5012}],
     "deleted": ["0C…"]}
    """
    delivery = Delivery()
    for item in _records(data, "days"):
        try:
            day = date.fromisoformat(str(item.get("date")))
        except ValueError:
            continue
        for key, metric in (("steps", "steps"), ("active_calories", "active_energy")):
            value = number(item.get(key))
            if value is not None:
                delivery.samples.append(whole_day(metric, day, value, home, "Apple Health"))
    for item in _records(data, "weights"):
        at, value = parse_time(item.get("time"), home), number(item.get("kg"))
        if at and value and item.get("id"):
            delivery.samples.append(Sample(
                "weight", str(item["id"]), at.local.date(), at.utc, at.utc, value, "Apple Health",
            ))
    for item in _records(data, "workouts"):
        start, end = parse_time(item.get("start"), home), parse_time(item.get("end"), home)
        if start and end and item.get("id"):
            delivery.workouts.append(WorkoutRecord(
                str(item["id"]), start.local.date(), str(item.get("name") or "Workout")[:200], start.utc, end.utc,
                number(item.get("active_calories")), number(item.get("meters")), "Apple Health",
            ))
    if isinstance(data.get("deleted"), list):
        delivery.deleted = [str(external_id) for external_id in data["deleted"]]
    return delivery


def zone(name: str) -> ZoneInfo:
    """A time zone by its name, or UTC if there's no such time zone."""
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        return ZoneInfo("UTC")


def read(data: Any, timezone_name: str, now: Optional[datetime] = None) -> Delivery:
    """Read a message in any of the formats above."""
    home = zone(timezone_name)
    if not isinstance(data, dict):
        raise UnknownFormat("Send a JSON object.")
    if isinstance(data.get("data"), dict):
        return read_auto_export(data["data"], home)
    if isinstance(data.get("days"), list):
        return read_iphone_app(data, home)
    if any(key in data and not isinstance(data[key], list) for key in ("steps", "active_calories", "weight")):
        return read_day_totals(data, home, now or datetime.now(timezone.utc))
    if "app_version" in data or any(isinstance(data.get(key), list) for key in (
        "steps", "active_calories", "weight", "exercise", "deleted"
    )):
        return read_health_connect(data, home)
    raise UnknownFormat("This isn't in a format the app knows. See docs/phone-health.md.")
