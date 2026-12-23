"""Creating, changing, and describing foods and recipes."""
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import DiaryEntry, Food, Recipe, RecipeIngredient, Serving, User
from .nutrients import clean, scale
from .units import basic_units, canonical, converted_units, weight_units

# An ingredient this small doesn't make a recipe's total noticeably wrong when
# it has no data for a nutrient: the vitamins in a pinch of salt, for example
NEGLIGIBLE_SHARE = 0.02

# What the app didn't know about a food in its first versions: how much of its
# omega-3 is ALA, and how much is EPA and DHA
ADDED_LATER = ("ala", "epa_dha")


def get_food(db: Session, food_id: int) -> Food:
    food = db.get(Food, food_id)
    if food is None:
        raise HTTPException(404, "That food doesn't exist anymore.")
    return food


def can_edit(food: Food, user: User) -> bool:
    """USDA foods are read-only. Anything else can be changed by whoever added it, or an admin."""
    return food.source != "usda" and (user.is_admin or food.created_by == user.id)


def require_editable(food: Food, user: User) -> None:
    if food.source == "usda":
        raise HTTPException(403, "USDA foods can't be changed. Make a copy and change that instead.")
    if not can_edit(food, user):
        raise HTTPException(403, "Only the person who added this, or an admin, can change it.")


def unit_options(food: Food) -> list[dict[str, Any]]:
    """
    Every unit a food can be logged in, with the weight of one: its own
    measures, the cups and spoons that come from one of those, and the units
    of weight or volume that any food like it has.
    """
    units = [
        {"label": s.label, "grams": s.grams, "default_amount": s.default_amount, "own": True} for s in food.servings
    ]
    taken = {unit["label"] for unit in units}
    for label, grams in converted_units(food.base_unit, [(s.label, s.grams) for s in food.servings]):
        if label not in taken:
            taken.add(label)
            units.append({"label": label, "grams": grams, "default_amount": 1, "own": False})
    return units + [
        {"label": label, "grams": grams, "default_amount": 100 if label in ("g", "ml") else 1, "own": False}
        for label, grams in weight_units(food.base_unit) if label not in taken
    ]


def find_unit(food: Food, start: str) -> Optional[dict[str, Any]]:
    """The food's unit by this name, or the first that starts with it: "cup" also finds "cup, chopped"."""
    units = unit_options(food)
    exact = (unit for unit in units if unit["label"] == start)
    return next(exact, None) or next((unit for unit in units if unit["label"].startswith(start)), None)


def recipe_unit(label: str, grams: Optional[float]) -> dict[str, Any]:
    """
    A unit that's in a recipe but isn't one of the food's own.

    Pounds and cups speak for themselves. For anything else, such as "pack",
    someone has to say what one weighs, so the weight may not be known yet.
    """
    return {"label": label, "grams": grams, "default_amount": 1, "custom": canonical(label) is None}


def grams_in(food: Food, unit: str, otherwise: Optional[float] = None) -> float:
    """The weight of one of a food's units, or the weight given for a unit it doesn't have."""
    for option in unit_options(food):
        if option["label"] == unit:
            return option["grams"]
    if otherwise:
        return otherwise
    raise HTTPException(422, f"{food.name} can't be measured in “{unit}”.")


def describe(food: Food, user: Optional[User] = None, detail: bool = True) -> dict[str, Any]:
    """A food the way the API returns it."""
    result = {
        "id": food.id,
        "source": food.source,
        "name": food.name,
        "brand": food.brand,
        "category": food.category,
        "base_unit": food.base_unit,
        "calories": food.nutrients.get("energy"),
        "units": unit_options(food),
        "hidden": food.hidden,
        "supplement": food.supplement,
    }
    if detail:
        result |= {
            "barcode": food.barcode,
            "nutrients": food.nutrients,
            "incomplete": food.incomplete,
            "checked": food.checked,
            "can_edit": bool(user and can_edit(food, user)),
        }
    return result


def set_servings(food: Food, servings: list[dict[str, Any]]) -> None:
    """
    Replace a food's household measures. The first is the serving size on its
    label, which can be in a unit that every food has, as in "1 oz (28 g)" or
    "30 g". After that, those units would only repeat what every food has.
    """
    labels: set[str] = set()
    food.servings = []
    for position, serving in enumerate(servings):
        label = serving["label"].strip()
        if not label or label in labels or (position and label in basic_units(food.base_unit)):
            continue
        labels.add(label)
        food.servings.append(Serving(
            label=label, grams=serving["grams"], default_amount=serving.get("default_amount") or 1, position=position
        ))


# --- Recipes ---

def work_out_recipe(recipe: Recipe) -> None:
    """
    Set a recipe's nutrients and serving size from its ingredients.

    Nutrients are per 100 g of the finished dish. Cooking changes how much a
    dish weighs, mostly by boiling off water, so logging by weight is only
    right with a cooked weight; logging by serving is right either way.
    """
    food = recipe.food
    if not recipe.from_label:
        food.base_unit = "g"
        total_grams = sum(i.grams for i in recipe.ingredients)
        weight = recipe.cooked_weight_g or total_grams
        totals: dict[str, float] = {}
        unknown: set[str] = set()
        keys = {key for i in recipe.ingredients for key in i.food.nutrients}
        for ingredient in recipe.ingredients:
            amounts = scale(ingredient.food.nutrients, ingredient.grams / 100)
            for key, amount in amounts.items():
                totals[key] = totals.get(key, 0) + amount
            share = ingredient.grams / total_grams if total_grams else 0
            if share >= NEGLIGIBLE_SHARE or ingredient.food.base_unit == "serving":
                unknown |= (keys - amounts.keys()) | set(ingredient.food.incomplete)
        food.nutrients = clean(scale(totals, 100 / weight)) if weight else {}
        food.incomplete = sorted(unknown & totals.keys())
        set_servings(food, [{"label": "serving", "grams": weight / recipe.servings}] if weight else [])


def recipes_using(db: Session, food_id: int) -> list[Recipe]:
    """The recipes that have a food as an ingredient."""
    return list(db.scalars(
        select(Recipe).where(Recipe.food_id.in_(
            select(RecipeIngredient.recipe_id).where(RecipeIngredient.food_id == food_id)
        ))
    ))


def update_recipes_using(db: Session, food_id: int) -> None:
    """Work out the recipes that use a food again, and the recipes that use those."""
    waiting, done = [food_id], set()
    while waiting:
        for recipe in recipes_using(db, waiting.pop()):
            if recipe.food_id not in done:
                done.add(recipe.food_id)
                work_out_recipe(recipe)
                waiting.append(recipe.food_id)
    db.flush()


def update_all_recipes(db: Session) -> None:
    """Work out every recipe again, after a change to many foods at once."""
    done: set[int] = set()

    def visit(recipe: Recipe) -> None:
        if recipe.food_id in done:
            return
        done.add(recipe.food_id)
        for ingredient in recipe.ingredients:
            # The ones it's made with go first
            if ingredient.food.recipe:
                visit(ingredient.food.recipe)
        work_out_recipe(recipe)

    for recipe in db.scalars(select(Recipe)):
        visit(recipe)
    db.flush()


def contains(db: Session, recipe_id: int, food_id: int) -> bool:
    """Whether a recipe is, or is made with, a certain food."""
    waiting, seen = [recipe_id], set()
    while waiting:
        current = waiting.pop()
        if current == food_id:
            return True
        if current in seen:
            continue
        seen.add(current)
        waiting += db.scalars(select(RecipeIngredient.food_id).where(RecipeIngredient.recipe_id == current))
    return False


def set_ingredients(db: Session, recipe: Recipe, ingredients: list[dict[str, Any]]) -> None:
    """Replace a recipe's ingredients."""
    if not ingredients:
        raise HTTPException(422, "Add at least one ingredient.")
    recipe.ingredients = []
    for position, item in enumerate(ingredients):
        food = get_food(db, item["food_id"])
        if recipe.food_id and contains(db, food.id, recipe.food_id):
            raise HTTPException(422, f"{food.name} can't be an ingredient, because it contains this recipe.")
        recipe.ingredients.append(RecipeIngredient(
            food=food,
            position=position,
            amount=item["amount"],
            unit=item["unit"],
            unit_grams=grams_in(food, item["unit"], otherwise=item.get("unit_grams")),
            original_text=item.get("original_text"),
        ))


# --- Diaries ---

def update_past_entries(db: Session, food: Food, move_to: Optional[str] = None) -> None:
    """Give a food's corrected nutrients to everything already logged with it. It can also move to another section."""
    for entry in db.scalars(select(DiaryEntry).where(DiaryEntry.food_id == food.id)).all():
        entry.name, entry.brand = food.name, food.brand
        entry.nutrients = scale(food.nutrients, entry.grams / 100)
        entry.incomplete = food.incomplete
        entry.meal = move_to or entry.meal


def bring_up_to_date(db: Session) -> None:
    """
    Pass on what's new in the USDA foods to recipes, and to what's already logged.

    Diaries only get nutrients that the app didn't know about at the time. What
    they were logged with stays the same.
    """
    update_all_recipes(db)
    changes = []
    for entry, food in db.execute(select(DiaryEntry, Food).join(Food, Food.id == DiaryEntry.food_id)):
        new = [key for key in ADDED_LATER if key in food.nutrients and key not in entry.nutrients]
        if not new:
            continue
        share = entry.grams / 100
        if entry.nutrients.get("omega_3") and food.nutrients.get("omega_3"):
            # Divided the way the food's is, in case that has been corrected since
            share = entry.nutrients["omega_3"] / food.nutrients["omega_3"]
        changes.append({
            "id": entry.id,
            "nutrients": entry.nutrients | clean({key: food.nutrients[key] * share for key in new}),
            "incomplete": sorted({*entry.incomplete, *(key for key in new if key in food.incomplete)}),
            # Apple Health has no place for these, so nothing has to be sent there again
            "updated_at": entry.updated_at,
        })
    if changes:
        db.execute(update(DiaryEntry), changes)
