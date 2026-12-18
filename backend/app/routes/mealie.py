"""Recipes from Mealie."""
import re
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..foods import require_editable, set_ingredients, update_recipes_using, work_out_recipe
from ..models import Food, Recipe, User
from ..nutrients import clean, scale
from ..schemas import MealieImport, MealieLabelImport
from ..security import current_user
from ..sources import mealie
from .recipes import describe_recipe, new_recipe

router = APIRouter(prefix="/api/mealie", tags=["mealie"])

def check_slug(slug: str) -> str:
    """Slugs go into an address on the Mealie server, so only allow what they're made of."""
    if not re.fullmatch(r"[\w-]{1,300}", slug):
        raise HTTPException(404, "Mealie doesn't have that recipe.")
    return slug


@router.get("/recipes")
def list_recipes(
    search: str = Query("", max_length=100), page: int = Query(1, ge=1, le=1000),
    _: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        data = mealie.list_recipes(search, page)
    except mealie.MealieError as error:
        raise HTTPException(502, str(error)) from error
    imported = dict(db.execute(
        select(Recipe.mealie_id, Recipe.food_id).join(Recipe.food)
        .where(Recipe.mealie_id.in_([str(item["id"]) for item in data["items"]]), Food.hidden.is_(False))
    ).all())
    return {
        "page": page,
        "pages": data.get("total_pages") or 1,
        "total": data.get("total") or len(data["items"]),
        "recipes": [
            {
                "mealie_id": item["id"], "slug": item["slug"], "name": item["name"],
                "servings": mealie.servings_of(item),
                "image": item.get("image") or None,
                "recipe_id": imported.get(str(item["id"])),
            }
            for item in data["items"]
        ],
    }


@router.get("/recipes/{slug}")
def read_recipe(slug: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    """A recipe with a food suggested for each ingredient."""
    try:
        return mealie.draft(db, check_slug(slug))
    except mealie.MealieError as error:
        raise HTTPException(502, str(error)) from error


@router.get("/images/{recipe_id}")
def image(recipe_id: UUID, v: str = Query("", max_length=100), _: User = Depends(current_user)) -> Response:
    """A recipe's picture. It goes through this server so browsers don't need to reach Mealie themselves."""
    try:
        content = mealie.fetch_image(str(recipe_id), v)
    except mealie.MealieError as error:
        raise HTTPException(404, "There's no picture for that recipe.") from error
    return Response(content, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})


def find_or_start(db: Session, user: User, data: dict[str, Any]) -> Recipe:
    """The recipe imported from Mealie before, or a new one."""
    recipe = db.scalar(
        select(Recipe).join(Recipe.food).where(Recipe.mealie_id == str(data["id"]), Food.hidden.is_(False))
    )
    if recipe:
        require_editable(recipe.food, user)
    else:
        recipe = new_recipe(user)
        recipe.mealie_id = str(data["id"])
        db.add(recipe)
    recipe.mealie_slug = data["slug"]
    recipe.mealie_updated_at = data.get("updatedAt") or data.get("dateUpdated")
    return recipe


@router.post("/recipes/{slug}", status_code=201)
def import_recipe(
    slug: str, body: MealieImport, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Save a recipe with the ingredients someone checked."""
    try:
        data = mealie.fetch_recipe(check_slug(slug))
    except mealie.MealieError as error:
        raise HTTPException(502, str(error)) from error
    with db.no_autoflush:
        recipe = find_or_start(db, user, data)
        recipe.food.name, recipe.servings, recipe.cooked_weight_g = body.name, body.servings, body.cooked_weight_g
        recipe.from_label = False
        ingredients = [item.model_dump() for item in body.ingredients]
        set_ingredients(db, recipe, ingredients)
        work_out_recipe(recipe)
        mealie.remember(db, body.matches, ingredients)
    db.flush()
    update_recipes_using(db, recipe.food_id)
    db.commit()
    return describe_recipe(recipe, user)


@router.post("/recipes/{slug}/label", status_code=201)
def import_label(
    slug: str, body: MealieLabelImport, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Save a recipe with its own nutrition facts. Quicker, but without most vitamins and minerals."""
    try:
        data = mealie.fetch_recipe(check_slug(slug))
    except mealie.MealieError as error:
        raise HTTPException(502, str(error)) from error
    per_serving = mealie.label_nutrients(data)
    if "energy" not in per_serving:
        raise HTTPException(422, "This recipe has no nutrition facts in Mealie. Match its ingredients instead.")
    recipe = find_or_start(db, user, data)
    recipe.food.name, recipe.servings, recipe.cooked_weight_g = data["name"], body.servings, None
    recipe.from_label = True
    recipe.ingredients = []
    recipe.food.base_unit = "serving"
    recipe.food.servings = []
    recipe.food.nutrients = clean(scale(per_serving, 100))
    recipe.food.incomplete = []
    db.flush()
    update_recipes_using(db, recipe.food_id)
    db.commit()
    return describe_recipe(recipe, user)
