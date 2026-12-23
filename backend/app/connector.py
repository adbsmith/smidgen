"""
The connector that AI apps, such as Claude and ChatGPT, use over MCP.

Its tools read someone's diary, targets, and recipes, check what a meal plan
adds up to, log food, add and change foods and recipes, and read and add to
Mealie's meal plan. Every request comes with a token or a key, which says whose diary
it is and whether the app may change anything.
"""
import datetime as dt
from collections.abc import Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated, Any, Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import anyio.to_thread
from fastapi import HTTPException
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import __version__
from . import db as database
from .assistants import Caller, caller_for, connector_base
from .barcodes import normalize_barcode
from .config import settings
from .diets import Avoided, avoided_by, contents, fits
from .foods import can_edit, find_unit, require_editable, unit_options, update_past_entries, update_recipes_using
from .foods import get_food as food_by_id
from .models import MEALS, SECTIONS, SUPPLEMENTS, DiaryEntry, Food, Recipe, User
from .nutrients import BY_KEY, NUTRIENTS, clean, scale
from .profiles import daily_totals, get_profile, phone_weight, targets_for
from .routes.diary import add_up, new_entry
from .routes.foods import apply as fill_in_food
from .routes.recipes import apply as fill_in_recipe
from .routes.recipes import new_recipe, serving_grams
from .routes.trends import totals_by_day
from .schemas import FoodAmount, FoodIn, IngredientIn, RecipeIn
from .search import search_foods as find_foods
from .security import token_from
from .shortages import overview
from .sources import mealie
from .targets import Target

INSTRUCTIONS = """\
Smidgen is the user's own food diary and nutrition tracker, which they host
themselves. Use these tools to answer questions about what they eat, and to
help them plan meals.

- Dates are days in the user's time zone. Tools take YYYY-MM-DD, "today", or
  "yesterday".
- Each nutrient has a goal: "at least" an amount, "under" one, or a range for
  protein, carbohydrate, and fat. A status says how an amount compares.
- Some foods lack data for some nutrients, so a total can be lower than what
  was really eaten. Each answer says which nutrients that affects.
- get_shortages tells what the user has been short on over the last two weeks,
  and suggests foods that fit their diet and allergies.
- To plan meals, use get_targets for their goals, diet, and allergies,
  list_recipes and search_foods for what to choose from, and check_meal_plan
  to total the nutrients. Don't add nutrients up yourself.
- Never suggest a food whose fits_your_diet is false, and treat one without it
  as unsure. Smidgen tells what's in a food from its name and ingredients, so
  it can be wrong: tell the user to check labels when an allergy matters.
- Only recipes in Smidgen have nutrients. find_mealie_recipes shows the others
  in Mealie, which the user can bring in on Smidgen's Recipes page.
- If search_foods doesn't have a food, create_food can add it: from its label,
  from the nutrition facts its maker or restaurant publishes, or from what the
  user tells you. Leave out a nutrient you don't know instead of guessing.
  create_recipe adds a recipe made of foods in Smidgen, and Smidgen works out
  its nutrients. Everyone who uses this Smidgen can find what you add, so tell
  the user what you'll add, with its numbers and where they came from, first.
- update_food and update_recipe correct a food or recipe that someone added,
  under the same rules as Smidgen's website. Give only what changes. What's
  already logged stays as it was, unless the user asks to correct it too.
- log_food, remove_logged_food, create_food, update_food, create_recipe,
  update_recipe, and add_to_mealie_meal_plan change the user's data. Use them
  only for what the user asked for, and never log food that the user didn't
  say they ate.
- Smidgen's targets are general recommendations, not medical advice.
"""

server = MCPServer(
    "Smidgen", title="Smidgen", version=__version__, instructions=INSTRUCTIONS,
    description="Your food diary: what you eat, your nutrient targets, recipes, and Mealie's meal plan",
    website_url="https://github.com/adbsmith/smidgen", log_level=None,
)

READS = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
READS_MEALIE = ToolAnnotations(readOnlyHint=True, openWorldHint=True)

DATE = "A day: YYYY-MM-DD, today, or yesterday"
NutrientKey = Literal[tuple(n.key for n in NUTRIENTS)]  # type: ignore[valid-type]
Meal = Literal[MEALS + (SUPPLEMENTS,)]  # type: ignore[valid-type]
# What the tags from diets.py are called
TAG_NAMES = {
    "meat": "meat", "pork": "pork", "beef": "beef", "fish": "fish", "shellfish": "shellfish", "milk": "milk",
    "egg": "eggs", "honey": "honey", "peanut": "peanuts", "tree_nut": "tree nuts", "wheat": "wheat",
    "gluten": "gluten", "soy": "soy", "sesame": "sesame",
}
KINDS = {
    "usda": "USDA food", "openfoodfacts": "packaged product", "usda_branded": "packaged product",
    "custom": "food someone added", "recipe": "recipe",
}
# The nutrients a short description of a food gives
MAIN = ("energy", "protein", "carbs", "fat", "fiber")
RANGES = {"protein", "carbs", "fat"}


# --- Whose diary ---

def _caller(ctx: Context) -> Caller:
    request = ctx.request_context.request
    caller = request.scope.get("smidgen.caller") if request is not None else None
    if not isinstance(caller, Caller):
        raise ToolError("This request didn't say whose diary it's for. Connect Smidgen again.")
    return caller


@contextmanager
def visit(ctx: Context, changes: bool = False) -> Iterator[tuple[Session, User]]:
    """The database and the person a tool works for"""
    caller = _caller(ctx)
    if changes and not caller.can_change:
        raise ToolError(
            "This app was connected to Smidgen without permission to make changes. In Smidgen, open "
            "Settings > AI assistants, disconnect it, and connect it again with changes allowed."
        )
    with database.SessionLocal() as session:
        user = session.get(User, caller.user_id)
        if user is None:
            raise ToolError("The account this app was connected to is gone.")
        try:
            yield session, user
        except HTTPException as error:
            raise ToolError(str(error.detail)) from error
        except mealie.MealieError as error:
            raise ToolError(str(error)) from error


def _today(db: Session, user: User) -> dt.date:
    try:
        zone = ZoneInfo(get_profile(db, user).timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo("UTC")
    return dt.datetime.now(zone).date()


def _day(text: Optional[str], today: dt.date) -> dt.date:
    said = (text or "today").strip().lower()
    named = {"today": today, "yesterday": today - dt.timedelta(days=1), "tomorrow": today + dt.timedelta(days=1)}
    if said in named:
        return named[said]
    try:
        return dt.date.fromisoformat(said)
    except ValueError:
        raise ToolError(f"“{text}” isn't a date. Use YYYY-MM-DD, today, or yesterday.") from None


# --- Amounts and goals ---

def number(amount: float) -> float:
    """Rounded to what's worth saying: 1234, 45.6, 7.89"""
    if abs(amount) >= 100:
        return round(amount)
    return round(amount, 1) if abs(amount) >= 10 else round(amount, 2)


def goal_text(key: str, target: Optional[Target]) -> Optional[str]:
    """"at least 38 g", "under 2300 mg", or "55–96 g", like the website says it"""
    if target is None:
        return None
    unit = BY_KEY[key].unit
    if target.target and target.limit and key in RANGES:
        return f"{number(target.target)}–{number(target.limit)} {unit}"
    parts = []
    if target.target:
        parts.append(f"at least {number(target.target)} {unit}")
    if target.limit:
        parts.append(f"under {number(target.limit)} {unit}")
    if target.supplement_limit:
        parts.append(f"under {number(target.supplement_limit)} {unit} from supplements")
    return ", ".join(parts) or None


def status(amount: float, target: Optional[Target], from_supplements: float = 0) -> Optional[str]:
    """How an amount compares with its goal. A hair over doesn't count, like on the website."""
    if target is None:
        return None
    if target.limit and number(amount) > number(target.limit):
        return "over limit"
    if target.supplement_limit and number(from_supplements) > number(target.supplement_limit):
        return "over limit from supplements"
    if target.target:
        return "met" if number(amount) >= number(target.target) else "below goal"
    return "within limit" if target.limit else None


def nutrient_rows(
    totals: dict[str, float], targets: dict[str, Target], supplements: Optional[dict[str, float]] = None,
    only: Optional[set[str]] = None,
) -> list[dict[str, Any]]:
    """Each nutrient that has an amount or a goal, in the label's order"""
    rows = []
    for n in NUTRIENTS:
        amount, target = totals.get(n.key, 0), targets.get(n.key)
        has_goal = target is not None and bool(target.target or target.limit)
        if (only is not None and n.key not in only) or (not amount and not has_goal):
            continue
        row: dict[str, Any] = {"nutrient": n.name, "key": n.key, "amount": number(amount), "unit": n.unit}
        if has_goal:
            pills = (supplements or {}).get(n.key, 0)
            row |= {"goal": goal_text(n.key, target), "status": status(amount, target, pills)}
            if target.target:
                row["percent_of_goal"] = round(amount / target.target * 100)
        if supplements and supplements.get(n.key):
            row["from_supplements"] = number(supplements[n.key])
        rows.append(row)
    return rows


def _names(keys: Any) -> list[str]:
    return [BY_KEY[key].name for key in keys if key in BY_KEY]


# --- Foods ---

def _fit(food: Food, avoided: Avoided) -> dict[str, Any]:
    """Whether a food fits someone's diet and allergies, when they've set any"""
    return {"fits_your_diet": fits(food, avoided)} if avoided.anything else {}


def _units(food: Food) -> list[dict[str, Any]]:
    return [{"unit": unit["label"], "grams": number(unit["grams"])} for unit in unit_options(food) if unit["grams"]]


def _short_food(food: Food, avoided: Avoided) -> dict[str, Any]:
    per = "ml" if food.base_unit == "ml" else "g"
    return {
        "food_id": food.id, "name": food.name, "brand": food.brand, "kind": KINDS.get(food.source, food.source),
        f"per_100_{per}": {BY_KEY[key].name: number(food.nutrients[key]) for key in MAIN if key in food.nutrients},
        "units": _units(food)[:8],
        **_fit(food, avoided),
    }


def _portion(food: Food, amount: float, unit: str) -> dict[str, float]:
    """The nutrients in an amount of a food, after checking that the food comes in that unit"""
    found = find_unit(food, unit) if unit else None
    if found is None or not found["grams"]:
        options = ", ".join(option["unit"] for option in _units(food)[:12])
        raise ToolError(f"{food.name} can't be measured in “{unit}”. Use one of: {options}.")
    return clean(scale(food.nutrients, amount * found["grams"] / 100))


def _recipe(db: Session, recipe_id: int) -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None or recipe.food.hidden:
        raise ToolError(f"There's no recipe {recipe_id} in Smidgen. Use list_recipes to find one.")
    return recipe


def _per_serving(recipe: Recipe) -> dict[str, float]:
    grams = serving_grams(recipe)
    return clean(scale(recipe.food.nutrients, grams / 100)) if grams else {}


# --- Tools that read ---

@server.tool(title="Read a day", annotations=READS)
def get_day(ctx: Context, date: Annotated[str, Field(description=DATE)] = "today") -> dict[str, Any]:
    """
    What the user logged on one day, by meal, and the day's total of each
    nutrient against their goals. Supplements count toward the totals.
    """
    with visit(ctx) as (db, user):
        day = _day(date, _today(db, user))
        entries = list(db.scalars(
            select(DiaryEntry).where(DiaryEntry.user_id == user.id, DiaryEntry.day == day)
            .order_by(DiaryEntry.position, DiaryEntry.id)
        ))
        summed = add_up(entries)
        targets = targets_for(db, user, day)
        meals = {
            meal: [
                {
                    "entry_id": entry.id, "food": entry.name, "brand": entry.brand, "amount": number(entry.amount),
                    "unit": entry.unit, "calories": number(entry.nutrients.get("energy", 0)),
                }
                for entry in entries if entry.meal == meal
            ]
            for meal in SECTIONS
        }
        result = {
            "date": day.isoformat(), "weekday": day.strftime("%A"),
            "meals": {meal: items for meal, items in meals.items() if items},
            "totals": nutrient_rows(summed["totals"], targets, summed["supplements"]),
            "activity": {
                "steps": daily_totals(db, user.id, "steps", day, day).get(day),
                "active_calories": daily_totals(db, user.id, "active_energy", day, day).get(day),
                "weight_kg": phone_weight(db, user.id, day),
            },
        }
        if not entries:
            result["note"] = "Nothing was logged on this day."
        elif summed["missing"]:
            result["incomplete"] = (
                "Some foods have no data for these, so their totals may be higher: "
                + ", ".join(_names(summed["missing"]))
            )
        db.commit()
        return result


@server.tool(title="Read days", annotations=READS)
def get_days(
    ctx: Context,
    start: Annotated[str, Field(description="The first day: YYYY-MM-DD")],
    end: Annotated[str, Field(description=DATE)] = "today",
    nutrients: Annotated[
        Optional[list[NutrientKey]], Field(description="The nutrients to give for each day. Calories, protein, "
                                           "carbohydrate, fat, and fiber when left out.")
    ] = None,
) -> dict[str, Any]:
    """
    Each day's totals over a stretch of up to a year, and their averages over
    the days that have food logged, against the user's goals. Use it for
    trends, such as how much protein they average.
    """
    with visit(ctx) as (db, user):
        today = _today(db, user)
        first, last = _day(start, today), _day(end, today)
        if last < first:
            first, last = last, first
        if (last - first).days > 366:
            raise ToolError("Ask for a year at most.")
        keys = list(dict.fromkeys(nutrients or MAIN))
        days, incomplete = totals_by_day(db, user, first, last)
        logged = [totals for totals in days.values() if totals.has_food]
        averages = {key: sum(t.nutrients.get(key, 0) for t in logged) / len(logged) for key in keys} if logged else {}
        targets = targets_for(db, user, last)
        result = {
            "start": first.isoformat(), "end": last.isoformat(), "days_with_food": len(logged),
            "days": [
                {"date": day.isoformat(), **{BY_KEY[key].name: number(t.nutrients.get(key, 0)) for key in keys}}
                for day, t in sorted(days.items()) if t.has_food
            ],
            "averages": nutrient_rows(averages, targets, only=set(keys)) if logged else [],
        }
        if not logged:
            result["note"] = "No food was logged in this stretch."
        elif missing := [key for key in keys if key in incomplete]:
            result["incomplete"] = (
                "Some foods have no data for these, so they may be higher: " + ", ".join(_names(missing))
            )
        db.commit()
        return result


@server.tool(title="Read goals, diet, and allergies", annotations=READS)
def get_targets(ctx: Context, date: Annotated[str, Field(description=DATE)] = "today") -> dict[str, Any]:
    """
    The user's daily goal for each nutrient, with their weight goal, diet,
    allergies, and other foods they avoid. Use it before suggesting food.
    """
    with visit(ctx) as (db, user):
        day = _day(date, _today(db, user))
        profile = get_profile(db, user)
        targets = targets_for(db, user, day)
        avoided = avoided_by(profile)
        rows = [
            {"nutrient": n.name, "key": n.key, "goal": goal_text(n.key, target), "based_on": target.basis}
            for n in NUTRIENTS if (target := targets.get(n.key)) and (target.target or target.limit)
        ]
        result = {
            "date": day.isoformat(),
            "goals": rows,
            "about_the_user": {
                "weight_goal": profile.goal.replace("_", " "),
                "pregnant_or_breastfeeding": profile.life_stage if profile.life_stage != "none" else "no",
                "diet": profile.diet,
                "allergies_and_avoided": [TAG_NAMES[key] for key in avoided.avoid if key in TAG_NAMES],
                "other_foods_avoided": list(avoided.words),
                "prefers_units": "metric" if profile.units == "metric" else "US",
            },
        }
        db.commit()
        return result


@server.tool(title="Find what the user is short on", annotations=READS)
def get_shortages(ctx: Context) -> dict[str, Any]:
    """
    The nutrients the user has had too little of over the last two weeks, on
    average, and foods that would help, which fit their diet and allergies.
    80% of a goal counts as enough.
    """
    with visit(ctx) as (db, user):
        found = overview(db, user, _today(db, user))
        db.commit()

    def row(item: dict[str, Any]) -> dict[str, Any]:
        n = BY_KEY[item["nutrient"]]
        return {
            "nutrient": n.name, "key": n.key, "average": number(item["average"]), "goal": number(item["target"]),
            "unit": n.unit, "percent_of_goal": round(item["average"] / item["target"] * 100),
            "from_supplements": number(item["supplements"]),
        }

    if found["days"] < found["days_needed"]:
        return {"note": f"Smidgen needs at least {found['days_needed']} days with food logged in the last two "
                        f"weeks. It has {found['days']}."}
    return {
        "from": found["start"].isoformat(), "to": found["end"].isoformat(), "days_logged": found["days"],
        "short": [row(item) for item in found["short"]],
        "enough_only_with_supplements": [row(item) for item in found["covered"]],
        "not_enough_data": _names(found["unclear"]),
        "foods_that_would_help": [
            {
                "food_id": item["food"]["id"], "name": item["name"], "amount": number(item["amount"]),
                "unit": item["unit"], "calories": number(item["calories"]),
                "adds": {
                    BY_KEY[key].name: f"{number(amount)} {BY_KEY[key].unit}" for key, amount in item["adds"].items()
                },
            }
            for item in found["foods"]
        ],
    }


@server.tool(title="Search foods", annotations=READS)
def search_foods(
    ctx: Context,
    query: Annotated[str, Field(description="What to look for, such as “greek yogurt” or “salmon”", max_length=100)],
    limit: Annotated[int, Field(ge=1, le=30)] = 10,
) -> dict[str, Any]:
    """
    Foods in Smidgen that match, best first: USDA foods, scanned products,
    foods people added, and recipes, with calories and the main nutrients per
    100 g and the units each can be measured in.
    """
    with visit(ctx) as (db, user):
        avoided = avoided_by(get_profile(db, user))
        found = [_short_food(food, avoided) for food in find_foods(db, query, user.id, limit)]
        db.commit()
        return {"foods": found} if found else {"foods": [], "note": "Nothing matched. Try fewer or other words."}


@server.tool(title="Read a food", annotations=READS)
def get_food(ctx: Context, food_id: int) -> dict[str, Any]:
    """Every nutrient in a food per 100 g (or 100 ml), its units, and what it may contain."""
    with visit(ctx) as (db, user):
        food = db.get(Food, food_id)
        if food is None:
            raise ToolError(f"There's no food {food_id}. Use search_foods to find one.")
        avoided = avoided_by(get_profile(db, user))
        found = contents(food)
        result = {
            "food_id": food.id, "name": food.name, "brand": food.brand, "kind": KINDS.get(food.source, food.source),
            "category": food.category, "units": _units(food),
            "per_100" + ("_ml" if food.base_unit == "ml" else "_g"): [
                {"nutrient": n.name, "amount": number(food.nutrients[n.key]), "unit": n.unit}
                for n in NUTRIENTS if food.nutrients.get(n.key)
            ],
            "may_contain": sorted(TAG_NAMES[tag] for tag in found if tag in TAG_NAMES) if found is not None
            else "unknown: Smidgen can't tell what's in this food",
            **_fit(food, avoided),
        }
        if food.source != "recipe":
            serving, per_serving, others = _label_of(food)
            result |= {
                "serving_size": serving.model_dump(exclude_none=True),
                "per_serving_size": {key: number(amount) for key, amount in per_serving.items()},
                "other_measures": [measure.model_dump() for measure in others],
                "can_change": can_edit(food, user),
            }
        if food.incomplete or len(food.nutrients) < 10:
            result["note"] = "This food doesn't have data for every nutrient."
        db.commit()
        return result


@server.tool(title="List recipes", annotations=READS)
def list_recipes(
    ctx: Context,
    search: Annotated[
        Optional[str], Field(description="Only recipes whose name has these words", max_length=100)
    ] = None,
) -> dict[str, Any]:
    """
    The recipes in Smidgen, including the ones brought in from Mealie, with
    calories and the main nutrients per serving. Log one with the unit
    "serving".
    """
    with visit(ctx) as (db, user):
        avoided = avoided_by(get_profile(db, user))
        recipes = db.scalars(
            select(Recipe).join(Recipe.food).options(joinedload(Recipe.food)).where(Food.hidden.is_(False))
        ).unique()
        words = (search or "").lower().split()
        found = []
        for recipe in sorted(recipes, key=lambda recipe: recipe.food.name.lower()):
            if not all(word in recipe.food.name.lower() for word in words):
                continue
            serving = _per_serving(recipe)
            found.append({
                "recipe_id": recipe.food_id, "name": recipe.food.name, "servings": number(recipe.servings),
                "per_serving": {BY_KEY[key].name: number(serving[key]) for key in MAIN if key in serving},
                "from_mealie": bool(recipe.mealie_id),
                **_fit(recipe.food, avoided),
            })
        db.commit()
        return {"recipes": found} if found else {"recipes": [], "note": "No recipes matched."}


@server.tool(title="Read a recipe", annotations=READS)
def get_recipe(ctx: Context, recipe_id: int) -> dict[str, Any]:
    """A recipe's ingredients and every nutrient in one serving."""
    with visit(ctx) as (db, user):
        recipe = _recipe(db, recipe_id)
        avoided = avoided_by(get_profile(db, user))
        serving = _per_serving(recipe)
        result = {
            "recipe_id": recipe.food_id, "name": recipe.food.name, "servings": number(recipe.servings),
            "serving_grams": number(serving_grams(recipe)),
            "ingredients": [
                {
                    "text": ingredient.original_text
                    or f"{number(ingredient.amount):g} {ingredient.unit} {ingredient.food.name}",
                    "food_id": ingredient.food_id, "food": ingredient.food.name,
                    "amount": number(ingredient.amount), "unit": ingredient.unit,
                }
                for ingredient in recipe.ingredients
            ],
            "cooked_weight_g": recipe.cooked_weight_g,
            "per_serving": nutrient_rows(serving, {}),
            "from_mealie": bool(recipe.mealie_id),
            "can_change": can_edit(recipe.food, user),
            **_fit(recipe.food, avoided),
        }
        if recipe.notes:
            result["notes"] = recipe.notes
        db.commit()
        return result


class PlanItem(BaseModel):
    food_id: int = Field(description="A food's or recipe's ID")
    amount: float = Field(gt=0, le=10_000)
    unit: str = Field(description="One of the food's units, such as “serving”, “cup”, or “g”", max_length=60)


class PlanDay(BaseModel):
    date: Optional[str] = Field(None, description="The day, for that day's goals: " + DATE)
    with_logged: bool = Field(False, description="Count what's already logged on that day too")
    items: list[PlanItem] = Field(default_factory=list, max_length=60)


@server.tool(title="Check a meal plan", annotations=READS)
def check_meal_plan(
    ctx: Context,
    days: Annotated[list[PlanDay], Field(min_length=1, max_length=14, description="Up to two weeks of meals")],
) -> dict[str, Any]:
    """
    Add up what a planned day or week of meals has in it, against the
    user's goals, and say what's below or over them. Set with_logged to plan
    the rest of a day around what was already eaten. Nothing is logged.
    """
    with visit(ctx) as (db, user):
        today = _today(db, user)
        avoided = avoided_by(get_profile(db, user))
        checked, sums = [], []
        for plan in days:
            day = _day(plan.date, today)
            totals: dict[str, float] = {}
            items = []
            if plan.with_logged:
                for entry in db.scalars(select(DiaryEntry).where(DiaryEntry.user_id == user.id, DiaryEntry.day == day)):
                    for key, amount in entry.nutrients.items():
                        totals[key] = totals.get(key, 0) + amount
            for item in plan.items:
                food = db.get(Food, item.food_id)
                if food is None:
                    raise ToolError(f"There's no food {item.food_id}. Use search_foods or list_recipes to find one.")
                part = _portion(food, item.amount, item.unit)
                for key, amount in part.items():
                    totals[key] = totals.get(key, 0) + amount
                items.append({
                    "name": food.name, "amount": number(item.amount), "unit": item.unit,
                    "calories": number(part.get("energy", 0)), **_fit(food, avoided),
                })
            targets = targets_for(db, user, day)
            rows = nutrient_rows(totals, targets)
            checked.append({
                "date": day.isoformat(), "items": items, "totals": rows,
                "below_goal": [row["nutrient"] for row in rows if row.get("status") == "below goal"],
                "over_limit": [row["nutrient"] for row in rows if (row.get("status") or "").startswith("over")],
            })
            sums.append((totals, targets))
        result: dict[str, Any] = {"days": checked}
        if len(sums) > 1:
            keys = {key for totals, _ in sums for key in totals}
            average = {key: sum(totals.get(key, 0) for totals, _ in sums) / len(sums) for key in keys}
            rows = nutrient_rows(average, sums[-1][1])
            result["average_per_day"] = {
                "totals": rows,
                "below_goal": [row["nutrient"] for row in rows if row.get("status") == "below goal"],
                "over_limit": [row["nutrient"] for row in rows if (row.get("status") or "").startswith("over")],
            }
        if any(item.get("fits_your_diet") is False for day in checked for item in day["items"]):
            result["warning"] = "Some foods don't fit the user's diet or allergies, or Smidgen can't tell."
        db.commit()
        return result


@server.tool(title="Find recipes in Mealie", annotations=READS_MEALIE)
def find_mealie_recipes(
    ctx: Context,
    search: Annotated[str, Field(description="Words to look for, or nothing for all", max_length=100)] = "",
) -> dict[str, Any]:
    """
    Recipes in Mealie, and which of them are in Smidgen. Only those have
    nutrients. The user can bring in others on Smidgen's Recipes page.
    """
    with visit(ctx) as (db, _user):
        if not settings.mealie_configured:
            raise ToolError("Smidgen isn't connected to Mealie.")
        found = mealie.list_recipes(search=search, per_page=50)
        known = {recipe.mealie_id: recipe for recipe in db.scalars(select(Recipe).where(Recipe.mealie_id.is_not(None)))}
        return {
            "recipes": [
                {"name": item.get("name"), "slug": item.get("slug"),
                 "recipe_id": known[item["id"]].food_id if item.get("id") in known else None}
                for item in found["items"]
            ],
            "total": found.get("total"),
        }


@server.tool(title="Read Mealie's meal plan", annotations=READS_MEALIE)
def get_mealie_meal_plan(
    ctx: Context,
    start: Annotated[str, Field(description=DATE)] = "today",
    end: Annotated[Optional[str], Field(description="The last day. A week from the start when left out.")] = None,
) -> dict[str, Any]:
    """What's on the meal plan in Mealie, with each recipe's ID in Smidgen if it's there."""
    with visit(ctx) as (db, user):
        if not settings.mealie_configured:
            raise ToolError("Smidgen isn't connected to Mealie.")
        today = _today(db, user)
        first = _day(start, today)
        last = _day(end, today) if end else first + dt.timedelta(days=6)
        if (last - first).days > 62:
            raise ToolError("Ask for two months at most.")
        known = {recipe.mealie_id: recipe for recipe in db.scalars(select(Recipe).where(Recipe.mealie_id.is_not(None)))}
        planned = []
        for item in mealie.meal_plan(first, last):
            recipe = item.get("recipe") if isinstance(item.get("recipe"), dict) else {}
            in_smidgen = known.get(item.get("recipeId"))
            planned.append({
                "date": item.get("date"), "meal": item.get("entryType"),
                "title": recipe.get("name") or item.get("title"), "note": item.get("text") or None,
                "recipe_id": in_smidgen.food_id if in_smidgen else None,
            })
        return {"start": first.isoformat(), "end": last.isoformat(), "planned": planned}


# --- Tools that change something ---

class LogItem(BaseModel):
    food_id: int = Field(description="A food's or recipe's ID, from search_foods or list_recipes")
    amount: float = Field(gt=0, le=10_000)
    unit: str = Field(description="One of the food's units, such as “serving”, “cup”, or “g”", max_length=60)


@server.tool(
    title="Log food",
    annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False),
)
def log_food(
    ctx: Context,
    meal: Meal,
    items: Annotated[list[LogItem], Field(min_length=1, max_length=20)],
    date: Annotated[str, Field(description=DATE)] = "today",
) -> dict[str, Any]:
    """
    Add foods the user ate to their diary, at the end of a meal. Only log
    what the user said they ate.
    """
    with visit(ctx, changes=True) as (db, user):
        day = _day(date, _today(db, user))
        logged = []
        for item in items:
            food = food_by_id(db, item.food_id)
            _portion(food, item.amount, item.unit)
            unit = find_unit(food, item.unit)
            entry = new_entry(db, user, day, meal, FoodAmount(food_id=food.id, amount=item.amount, unit=unit["label"]))
            logged.append({
                "entry_id": entry.id, "food": entry.name, "amount": number(entry.amount), "unit": entry.unit,
                "calories": number(entry.nutrients.get("energy", 0)),
            })
        db.commit()
        return {"date": day.isoformat(), "meal": meal, "logged": logged}


@server.tool(
    title="Remove logged food",
    annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False),
)
def remove_logged_food(ctx: Context, entry_id: Annotated[int, Field(description="From get_day")]) -> dict[str, Any]:
    """Take a food off the user's diary, such as one logged by mistake."""
    with visit(ctx, changes=True) as (db, user):
        entry = db.get(DiaryEntry, entry_id)
        if entry is None or entry.user_id != user.id:
            raise ToolError(f"There's no entry {entry_id} in the diary. Use get_day to find it.")
        removed = {"date": entry.day.isoformat(), "meal": entry.meal, "food": entry.name,
                   "amount": number(entry.amount), "unit": entry.unit}
        db.delete(entry)
        db.commit()
        return {"removed": removed}


# --- Tools that add and change foods and recipes ---

ADDS = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
CHANGES = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False)


class ServingSize(BaseModel):
    """What the nutrients are for, the way a label says it: "2 cookies (30 g)" """
    amount: float = Field(1, gt=0, le=10_000, description="How many, such as 2 for “2 cookies (30 g)”")
    unit: str = Field(
        "serving", min_length=1, max_length=60,
        description="What it's counted in, such as “cookies”, “cup”, “bar”, or “serving”",
    )
    weight: Optional[float] = Field(None, gt=0, le=100_000, description="What that weighs, such as 30, if it's known")
    weight_unit: Literal["g", "ml"] = "g"


class Measure(BaseModel):
    """Another way to measure the food, such as a cup, with what one weighs"""
    unit: str = Field(min_length=1, max_length=60)
    weight: float = Field(gt=0, le=100_000, description="In the serving size's weight_unit")


UNITS_OF_NUTRIENTS = ", ".join(f"{n.key} ({n.unit})" for n in NUTRIENTS)
NUTRIENTS_IN_A_SERVING = "The amount of each nutrient in one serving size, in these units: " + UNITS_OF_NUTRIENTS
PERCENTS = "Nutrients a label gives only as a % Daily Value, such as {\"iron\": 10}. Smidgen turns them into amounts."
OTHER_MEASURES = "Other ways to measure it, with what one weighs. Only with the serving's weight."
SUPPLEMENT = "A vitamin pill or a powder, say, which goes under Supplements"
UPDATE_DIARY = "Correct what's already been logged with it, too. Ask the user first."


def _problems(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in problem['loc'])}: {problem['msg']}" for problem in error.errors()
    )


def _known(*keys: Any) -> None:
    unknown = sorted(set().union(*keys) - BY_KEY.keys())
    if unknown:
        raise ToolError(f"Smidgen has no nutrient called {', '.join(unknown)}. It knows: {', '.join(BY_KEY)}.")


def _with_percents(amounts: dict[str, float], percents: Optional[dict[str, float]]) -> dict[str, float]:
    """The amounts, and those a label gives as a % Daily Value. An amount that's given wins."""
    amounts = dict(amounts)
    for key, percent in (percents or {}).items():
        daily_value = BY_KEY[key].daily_value
        if daily_value is None:
            raise ToolError(f"{BY_KEY[key].name} has no Daily Value. Give it in {BY_KEY[key].unit} instead.")
        amounts.setdefault(key, percent / 100 * daily_value)
    return amounts


def _label_of(food: Food) -> tuple[ServingSize, dict[str, float], list[Measure]]:
    """
    A food the way its label gives it: its serving size, the nutrients in one,
    and its other measures. As the website's form shows a food.
    """
    own = list(food.servings)
    weighed = food.base_unit != "serving"
    if own:
        grams = own[0].grams * own[0].default_amount
        serving = ServingSize(
            amount=own[0].default_amount, unit=own[0].label, weight=grams if weighed else None,
            weight_unit="ml" if food.base_unit == "ml" else "g",
        )
    else:
        grams = 100 if weighed else 1
        serving = ServingSize(amount=grams, unit=food.base_unit)
    nutrients = {key: amount * grams / 100 for key, amount in food.nutrients.items()}
    others = [Measure(unit=measure.label, weight=measure.grams) for measure in own[1:]] if weighed else []
    return serving, nutrients, others


def _food_in(
    name: str, brand: Optional[str], barcode: Optional[str], serving: ServingSize, amounts: dict[str, float],
    other_measures: Optional[list[Measure]], supplement: bool,
) -> tuple[FoodIn, bool]:
    """What the website's form would send for a food. Also whether other measures had to be left out."""
    if "energy" not in amounts:
        if not supplement:
            raise ToolError("Give the calories in one serving size, as energy.")
        amounts = {**amounts, "energy": 0}
    unit = serving.unit.strip()
    weight, weight_unit = serving.weight, serving.weight_unit
    if weight is None and unit in ("g", "ml"):
        weight, weight_unit = serving.amount, unit
    # As the website's form: without a weight, one "gram" stands for one of whatever the serving is counted in
    base_unit = weight_unit if weight else "serving"
    total = weight or serving.amount
    # Every food has 100 g already, but "30 g" is worth keeping as its serving size
    usual = unit == base_unit and (base_unit == "serving" or serving.amount == 100)
    measures = [] if usual else [{"label": unit, "grams": total / serving.amount, "default_amount": serving.amount}]
    if weight:
        measures += [{"label": measure.unit.strip(), "grams": measure.weight} for measure in other_measures or []]
    try:
        body = FoodIn(
            name=name, brand=brand or None, barcode=barcode or None, base_unit=base_unit, supplement=supplement,
            nutrients={key: amount / total * 100 for key, amount in amounts.items()}, servings=measures,
        )
    except ValidationError as error:
        raise ToolError(f"That food isn't right: {_problems(error)}") from error
    return body, bool(other_measures) and not weight


def _calories_check(amounts: dict[str, float]) -> Optional[str]:
    """Like the website's: what protein, carbohydrate, and fat come to, when that's far from the calories given"""
    if not all(key in amounts for key in ("energy", "protein", "carbs", "fat")):
        return None
    expected = amounts["protein"] * 4 + amounts["carbs"] * 4 + amounts["fat"] * 9 + amounts.get("alcohol", 0) * 7
    if abs(expected - amounts["energy"]) <= max(30, amounts["energy"] * 0.3):
        return None
    return (
        f"Protein, carbohydrate, and fat come to about {number(expected)} kcal, not {number(amounts['energy'])}. "
        "Check the numbers with the user, and correct the food if one is wrong."
    )


def _same_barcode(db: Session, barcode: Optional[str], but: Optional[int] = None) -> None:
    code = normalize_barcode(barcode) if barcode else None
    known = db.scalar(select(Food).where(Food.barcode == code, Food.hidden.is_(False), Food.id != (but or 0))) \
        if code else None
    if known is not None:
        raise ToolError(f"Smidgen has that barcode already, as {known.name} (food_id {known.id}).")


def _food_result(food: Food, amounts: dict[str, float], note: str, measures_left_out: bool) -> dict[str, Any]:
    result = {
        "food_id": food.id, "name": food.name, "brand": food.brand, "units": _units(food),
        "per_serving_size": {BY_KEY[key].name: number(amounts[key]) for key in MAIN if key in amounts},
        "note": note,
    }
    if measures_left_out:
        result["note"] += " Other measures need the serving size's weight, so they weren't kept."
    warning = _calories_check(amounts)
    if warning:
        result["warning"] = warning
    return result


@server.tool(title="Add a food", annotations=ADDS)
def create_food(
    ctx: Context,
    name: Annotated[str, Field(min_length=1, max_length=200)],
    serving: ServingSize,
    nutrients: Annotated[
        dict[str, Annotated[float, Field(ge=0, le=100_000)]], Field(description=NUTRIENTS_IN_A_SERVING)
    ],
    percent_daily_value: Annotated[
        Optional[dict[str, Annotated[float, Field(ge=0, le=10_000)]]], Field(description=PERCENTS)
    ] = None,
    brand: Annotated[Optional[str], Field(max_length=200)] = None,
    barcode: Annotated[Optional[str], Field(max_length=20)] = None,
    other_measures: Annotated[Optional[list[Measure]], Field(description=OTHER_MEASURES, max_length=20)] = None,
    supplement: Annotated[bool, Field(description=SUPPLEMENT)] = False,
) -> dict[str, Any]:
    """
    Add a food that Smidgen doesn't have, with its nutrients in one serving
    size, the way a nutrition label gives them. For figures per 100 g, the
    serving size is 100 "g". Search for the food first. Calories are needed,
    except for a supplement. Leave out nutrients you don't know. Everyone who
    uses this Smidgen can find it, and log it by its food_id.
    """
    with visit(ctx, changes=True) as (db, user):
        _known(nutrients, percent_daily_value or {})
        amounts = _with_percents(nutrients, percent_daily_value)
        _same_barcode(db, barcode)
        body, left_out = _food_in(name, brand, barcode, serving, amounts, other_measures, supplement)
        food = Food(source="custom", created_by=user.id, incomplete=[])
        fill_in_food(food, body)
        db.add(food)
        db.flush()
        result = _food_result(food, amounts, "Added to Smidgen. The user can change it on its page there.", left_out)
        db.commit()
        return result


@server.tool(title="Change a food", annotations=CHANGES)
def update_food(
    ctx: Context,
    food_id: int,
    name: Annotated[Optional[str], Field(min_length=1, max_length=200)] = None,
    brand: Annotated[Optional[str], Field(max_length=200, description="An empty one takes the brand away")] = None,
    barcode: Annotated[Optional[str], Field(max_length=20, description="An empty one takes the barcode away")] = None,
    serving: Annotated[
        Optional[ServingSize],
        Field(description="A new serving size. The amounts in a serving stay as they were, unless you give them."),
    ] = None,
    nutrients: Annotated[
        Optional[dict[str, Annotated[float, Field(ge=0, le=100_000)]]],
        Field(description="Amounts that change, in one serving size: the new one, if you give it. Units: "
                          + UNITS_OF_NUTRIENTS),
    ] = None,
    percent_daily_value: Annotated[
        Optional[dict[str, Annotated[float, Field(ge=0, le=10_000)]]], Field(description=PERCENTS)
    ] = None,
    forget_nutrients: Annotated[
        Optional[list[str]], Field(description="Nutrients whose amount isn't known after all", max_length=60)
    ] = None,
    other_measures: Annotated[
        Optional[list[Measure]],
        Field(description="All of its other measures, in place of the ones it has", max_length=20),
    ] = None,
    supplement: Annotated[Optional[bool], Field(description=SUPPLEMENT)] = None,
    update_diary: Annotated[bool, Field(description=UPDATE_DIARY)] = False,
) -> dict[str, Any]:
    """
    Change a food in Smidgen, such as a number that's wrong. Give only what
    changes: get_food shows its serving size and the amounts in one. Foods
    from the USDA can't be changed. Others can by whoever added them, or an
    admin. Recipes change with update_recipe. Tell the user what you'll
    change first.
    """
    with visit(ctx, changes=True) as (db, user):
        food = food_by_id(db, food_id)
        require_editable(food, user)
        if food.source == "recipe":
            raise ToolError(f"{food.name} is a recipe. Change it with update_recipe.")
        _known(nutrients or {}, percent_daily_value or {}, forget_nutrients or [])
        current, amounts, others = _label_of(food)
        amounts = {key: amount for key, amount in amounts.items() if key not in (forget_nutrients or [])}
        amounts = {key: amount for key, amount in amounts.items() if key not in (percent_daily_value or {})}
        amounts = _with_percents({**amounts, **(nutrients or {})}, percent_daily_value)
        new_serving = serving or current
        # Other measures go with the weight of the serving size, so they stay only while it has one
        kept = other_measures if other_measures is not None else others
        body, left_out = _food_in(
            name or food.name, food.brand if brand is None else brand, food.barcode if barcode is None else barcode,
            new_serving, amounts, kept, food.supplement if supplement is None else supplement,
        )
        if body.barcode and body.barcode != food.barcode:
            _same_barcode(db, body.barcode, but=food.id)
        moved_to_supplements = body.supplement and not food.supplement
        fill_in_food(food, body)
        food.checked = True
        db.flush()
        update_recipes_using(db, food.id)
        if update_diary:
            update_past_entries(db, food, SUPPLEMENTS if moved_to_supplements else None)
        note = "Changed. What's already logged with it was corrected too." if update_diary else (
            "Changed. What's already logged with it stays as it was."
        )
        result = _food_result(food, amounts, note, left_out and other_measures is not None)
        db.commit()
        return result


class Ingredient(BaseModel):
    food_id: int = Field(description="A food's or recipe's ID, from search_foods, list_recipes, or create_food")
    amount: float = Field(gt=0, le=100_000)
    unit: str = Field(description="One of the food's units, such as “cup”, “g”, or “serving”", max_length=60)
    text: Optional[str] = Field(
        None, max_length=500, description="The line as the recipe has it, such as “1/3 cup flour”"
    )


def _ingredients_in(db: Session, ingredients: list[Ingredient]) -> list[IngredientIn]:
    lines = []
    for ingredient in ingredients:
        food = food_by_id(db, ingredient.food_id)
        if food.hidden:
            raise ToolError(f"{food.name} was deleted from Smidgen. Search for another.")
        _portion(food, ingredient.amount, ingredient.unit)
        lines.append(IngredientIn(
            food_id=food.id, amount=ingredient.amount, unit=find_unit(food, ingredient.unit)["label"],
            original_text=ingredient.text or None,
        ))
    return lines


def _recipe_in(**fields: Any) -> RecipeIn:
    try:
        return RecipeIn(**fields)
    except ValidationError as error:
        raise ToolError(f"That recipe isn't right: {_problems(error)}") from error


def _recipe_result(recipe: Recipe, note: str) -> dict[str, Any]:
    serving = _per_serving(recipe)
    result = {
        "recipe_id": recipe.food_id, "name": recipe.food.name, "servings": number(recipe.servings),
        "per_serving": {BY_KEY[key].name: number(serving[key]) for key in MAIN if key in serving},
        "note": note,
    }
    if recipe.food.incomplete:
        result["incomplete"] = (
            "Some ingredients have no data for these, so a serving may have more: "
            + ", ".join(_names(recipe.food.incomplete))
        )
    return result


COOKED_WEIGHT = (
    "What the finished dish weighs, if known. It matters for logging it by weight, since cooking boils off water."
)


@server.tool(title="Add a recipe", annotations=ADDS)
def create_recipe(
    ctx: Context,
    name: Annotated[str, Field(min_length=1, max_length=200)],
    servings: Annotated[float, Field(gt=0, le=1000, description="How many servings it makes")],
    ingredients: Annotated[list[Ingredient], Field(min_length=1, max_length=200)],
    cooked_weight_g: Annotated[Optional[float], Field(gt=0, le=1_000_000, description=COOKED_WEIGHT)] = None,
    notes: Annotated[Optional[str], Field(max_length=20_000, description="The steps, or anything else to keep")] = None,
) -> dict[str, Any]:
    """
    Add a recipe made of foods in Smidgen. Find each ingredient with
    search_foods, and add any that's missing with create_food. Smidgen works
    out the nutrients in a serving. Everyone who uses this Smidgen can find
    it, and log it by its recipe_id with the unit "serving".
    """
    with visit(ctx, changes=True) as (db, user):
        body = _recipe_in(
            name=name, servings=servings, cooked_weight_g=cooked_weight_g, notes=notes or None,
            ingredients=_ingredients_in(db, ingredients),
        )
        recipe = new_recipe(user)
        fill_in_recipe(db, recipe, body)
        db.add(recipe)
        db.flush()
        result = _recipe_result(recipe, "Added to Smidgen. The user can change it on its page there.")
        db.commit()
        return result


@server.tool(title="Change a recipe", annotations=CHANGES)
def update_recipe(
    ctx: Context,
    recipe_id: int,
    name: Annotated[Optional[str], Field(min_length=1, max_length=200)] = None,
    servings: Annotated[Optional[float], Field(gt=0, le=1000, description="How many servings it makes")] = None,
    ingredients: Annotated[
        Optional[list[Ingredient]],
        Field(description="All of its ingredients, in place of the ones it has. get_recipe shows them.",
              min_length=1, max_length=200),
    ] = None,
    cooked_weight_g: Annotated[
        Optional[float], Field(ge=0, le=1_000_000, description=COOKED_WEIGHT + " 0 when it isn't known after all.")
    ] = None,
    notes: Annotated[Optional[str], Field(max_length=20_000, description="An empty one takes the notes away")] = None,
    update_diary: Annotated[bool, Field(description=UPDATE_DIARY)] = False,
) -> dict[str, Any]:
    """
    Change a recipe in Smidgen. Give only what changes. Its nutrients are
    worked out again. A recipe can be changed by whoever added it, or an
    admin. Tell the user what you'll change first.
    """
    with visit(ctx, changes=True) as (db, user):
        recipe = _recipe(db, recipe_id)
        require_editable(recipe.food, user)
        current = [
            IngredientIn(food_id=line.food_id, amount=line.amount, unit=line.unit, unit_grams=line.unit_grams,
                         original_text=line.original_text)
            for line in recipe.ingredients
        ]
        weight = recipe.cooked_weight_g if cooked_weight_g is None else (cooked_weight_g or None)
        body = _recipe_in(
            name=name or recipe.food.name, servings=servings or recipe.servings, cooked_weight_g=weight,
            notes=recipe.notes if notes is None else (notes or None),
            ingredients=current if ingredients is None else _ingredients_in(db, ingredients),
        )
        fill_in_recipe(db, recipe, body)
        db.flush()
        update_recipes_using(db, recipe.food_id)
        if update_diary:
            update_past_entries(db, recipe.food)
        result = _recipe_result(recipe, "Changed. What's already logged with it was corrected too." if update_diary
                                else "Changed. What's already logged with it stays as it was.")
        db.commit()
        return result


# --- Tools that change Mealie ---

class PlanEntry(BaseModel):
    date: str = Field(description=DATE)
    meal: Literal[mealie.MEAL_PLAN_TYPES] = "dinner"  # type: ignore[valid-type]
    recipe_id: Optional[int] = Field(None, description="A recipe in Smidgen that came from Mealie")
    title: Optional[str] = Field(None, description="What the meal is, when it isn't one of Mealie's recipes",
                                 max_length=120)
    note: Optional[str] = Field(None, max_length=500)


@server.tool(
    title="Add to Mealie's meal plan",
    annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True),
)
def add_to_mealie_meal_plan(
    ctx: Context, entries: Annotated[list[PlanEntry], Field(min_length=1, max_length=28)]
) -> dict[str, Any]:
    """
    Put meals on the meal plan in Mealie: a recipe from Mealie by its ID in
    Smidgen, or a title for anything else.
    """
    with visit(ctx, changes=True) as (db, user):
        if not settings.mealie_configured:
            raise ToolError("Smidgen isn't connected to Mealie.")
        today = _today(db, user)
        planned = []
        for entry in entries:
            day = _day(entry.date, today)
            mealie_id, name = None, entry.title
            if entry.recipe_id is not None:
                recipe = _recipe(db, entry.recipe_id)
                if not recipe.mealie_id:
                    raise ToolError(f"{recipe.food.name} isn't from Mealie. Add it with a title instead.")
                mealie_id, name = recipe.mealie_id, recipe.food.name
            elif not entry.title:
                raise ToolError("Give each meal a recipe_id or a title.")
            mealie.add_to_meal_plan(day, entry.meal, mealie_id, "" if mealie_id else entry.title or "",
                                    entry.note or "")
            planned.append({"date": day.isoformat(), "meal": entry.meal, "what": name})
        return {"added": planned}


# --- The /mcp address ---

_handler: Optional[StreamableHTTPASGIApp] = None


@asynccontextmanager
async def running():
    """Runs the MCP server for as long as the app does. Each start gets its own session manager."""
    global _handler
    server.streamable_http_app(
        streamable_http_path="/", stateless_http=True, json_response=True,
        # It's reached at whatever name people give the server, and needs a token, not a cookie
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    manager = server.session_manager
    async with manager.run():
        _handler = StreamableHTTPASGIApp(manager)
        try:
            yield
        finally:
            _handler = None


def _who(token: Optional[str]) -> tuple[Optional[Caller], bool]:
    with database.SessionLocal() as session:
        return caller_for(session, token)


class Connector:
    """The /mcp address: checks the token or key, then hands the request to the MCP server"""

    async def __call__(self, scope, receive, send) -> None:
        request = Request(scope)
        token = token_from(request)
        caller, expired = await anyio.to_thread.run_sync(_who, token)
        if caller is None:
            base = connector_base(request)
            metadata = f"{base}/.well-known/oauth-protected-resource/mcp"
            challenge = f'Bearer resource_metadata="{metadata}", scope="read write"'
            if token:
                why = "The token has expired." if expired else "The token or key isn't valid."
                challenge += f', error="invalid_token", error_description="{why}"'
                body = {"error": "invalid_token", "error_description": why}
            else:
                body = {"error": "invalid_token", "error_description": "Sign in to Smidgen to use it."}
            await JSONResponse(body, status_code=401, headers={"WWW-Authenticate": challenge})(scope, receive, send)
            return
        if _handler is None:
            await JSONResponse({"error": "Smidgen is starting. Try again."}, status_code=503)(scope, receive, send)
            return
        await _handler({**scope, "smidgen.caller": caller}, receive, send)
