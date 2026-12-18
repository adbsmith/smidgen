"""
Fills a new server for the tests: one person, a product with a barcode, and
something in today's diary to look at.

Run it in backend, with the server's DATA_DIR and its address.
"""
import sys
from datetime import datetime

import httpx2

from app import db
from app.sources.usda import set_state

server = httpx2.Client(base_url=sys.argv[1] + "/api", headers={"X-Requested-With": "smidgen"}, timeout=60)


def ask(method, path, **data):
    response = server.request(method, path, json=data)
    if response.is_error:
        sys.exit(f"{method} {path}: {response.status_code} {response.text}")
    return response.json()


ask("POST", "/setup", username="sam", password="only-for-this-test")
ask("PUT", "/profile", sex="female", birth_date="1990-05-04", height_cm=170, weight_kg=68)

# A 100 g serving, so the amounts in the test are the ones here
ask("POST", "/foods", name="Oat and almond bar", brand="Northfield", barcode="0012345678905", base_unit="g",
    servings=[{"label": "bar", "grams": 100}],
    nutrients={"energy": 412, "protein": 11, "carbs": 52, "fat": 18, "fiber": 7, "sugars": 14, "iron": 4.2,
               "vitamin_d": 1.5, "sodium": 210, "cholesterol": 0, "added_sugars": 9})

today = datetime.now().date()
for meal, name, serving, energy, protein, carbs, fat in [
    ("breakfast", "Oatmeal with blueberries", "bowl", 285, 9, 52, 5),
    ("breakfast", "Coffee with milk", "cup", 42, 3, 4, 2),
    ("lunch", "Lentil soup", "bowl", 318, 19, 44, 7),
    ("lunch", "Whole wheat bread", "slice", 81, 4, 14, 1),
]:
    food = ask("POST", "/foods", name=name, base_unit="serving", servings=[{"label": serving, "grams": 1}],
               nutrients={"energy": energy * 100, "protein": protein * 100, "carbs": carbs * 100, "fat": fat * 100})
    ask("POST", f"/diary/{today}/entries", meal=meal, food_id=food["id"], amount=1, unit=serving)

# The USDA's foods aren't needed here. Without this, every page says they're still on their way.
with db.SessionLocal() as session:
    set_state(session, "usda_foods", {"status": "ready", "count": 0, "version": "none"})
    session.commit()
