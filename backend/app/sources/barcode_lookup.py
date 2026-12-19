"""
Finds packaged foods by barcode.

Looks on this server first, then in Open Food Facts, then in the USDA's
branded foods if there's an FDC_API_KEY. What's found online is saved here, so
each product is only looked up once.
"""
import logging
import re
from typing import Any, Optional

import httpx2
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import __version__
from ..config import settings
from ..foods import set_servings
from ..models import Food, User
from ..nutrients import GRAMS_PER_UNIT, NUTRIENTS, clean
from .usda import to_nutrients

logger = logging.getLogger(__name__)

# Version 2 of the API, because version 3's nutrition format is still changing.
# https://openfoodfacts.github.io/openfoodfacts-server/api/ref-api-and-product-schema-change-log/
OFF_URL = "https://world.openfoodfacts.org/api/v2/product/{barcode}"
OFF_FIELDS = (
    "code,product_name,product_name_en,generic_name,brands,quantity,serving_size,serving_quantity,"
    "serving_quantity_unit,nutrition_data_per,nutriments,countries_tags,categories_tags"
)
FDC_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"

KJ_PER_KCAL = 4.184
ALCOHOL_DENSITY = 0.789
# Labels here give carbohydrate with fiber included, as the USDA does. Labels
# elsewhere leave fiber out.
TOTAL_CARB_COUNTRIES = {"en:united-states", "en:canada"}


class LookupFailed(Exception):
    """A database couldn't be reached, which isn't the same as not having the product."""


def user_agent() -> str:
    contact = f" ({settings.contact_email})" if settings.contact_email else ""
    return f"smidgen/{__version__}{contact}"


def get_json(url: str, params: dict[str, Any], api_key: str = "") -> Optional[dict[str, Any]]:
    """Fetch JSON. None if the product isn't there."""
    headers = {"User-Agent": user_agent()}
    if api_key:
        # In a header rather than the address, because addresses end up in logs
        headers["X-Api-Key"] = api_key
    try:
        with httpx2.Client(timeout=10, follow_redirects=True, headers=headers) as client:
            response = client.get(url, params=params)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return response.json()
    except (httpx2.HTTPError, ValueError) as error:
        logger.warning("Barcode lookup at %s failed: %s", url.split("/")[2], type(error).__name__)
        raise LookupFailed from error


def _number(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# --- Open Food Facts ---

def off_nutrients(product: dict[str, Any]) -> dict[str, float]:
    """The nutrients per 100 g (or 100 ml) in an Open Food Facts product."""
    facts = product.get("nutriments") or {}

    def per_100(name: str) -> Optional[float]:
        return _number(facts.get(f"{name}_100g"))

    result: dict[str, float] = {}
    for nutrient in NUTRIENTS:
        amount = per_100(nutrient.off) if nutrient.off else None
        if amount is not None and nutrient.unit in GRAMS_PER_UNIT:
            result[nutrient.key] = amount / GRAMS_PER_UNIT[nutrient.unit]

    energy = per_100("energy-kcal")
    if energy is None and (kilojoules := per_100("energy-kj") or per_100("energy")) is not None:
        energy = kilojoules / KJ_PER_KCAL
    if energy is not None:
        result["energy"] = energy

    if "sodium" not in result and (salt := per_100("salt")) is not None:
        result["sodium"] = salt / 2.5 * 1000
    if "folate" not in result and (folates := per_100("folates")) is not None:
        result["folate"] = folates * 1e6
    fish = [per_100("eicosapentaenoic-acid"), per_100("docosahexaenoic-acid")]
    if None not in fish:
        result["epa_dha"] = sum(fish) * 1000
    # Given as a percentage by volume
    if "alcohol" in result:
        result["alcohol"] *= ALCOHOL_DENSITY

    total = per_100("carbohydrates-total")
    if total is not None:
        result["carbs"] = total
    elif "carbs" in result and not TOTAL_CARB_COUNTRIES & set(product.get("countries_tags") or []):
        result["carbs"] += result.get("fiber", 0)
    return clean(result)


def _measure(text: str) -> str:
    """The household part of a serving size: "2 cookies" from "2 cookies (28 g)"."""
    text = re.sub(r"\(?\s*\d+(?:[.,]\d+)?\s*(?:g|gr|grams?|ml|oz|fl\.? ?oz|onz)\b\.?\s*\)?", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip(" ,;/|()-")


def off_food(barcode: str, product: dict[str, Any]) -> Optional[Food]:
    """An Open Food Facts product as a food, or None if it says nothing. The name or the calories can be missing."""
    name = (product.get("product_name_en") or product.get("product_name") or product.get("generic_name") or "").strip()
    nutrients = off_nutrients(product)
    if not name and "energy" not in nutrients:
        return None

    food = Food(
        source="openfoodfacts", source_ref=barcode, barcode=barcode, incomplete=[],
        name=name[:200],
        brand=(product.get("brands") or "").split(",")[0].strip()[:200] or None,
        base_unit="ml" if str(product.get("serving_quantity_unit") or "").lower() == "ml" else "g",
        nutrients=nutrients,
    )
    size, grams = str(product.get("serving_size") or "").strip(), _number(product.get("serving_quantity"))
    if grams and 0 < grams < 5000:
        measure = _measure(size)
        set_servings(food, [{"label": f"serving ({measure})"[:100] if measure else "serving", "grams": grams}])
    return food


def find_in_open_food_facts(barcode: str) -> Optional[Food]:
    data = get_json(OFF_URL.format(barcode=barcode), {"fields": OFF_FIELDS})
    product = (data or {}).get("product")
    return off_food(barcode, product) if product else None


# --- USDA branded foods ---

def fdc_food(barcode: str, item: dict[str, Any]) -> Optional[Food]:
    """A USDA branded food as a food, or None if it has no name. The calories can be missing."""
    amounts = {}
    for fact in item.get("foodNutrients") or []:
        amount = _number(fact.get("value"))
        if fact.get("nutrientNumber") and amount is not None:
            amounts[str(fact["nutrientNumber"])] = amount
    if not item.get("description"):
        return None

    unit = str(item.get("servingSizeUnit") or "").lower()
    food = Food(
        source="usda_branded", source_ref=barcode, barcode=barcode, incomplete=[],
        # Names come in capitals
        name=item["description"].strip().capitalize()[:200],
        brand=(item.get("brandName") or item.get("brandOwner") or "").strip().title()[:200] or None,
        base_unit="ml" if unit in ("ml", "mlt") else "g",
        nutrients=to_nutrients(amounts),
    )
    grams = _number(item.get("servingSize"))
    if grams and grams > 0 and unit in ("g", "grm", "ml", "mlt"):
        measure = str(item.get("householdServingFullText") or "").strip().lower()
        set_servings(food, [{"label": f"serving ({measure})"[:100] if measure else "serving", "grams": grams}])
    return food


def find_in_usda_branded(barcode: str) -> Optional[Food]:
    params = {"query": barcode.lstrip("0"), "dataType": "Branded", "pageSize": 10}
    data = get_json(FDC_URL, params, api_key=settings.fdc_api_key)
    for item in (data or {}).get("foods") or []:
        # It's a text search, so make sure it's the same product
        if str(item.get("gtinUpc") or "").lstrip("0") == barcode.lstrip("0"):
            return fdc_food(barcode, item)
    return None


# --- Looking in each place in turn ---

def look_up(db: Session, barcode: str, user: User) -> tuple[Optional[Food], Optional[str]]:
    """
    The food with a barcode, and what's wrong if something is.

    That's "not_found", "offline" when a database couldn't be reached, or
    "incomplete" for a product without a name or calories. What is known about
    such a product comes along, but isn't saved.
    """
    # Your own foods first, so a corrected copy wins over the original
    food = db.scalar(
        select(Food).where(Food.barcode == barcode, Food.hidden.is_(False))
        .order_by(Food.source != "custom", Food.id.desc()).limit(1)
    )
    if food:
        return food, None

    finders = []
    if settings.open_food_facts:
        finders.append(find_in_open_food_facts)
    if settings.fdc_api_key:
        finders.append(find_in_usda_branded)

    problem, known = "not_found", None
    for find in finders:
        try:
            food = find(barcode)
        except LookupFailed:
            problem = "offline"
            continue
        if food and not (food.name and "energy" in food.nutrients):
            known = known or food
        elif food:
            # Someone may have deleted it here before
            old = db.scalar(select(Food).where(Food.source == food.source, Food.source_ref == food.source_ref))
            if old:
                old.hidden = False
                return old, None
            food.created_by = user.id
            db.add(food)
            db.flush()
            return food, None
    return known, "incomplete" if known else problem
