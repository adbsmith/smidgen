"""Recipes: foods made of other foods."""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..db import get_db
from ..foods import (
    describe,
    get_food,
    require_editable,
    set_ingredients,
    unit_options,
    update_past_entries,
    update_recipes_using,
    work_out_recipe,
)
from ..models import Food, Recipe, RecipeIngredient, User
from ..schemas import RecipeChange, RecipeIn
from ..security import current_user

router = APIRouter(prefix="/api/recipes", tags=["recipes"])


def serving_grams(recipe: Recipe) -> float:
    """The weight of a serving, or 1 for recipes that are only known by the serving."""
    return next((unit["grams"] for unit in unit_options(recipe.food) if unit["label"] == "serving"), 0)


def describe_recipe(recipe: Recipe, user: User, detail: bool = True) -> dict[str, Any]:
    food = recipe.food
    grams = serving_grams(recipe)
    result = {
        **describe(food, user, detail=detail),
        "servings": recipe.servings,
        "serving_grams": grams,
        "calories_per_serving": food.nutrients.get("energy", 0) * grams / 100,
        "mealie_id": recipe.mealie_id,
        "from_label": recipe.from_label,
    }
    if detail:
        result |= {
            "cooked_weight_g": recipe.cooked_weight_g,
            "notes": recipe.notes,
            "mealie_slug": recipe.mealie_slug,
            "ingredients": [describe_ingredient(i) for i in recipe.ingredients],
        }
    return result


def describe_ingredient(ingredient: RecipeIngredient) -> dict[str, Any]:
    units = unit_options(ingredient.food)
    if ingredient.unit not in {unit["label"] for unit in units}:
        units.insert(0, {"label": ingredient.unit, "grams": ingredient.unit_grams, "default_amount": 1})
    return {
        "food": {**describe(ingredient.food), "units": units},
        "amount": ingredient.amount,
        "unit": ingredient.unit,
        "unit_grams": ingredient.unit_grams,
        "original_text": ingredient.original_text,
    }


def get_recipe(recipe_id: int, db: Session = Depends(get_db)) -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(404, "That recipe doesn't exist anymore.")
    return recipe


@router.get("")
def list_recipes(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    recipes = db.scalars(
        select(Recipe).join(Recipe.food).options(joinedload(Recipe.food))
        .where(Food.hidden.is_(False)).order_by(func.lower(Food.name))
    )
    return [describe_recipe(recipe, user, detail=False) for recipe in recipes]


@router.get("/{recipe_id}")
def read_recipe(recipe: Recipe = Depends(get_recipe), user: User = Depends(current_user)) -> dict[str, Any]:
    return describe_recipe(recipe, user)


def apply(db: Session, recipe: Recipe, body: RecipeIn) -> None:
    recipe.food.name = body.name
    recipe.servings = body.servings
    recipe.cooked_weight_g = body.cooked_weight_g
    recipe.notes = body.notes
    recipe.from_label = False
    set_ingredients(db, recipe, [i.model_dump() for i in body.ingredients])
    work_out_recipe(recipe)


def new_recipe(user: User) -> Recipe:
    return Recipe(food=Food(source="recipe", name="", created_by=user.id, base_unit="g", nutrients={}, incomplete=[]))


@router.post("", status_code=201)
def add_recipe(
    body: RecipeIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    recipe = new_recipe(user)
    apply(db, recipe, body)
    db.add(recipe)
    db.commit()
    return describe_recipe(recipe, user)


@router.put("/{recipe_id}")
def change_recipe(
    body: RecipeChange, recipe: Recipe = Depends(get_recipe),
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_editable(recipe.food, user)
    apply(db, recipe, body)
    db.flush()
    update_recipes_using(db, recipe.food_id)
    if body.update_diary:
        update_past_entries(db, recipe.food)
    db.commit()
    return describe_recipe(recipe, user)


@router.delete("/{recipe_id}", status_code=204)
def delete_recipe(
    recipe: Recipe = Depends(get_recipe), user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    """Take a recipe out of search. Diaries that have it keep it."""
    food = get_food(db, recipe.food_id)
    require_editable(food, user)
    food.hidden = True
    db.commit()
