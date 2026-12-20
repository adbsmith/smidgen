"""
Loads USDA FoodData Central's basic foods (SR Legacy and Foundation Foods),
and its survey foods, which have dishes and restaurant food.

USDA publishes them as zipped files, in the public domain. They're turned into
one compact file that ships with the app (app/data/usda_foods.json.gz), so a
new installation has its foods straight away. Without that file, the app
downloads the originals the first time it starts.

    python -m app.sources.usda build FILE.zip [FILE.zip ...]   make the compact file
    python -m app.sources.usda load [FILE.zip ...]             load foods into the database now
    python -m app.sources.usda check                           check that nothing the app needs is missing

Download page: https://fdc.nal.usda.gov/download-datasets
"""
import csv
import gzip
import io
import itertools
import json
import logging
import re
import sys
import tempfile
import threading
import time
import zipfile
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, Optional

import httpx2
from sqlalchemy import delete, insert, select, update
from sqlalchemy.orm import Session

from .. import __version__, db
from ..foods import bring_up_to_date, find_unit
from ..models import AppState, Food, Serving
from ..nutrients import EPA_AND_DHA, NUTRIENTS, OMEGA_3, OMEGA_6, clean, convert_mass
from ..search import COMMON_FOODS, normalize, rank_foods, words
from . import survey

logger = logging.getLogger(__name__)

DATA = Path(__file__).parent.parent / "data"
BUNDLE = DATA / "usda_foods.json.gz"
ALIASES = DATA / "food_aliases.json"
HELPFUL_FOODS = DATA / "helpful_foods.json"

BASE_URL = "https://fdc.nal.usda.gov/fdc-datasets/"
DOWNLOADS = (
    "FoodData_Central_sr_legacy_food_csv_2018-04.zip",
    "FoodData_Central_foundation_food_csv_2026-10-29.zip",
    # As CSV, this one is 200 MB, with most of FoodData Central's other files in it
    "FoodData_Central_survey_food_json_2024-10-31.zip",
)
# How many minutes to wait before asking again for what didn't come. The last one repeats.
ASK_AGAIN_AFTER = (1, 5, 30, 120, 360)

# Goes up when the app starts to read more from the same files. Servers that have them then load them again.
EDITION = 2

DATASETS = {"sr_legacy_food": "sr", "foundation_food": "foundation", "survey_fndds_food": "survey"}
# The files that link each food to its NDB number, which stays the same from
# one release to the next. FoodData Central's own IDs don't.
NDB_FILES = ("sr_legacy_food.csv", "foundation_food.csv")

# Every food can already be logged by weight in these
WEIGHT_UNITS = {"oz", "ounce", "lb", "pound", "g", "gram", "grams", "kg"}
UNIT_NAMES = {"racc": "standard serving", "nlea serving": "standard serving", "tablespoon": "tbsp", "teaspoon": "tsp"}
UNDETERMINED_UNIT = "9999"


# --- Reading USDA's files ---

def _rows(archive: zipfile.ZipFile, name: str) -> Iterator[dict[str, str]]:
    """The rows of one CSV file, wherever it is in the zip. Nothing if it isn't there."""
    for member in archive.namelist():
        # Zips made on Windows may have the wrong kind of slash
        if re.split(r"[/\\]", member)[-1].lower() == name:
            with archive.open(member) as raw:
                yield from csv.DictReader(io.TextIOWrapper(raw, "utf-8-sig", newline=""))
            return


def _number(text: Optional[str]) -> Optional[float]:
    try:
        return float(text) if text else None
    except ValueError:
        return None


def _nutrient_number(text: str) -> str:
    """Nutrient numbers as text, without a pointless ".0": "208", "269.3"."""
    return text[:-2] if text.endswith(".0") else text


def to_nutrients(amounts: dict[str, float]) -> dict[str, float]:
    """Turn {USDA nutrient number: amount} into the app's nutrients."""
    def first(numbers: Iterable[str]) -> Optional[float]:
        return next((amounts[n] for n in numbers if n in amounts), None)

    result = {}
    for nutrient in NUTRIENTS:
        amount = first(nutrient.usda)
        if amount is not None:
            # Carbohydrate is worked out by subtraction, so it can come out just below zero
            result[nutrient.key] = max(amount, 0.0)

    # Older entries only give vitamin D in IU
    if "vitamin_d" not in result and "324" in amounts:
        result["vitamin_d"] = amounts["324"] * 0.025

    for key, acids in (("omega_3", OMEGA_3), ("omega_6", OMEGA_6)):
        # Only with the main acid (ALA or linoleic), or the total would be far too low
        if first(acids[0]) is not None:
            result[key] = sum(first(numbers) or 0 for numbers in acids)
    if all(number in amounts for number in EPA_AND_DHA):
        result["epa_dha"] = convert_mass(sum(amounts[number] for number in EPA_AND_DHA), "g", "mg")
    return clean(result)


def _tidy_label(text: str) -> str:
    """
    Make a measure read well after an amount.

    "serving 1/2 cup" would turn into "1 serving 1/2 cup", so what it comes to
    goes in parentheses.
    """
    text = re.sub(r"\(\s+|\s+\)", lambda found: found.group().strip(), text)
    text = re.sub(r"^([A-Za-z]+) 1$", r"\1", text)
    return re.sub(r"^([A-Za-z]+) (\d[^()]*)$", r"\1 (\2)", text)


def _serving(row: dict[str, str], units: dict[str, str]) -> Optional[dict[str, Any]]:
    """One household measure, with the weight of a single one."""
    grams = _number(row.get("gram_weight"))
    amount = _number(row.get("amount")) or 1
    if not grams or grams <= 0:
        return None

    unit = units.get(row.get("measure_unit_id", ""), "")
    details = [row.get("portion_description") or "", row.get("modifier") or ""]
    if row.get("measure_unit_id") == UNDETERMINED_UNIT or unit == "undetermined":
        unit = ""
    parts = [UNIT_NAMES.get(part.strip().lower(), part.strip()) for part in [unit, *details] if part.strip()]
    label = _tidy_label(", ".join(dict.fromkeys(parts)))
    if label.lower() == "oz" and amount != 1:
        # "3 oz" is how the USDA gives a serving of meat, so keep it as one
        return {"label": f"{amount:g} oz", "grams": round(grams, 3)}
    if not label or label.lower() in WEIGHT_UNITS:
        return None
    serving: dict[str, Any] = {"label": label, "grams": round(grams / amount, 3)}
    if amount != 1:
        serving["amount"] = amount
    return serving


def _priority(label: str, food_name: str) -> int:
    """Where a measure goes in the list. The first is the one suggested when logging."""
    parts = words(label)
    if {"yield", "refuse", "eaten"} & set(parts):
        # Amounts for working out what's left of raw meat, or bread without its crust
        return 9
    if food_name.startswith("Egg,"):
        # Recipes and cartons mean large eggs
        return 0 if label == "large" else 2
    if parts[:1] == ["medium"]:
        return 0
    if "medium" in parts and not {"head", "bunch", "cup", "slice", "wedge", "leaf", "strip"} & set(parts):
        return 1
    # Nobody has an ounce of coffee
    return 3 if label == "fl oz" else 2


def _tidy_servings(food: dict[str, Any]) -> list[dict[str, Any]]:
    """Put the likeliest measure first, and leave out repeats such as "clove" and "cloves"."""
    result: list[dict[str, Any]] = []
    for serving in sorted(food["servings"], key=lambda s: _priority(s["label"], food["name"])):
        name = normalize(serving["label"])
        if any(normalize(s["label"]) == name and abs(s["grams"] / serving["grams"] - 1) < 0.1 for s in result):
            continue
        if serving["label"] == "fl oz" and not result:
            serving["amount"] = 8
        result.append(serving)
    return result


def read_zip(path: Path) -> list[dict[str, Any]]:
    """Read the foods in one of USDA's downloads."""
    kinds: Counter[str] = Counter()
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if in_json := next((name for name in names if name.endswith(".json")), None):
            with archive.open(in_json) as file:
                foods = list(survey.read_foods(file))
        else:
            foods = _read_tables(archive, kinds)

    result = []
    for food in foods:
        food["nutrients"] = to_nutrients(food.pop("amounts"))
        # Without calories there's nothing useful to log
        if "energy" in food["nutrients"]:
            result.append(food)
    if not result:
        # Most likely, the layout of the files has changed
        logger.warning(
            "Found no foods in %s (%s bytes). It has %s. food.csv lists %s. Foods with an NDB number: %s",
            path.name, path.stat().st_size, ", ".join(names) or "no files", dict(kinds) or "nothing", len(foods),
        )
    return result


def read_files(paths: Iterable[Path]) -> list[dict[str, Any]]:
    """The foods in several downloads"""
    return without_repeats([food for path in paths for food in read_zip(path)])


def without_repeats(foods: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Leave out the survey's version of a food that another file has, with more nutrients."""
    def in_survey(food: dict[str, Any]) -> bool:
        return food["ref"].startswith("survey:")

    def what(food: dict[str, Any]) -> frozenset[str]:
        # "Banana, raw" is the same as "Bananas, raw"
        return frozenset(normalize(food["name"]).split())

    others = {what(food) for food in foods if not in_survey(food)}
    return [
        # The survey's "Big Mac (McDonalds)" is easier to find than "McDONALD'S, BIG MAC"
        food for food in foods if not in_survey(food) or "(" in food["name"] or what(food) not in others
    ]


def _read_tables(archive: zipfile.ZipFile, kinds: Counter[str]) -> list[dict[str, Any]]:
    """The foods in a set of CSV files. Counts the kinds of food that food.csv lists."""
    categories = {row["id"]: row["description"] for row in _rows(archive, "food_category.csv")}
    numbers = {
        row["id"]: _nutrient_number(row["nutrient_nbr"])
        for row in _rows(archive, "nutrient.csv") if row.get("nutrient_nbr")
    }
    units = {row["id"]: row["name"] for row in _rows(archive, "measure_unit.csv")}
    ndb = {row["fdc_id"]: row["NDB_number"] for name in NDB_FILES for row in _rows(archive, name)}

    foods: dict[str, dict[str, Any]] = {}
    for row in _rows(archive, "food.csv"):
        kinds[row["data_type"]] += 1
        dataset = DATASETS.get(row["data_type"])
        # Foundation Foods also lists the samples each food was measured from
        if dataset and row["fdc_id"] in ndb:
            foods[row["fdc_id"]] = {
                "ref": f"{dataset}:{ndb[row['fdc_id']]}",
                "name": row["description"].strip(),
                "category": categories.get(row["food_category_id"]),
                "amounts": {},
                "servings": [],
            }

    for row in _rows(archive, "food_nutrient.csv"):
        food = foods.get(row["fdc_id"])
        amount = _number(row["amount"])
        if food is not None and amount is not None and row["nutrient_id"] in numbers:
            food["amounts"][numbers[row["nutrient_id"]]] = amount

    for row in sorted(_rows(archive, "food_portion.csv"), key=lambda r: _number(r.get("seq_num")) or 0):
        food = foods.get(row["fdc_id"])
        serving = _serving(row, units) if food is not None else None
        if serving and serving["label"] not in {s["label"] for s in food["servings"]}:
            food["servings"].append(serving)

    for food in foods.values():
        food["servings"] = _tidy_servings(food)
    return list(foods.values())


# --- The compact file ---

def build_bundle(zips: list[Path], out: Optional[Path] = None) -> int:
    """Make the file that ships with the app. Returns how many foods are in it."""
    foods = sorted(read_files(zips), key=lambda food: food["ref"])
    contents = {"version": version_of(zips), "foods": foods}
    out = out or BUNDLE
    out.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(contents, ensure_ascii=False, separators=(",", ":")).encode()
    # mtime=0, so building from the same files gives the same bytes
    out.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))
    return len(foods)


def read_bundle(path: Optional[Path] = None) -> dict[str, Any]:
    return json.loads(gzip.decompress((path or BUNDLE).read_bytes()))


class Incomplete(Exception):
    """USDA sent something other than the whole file."""


def check_complete(name: str, path: Path) -> None:
    """
    Make sure a download has everything the app reads.

    In December 2026, some of USDA's servers had a copy of Foundation Foods
    without its largest files, food.csv among them.
    """
    try:
        with zipfile.ZipFile(path) as archive:
            names = {re.split(r"[/\\]", member)[-1].lower() for member in archive.namelist()}
            if any(name.endswith(".json") for name in names):
                return
    except zipfile.BadZipFile as error:
        raise Incomplete(f"{name} isn't a zip file") from error
    missing = {"food.csv", "food_nutrient.csv", "food_portion.csv", "nutrient.csv"} - names
    if missing or not names & set(NDB_FILES):
        raise Incomplete(f"{name} has no {min(missing, default='list of NDB numbers')}")


def _fetch(name: str, path: Path) -> None:
    """Download one file, asking again a few times if something goes wrong on the way."""
    headers = {"User-Agent": f"smidgen/{__version__}"}
    # Only a whole file gets the real name
    part = path.with_suffix(".part")
    for wait in (1, 2, 4, 8, None):
        try:
            # A new connection each time, which may lead to another of their servers
            with (
                httpx2.Client(timeout=60, follow_redirects=True, headers=headers) as client,
                client.stream("GET", BASE_URL + name) as response,
                part.open("wb") as file,
            ):
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    file.write(chunk)
            check_complete(name, part)
            part.rename(path)
            return
        except (Incomplete, httpx2.HTTPError) as problem:
            refused = isinstance(problem, httpx2.HTTPStatusError) and problem.response.status_code < 500
            if wait is None or refused:
                raise
            logger.info("Asking the USDA again: %s", problem)
            time.sleep(wait)


def download(folder: Path) -> list[Path]:
    """Fetch those of USDA's files that aren't in the folder yet. They're about 15 MB together."""
    paths = []
    for name in DOWNLOADS:
        path = folder / name
        try:
            if not path.exists():
                _fetch(name, path)
        except (Incomplete, httpx2.HTTPError) as problem:
            # SR Legacy, which comes first, has most of what people cook with. The
            # app works without the others, and asks for them again later.
            if not paths:
                raise
            logger.warning("Going on without %s: %s", name, problem)
            continue
        paths.append(path)
    return paths


# --- Loading into the database ---

def _aliases() -> dict[str, str]:
    return json.loads(ALIASES.read_text()) if ALIASES.exists() else {}


def load_foods(session: Session, foods: list[dict[str, Any]], version: str) -> int:
    """
    Add or update USDA foods, and hide ones that are no longer in the data.

    Foods keep their database ID, so recipes and diaries that use them stay
    linked. Diaries keep the amounts they were logged with, and only get what
    the app didn't read from USDA's files before.
    """
    aliases = _aliases()
    existing = dict(session.execute(select(Food.source_ref, Food.id).where(Food.source == "usda")).all())

    new, changed = [], []
    for food in foods:
        values = {
            "name": food["name"],
            "category": food["category"],
            "aliases": aliases.get(food["ref"], food.get("aliases")),
            "nutrients": food["nutrients"],
            "hidden": False,
        }
        if food["ref"] in existing:
            changed.append({"id": existing[food["ref"]], **values})
        else:
            new.append({"source": "usda", "source_ref": food["ref"], "base_unit": "g", "incomplete": [], **values})

    if new:
        session.execute(insert(Food), new)
    if changed:
        session.execute(update(Food), changed)

    ids = dict(session.execute(select(Food.source_ref, Food.id).where(Food.source == "usda")).all())
    gone = set(ids) - {food["ref"] for food in foods}
    if gone:
        session.execute(
            update(Food).where(Food.source == "usda", Food.source_ref.in_(gone)).values(hidden=True)
            .execution_options(synchronize_session=False)
        )

    session.execute(delete(Serving).where(
        Serving.food_id.in_(select(Food.id).where(Food.source == "usda", Food.hidden.is_(False)))
    ).execution_options(synchronize_session=False))
    servings = [
        {
            "food_id": ids[food["ref"]],
            "label": serving["label"],
            "grams": serving["grams"],
            "default_amount": serving.get("amount", 1),
            "position": position,
        }
        for food in foods for position, serving in enumerate(food["servings"])
    ]
    if servings:
        session.execute(insert(Serving), servings)
    session.expire_all()
    bring_up_to_date(session)

    set_state(session, "usda_foods", {"status": "ready", "version": version, "edition": EDITION, "count": len(foods)})
    session.commit()
    return len(foods)


def version_of(files: Iterable[str | Path]) -> str:
    return "+".join(Path(file).stem for file in files)


def set_state(session: Session, key: str, value: Any) -> None:
    session.merge(AppState(key=key, value=value))


def foods_state(session: Session) -> dict[str, Any]:
    """Whether the USDA foods are there yet: "missing", "loading", "ready", or "failed"."""
    state = session.get(AppState, "usda_foods")
    return state.value if state else {"status": "missing"}


def ensure_loaded(folder: Optional[Path] = None) -> bool:
    """
    Load the foods if this database doesn't have them, or has others than this version of the app uses.

    Returns whether they're all there now. The folder keeps what did come, so the
    next try only asks for the rest.
    """
    if folder is None:
        with tempfile.TemporaryDirectory() as temporary:
            return ensure_loaded(Path(temporary))

    def has(version: str) -> bool:
        return (state.get("status"), state.get("version"), state.get("edition", 1)) == ("ready", version, EDITION)

    def would_lose_some(version: str) -> bool:
        return not set(state.get("version", "").split("+")) <= set(version.split("+"))

    with db.SessionLocal() as session:
        state = foods_state(session)
        try:
            if BUNDLE.exists():
                bundle = read_bundle()
                if has(bundle["version"]):
                    return True
                foods, version, complete = bundle["foods"], bundle["version"], True
            else:
                if state.get("status") != "ready":
                    set_state(session, "usda_foods", {"status": "loading"})
                    session.commit()
                elif has(version_of(DOWNLOADS)) or state.get("by_hand"):
                    if state.get("edition", 1) < EDITION:
                        logger.info("This version reads more from the USDA's files. Load yours again to have it.")
                    return True
                logger.info("Downloading the USDA food data")
                paths = download(folder)
                version = version_of(paths)
                complete = version == version_of(DOWNLOADS)
                if state.get("status") == "ready" and not complete and (has(version) or would_lose_some(version)):
                    # What's there is at least as good
                    return False
                foods = read_files(paths)
            count = load_foods(session, foods, version)
            logger.info("Loaded %s USDA foods", count)
            return complete
        except Exception as error:
            session.rollback()
            if isinstance(error, (httpx2.HTTPError, Incomplete)):
                logger.error("Couldn't download the USDA foods: %s", error)
            else:
                logger.exception("Couldn't load the USDA foods")
            if state.get("status") != "ready":
                set_state(session, "usda_foods", {"status": "failed"})
                session.commit()
            return False


_loading = threading.Lock()
_ask_now = threading.Event()


def keep_loading() -> None:
    """Load the foods. If some don't come, ask for them again later, until they're all there."""
    if not _loading.acquire(blocking=False):
        # Something else is at it already, and may be waiting for the next try
        _ask_now.set()
        return
    try:
        _ask_now.clear()
        with tempfile.TemporaryDirectory() as folder:
            for minutes in itertools.chain(ASK_AGAIN_AFTER, itertools.repeat(ASK_AGAIN_AFTER[-1])):
                if ensure_loaded(Path(folder)):
                    return
                logger.info("Asking the USDA again in %s min", minutes)
                _ask_now.wait(minutes * 60)
                _ask_now.clear()
    finally:
        _loading.release()


def load_in_background() -> None:
    """Start loading the foods, or, if that's waiting for its next try, make it try now."""
    threading.Thread(target=keep_loading, name="load-usda-foods", daemon=True).start()


def find_problems(session: Session) -> list[str]:
    """What's missing from the USDA foods: a whole dataset, or a food that the app counts on."""
    refs = set(session.scalars(select(Food.source_ref).where(Food.source == "usda", Food.hidden.is_(False))))
    counts = Counter(ref.split(":")[0] for ref in refs)
    problems = [f"There are no foods from {name}" for name, key in DATASETS.items() if not counts[key]]
    for entry in json.loads(COMMON_FOODS.read_text()):
        name = entry["names"][0]
        for ref in (entry["ref"], entry.get("cooking")):
            if ref and ref not in refs:
                instead = session.scalars(
                    select(Food).where(Food.id.in_([id_ for id_, _ in rank_foods(session, name)[:5]]))
                )
                problems.append(f"“{name}” leads to {ref}, which isn't there. Search finds: " + (
                    "; ".join(f"{food.name} ({food.source_ref})" for food in instead) or "nothing"
                ))
    for item in json.loads(HELPFUL_FOODS.read_text()):
        food = session.scalar(select(Food).where(Food.source_ref == item["ref"], Food.hidden.is_(False)))
        if food is None or not find_unit(food, item["unit"]):
            what = f"has no {item['unit']}, but {', '.join(s.label for s in food.servings)}" if food else "isn't there"
            problems.append(f"“{item['name']}” is suggested as {item['ref']}, which {what}")
    return problems


def main(arguments: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    action, paths = (arguments[0] if arguments else ""), [Path(a) for a in arguments[1:]]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        print("Not found:", ", ".join(missing), file=sys.stderr)
        return 1
    if action == "build" and paths:
        count = build_bundle(paths)
        print(f"Wrote {count} foods to {BUNDLE} ({BUNDLE.stat().st_size / 1e6:.1f} MB)")
        return 0
    if action == "load":
        db.migrate()
        with db.SessionLocal() as session:
            if paths:
                foods = read_files(paths)
                count = load_foods(session, foods, version_of(paths))
                # So the next start doesn't replace them with a download
                set_state(session, "usda_foods", {**foods_state(session), "by_hand": True})
                session.commit()
                print(f"Loaded {count} foods")
            else:
                session.execute(delete(AppState).where(AppState.key == "usda_foods"))
                session.commit()
                ensure_loaded()
                print(foods_state(session))
        return 0
    if action == "check":
        with db.SessionLocal() as session:
            problems = find_problems(session)
        print("\n".join(problems) or "Nothing is missing")
        return 1 if problems else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
