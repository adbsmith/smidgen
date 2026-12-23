"""The connector's tools, called the way an AI app calls them."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import connector
from app.config import settings
from app.main import app
from app.models import Food, Recipe
from app.nutrients import BY_KEY
from app.sources import mealie

ACCEPT = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
TODAY = dt.datetime.now(dt.UTC).date()


@pytest.fixture
def tool(client):
    """Calls a tool as an app connected with a key that may make changes. Gives the result."""
    key = client.post("/api/assistants/keys", json={"name": "Test", "can_change": True}).json()["key"]
    with TestClient(app) as apps:
        def call(tool_name, /, **arguments):
            answer = apps.post("/mcp", headers={"Authorization": f"Bearer {key}", **ACCEPT}, json={
                "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool_name, "arguments": arguments},
            })
            assert answer.status_code == 200, answer.text
            result = answer.json()["result"]
            if result["isError"]:
                return result["content"][0]["text"]
            return result["structuredContent"]

        call.apps, call.key = apps, key
        yield call


def rpc(tool, method, params=None):
    answer = tool.apps.post("/mcp", headers={"Authorization": f"Bearer {tool.key}", **ACCEPT}, json={
        "jsonrpc": "2.0", "id": 1, "method": method, "params": params or {},
    })
    return answer.json()["result"]


def test_what_the_connector_offers(tool):
    started = rpc(tool, "initialize", {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"},
    })
    assert started["serverInfo"]["name"] == "Smidgen" and "check_meal_plan" in started["instructions"]
    tools = {t["name"]: t for t in rpc(tool, "tools/list")["tools"]}
    assert set(tools) == {
        "get_day", "get_days", "get_targets", "get_shortages", "search_foods", "get_food", "list_recipes",
        "get_recipe", "check_meal_plan", "find_mealie_recipes", "get_mealie_meal_plan", "log_food",
        "remove_logged_food", "create_food", "update_food", "create_recipe", "update_recipe", "add_to_mealie_meal_plan",
    }
    changes = {name for name, t in tools.items() if not t["annotations"].get("readOnlyHint")}
    assert changes == {
        "log_food", "remove_logged_food", "create_food", "update_food", "create_recipe", "update_recipe",
        "add_to_mealie_meal_plan",
    }
    destroys = {name for name, t in tools.items() if t["annotations"].get("destructiveHint")}
    assert destroys == {"remove_logged_food", "update_food", "update_recipe"}
    # The meals and nutrients to choose from are spelled out for the app
    assert tools["log_food"]["inputSchema"]["properties"]["meal"]["enum"] == [
        "breakfast", "lunch", "dinner", "snacks", "supplements",
    ]


def test_logging_and_reading_a_day(tool, foods):
    logged = tool("log_food", meal="breakfast", items=[
        {"food_id": foods("Bananas"), "amount": 1, "unit": "medium"},
        {"food_id": foods("Egg, whole, cooked"), "amount": 100, "unit": "g"},
    ])
    assert logged["date"] == TODAY.isoformat() and [item["food"] for item in logged["logged"]] == [
        "Bananas, raw", "Egg, whole, cooked, hard-boiled",
    ]
    # "medium" is short for the banana's own unit
    assert logged["logged"][0]["unit"] == 'medium (7" to 7-7/8" long)' and logged["logged"][0]["calories"] == 105
    day = tool("get_day")
    assert [entry["food"] for entry in day["meals"]["breakfast"]] == ["Bananas, raw", "Egg, whole, cooked, hard-boiled"]
    totals = {row["key"]: row for row in day["totals"]}
    assert totals["energy"]["amount"] == 260 and totals["energy"]["unit"] == "kcal"
    assert totals["protein"]["amount"] == 13.9
    assert "Vitamin C" in day["incomplete"]
    assert tool("get_day", date="yesterday")["note"] == "Nothing was logged on this day."


def test_goals_and_how_amounts_compare(tool, client, foods):
    client.put("/api/profile", json={"sex": "female", "birth_date": "1990-05-01", "height_cm": 165, "weight_kg": 60})
    tool("log_food", meal="lunch", items=[{"food_id": foods("Salt"), "amount": 2, "unit": "tsp"}])
    totals = {row["key"]: row for row in tool("get_day")["totals"]}
    assert totals["sodium"]["status"] == "over limit" and totals["sodium"]["goal"] == "under 2300 mg"
    assert totals["fiber"]["status"] == "below goal" and totals["fiber"]["goal"].startswith("at least")
    assert totals["protein"]["goal"].count("–") == 1
    goals = tool("get_targets")
    assert {row["key"] for row in goals["goals"]} >= {"energy", "protein", "fiber", "sodium", "vitamin_c"}
    assert goals["about_the_user"]["weight_goal"] == "maintain"


def test_what_doesnt_work(tool, foods):
    wrong_unit = tool("log_food", meal="lunch", items=[{"food_id": foods("Bananas"), "amount": 1, "unit": "bushel"}])
    assert wrong_unit.startswith("Error executing tool log_food: Bananas, raw can't be measured in “bushel”. Use one of: ")
    assert "doesn't exist anymore" in tool("log_food", meal="lunch", items=[{"food_id": 99999999, "amount": 1, "unit": "g"}])
    assert "isn't a date" in tool("get_day", date="soon")
    assert "2 validation errors" in tool("log_food", meal="brunch", items=[])


def test_removing_food(tool, foods, other):
    entry = tool("log_food", meal="dinner", items=[{"food_id": foods("Onions"), "amount": 100, "unit": "g"}])
    entry_id = entry["logged"][0]["entry_id"]
    assert tool("remove_logged_food", entry_id=entry_id)["removed"]["food"] == "Onions, raw"
    assert "There's no entry" in tool("remove_logged_food", entry_id=entry_id)
    # Not someone else's
    theirs = other.post(f"/api/diary/{TODAY}/entries", json={
        "food_id": foods("Onions"), "amount": 1, "unit": "g", "meal": "lunch",
    }).json()
    assert "There's no entry" in tool("remove_logged_food", entry_id=theirs["id"])


def test_days_and_averages(tool, foods):
    for day in (TODAY - dt.timedelta(days=2), TODAY):
        tool("log_food", meal="lunch", date=day.isoformat(),
             items=[{"food_id": foods("Rice, white, long-grain, regular, cooked"), "amount": 200, "unit": "g"}])
    days = tool("get_days", start=(TODAY - dt.timedelta(days=6)).isoformat(), nutrients=["energy", "vitamin_c"])
    assert days["days_with_food"] == 2 and [d["Calories"] for d in days["days"]] == [260, 260]
    averages = {row["key"]: row for row in days["averages"]}
    assert averages["energy"]["amount"] == 260 and set(averages) <= {"energy", "vitamin_c"}
    assert "Vitamin C" in days["incomplete"]
    assert tool("get_days", start="2020-01-01").endswith("Ask for a year at most.")


def test_finding_foods_with_a_diet(tool, client, foods):
    found = tool("search_foods", query="banana")
    banana = next(food for food in found["foods"] if food["name"] == "Bananas, raw")
    assert banana["per_100_g"]["Calories"] == 89 and {"unit": "cup, mashed", "grams": 225} in banana["units"]
    assert "fits_your_diet" not in banana
    client.put("/api/diet", json={"diet": "vegan"})
    found = {food["name"]: food for food in tool("search_foods", query="egg")["foods"]}
    assert found["Egg, whole, raw, fresh"]["fits_your_diet"] is False
    egg = tool("get_food", food_id=foods("Egg, whole, raw"))
    assert egg["may_contain"] == ["eggs"] and egg["fits_your_diet"] is False
    assert {"nutrient": "Protein", "amount": 12.6, "unit": "g"} in egg["per_100_g"]
    assert tool("get_food", food_id=999999).startswith("Error executing tool get_food: There's no food")
    assert tool("search_foods", query="xyzzy")["note"].startswith("Nothing matched")


def test_recipes(tool, client, foods):
    made = client.post("/api/recipes", json={
        "name": "Banana rice", "servings": 2, "ingredients": [
            {"food_id": foods("Bananas"), "amount": 200, "unit": "g", "original_text": "2 small bananas"},
            {"food_id": foods("Rice, white, long-grain, regular, cooked"), "amount": 200, "unit": "g"},
        ],
    }).json()
    listed = tool("list_recipes")["recipes"]
    assert listed == [{
        "recipe_id": made["id"], "name": "Banana rice", "servings": 2,
        "per_serving": {"Calories": 219, "Protein": 3.78, "Total carbohydrate": 51, "Total fat": 0.61, "Fiber": 2.6},
        "from_mealie": False,
    }]
    assert tool("list_recipes", search="soup")["recipes"] == []
    recipe = tool("get_recipe", recipe_id=made["id"])
    assert [line["text"] for line in recipe["ingredients"]] == [
        "2 small bananas", "200 g Rice, white, long-grain, regular, cooked, enriched",
    ]
    assert recipe["ingredients"][0] | {"food_id": 0} == {
        "text": "2 small bananas", "food_id": 0, "food": "Bananas, raw", "amount": 200, "unit": "g",
    }
    assert {"nutrient": "Calories", "key": "energy", "amount": 219, "unit": "kcal"} in recipe["per_serving"]
    # And logged by the serving
    assert tool("log_food", meal="dinner", items=[{"food_id": made["id"], "amount": 1, "unit": "serving"}])[
        "logged"][0]["calories"] == 219


def test_adding_a_food_from_its_label(tool, client, session):
    added = tool(
        "create_food", name="Oat bar", brand="Trail Co", barcode="0036000291452",
        serving={"amount": 2, "unit": "bars", "weight": 42},
        nutrients={"energy": 190, "protein": 4, "carbs": 29, "fat": 7, "sodium": 140},
        percent_daily_value={"iron": 10, "calcium": 2, "sodium": 50},
        other_measures=[{"unit": "box", "weight": 252}],
    )
    assert (added["name"], added["brand"]) == ("Oat bar", "Trail Co") and "warning" not in added
    assert added["per_serving_size"] == {"Calories": 190, "Protein": 4, "Total carbohydrate": 29, "Total fat": 7}
    units = {unit["unit"]: unit["grams"] for unit in added["units"]}
    assert units["bars"] == 21 and units["box"] == 252
    food = session.get(Food, added["food_id"])
    assert (food.source, food.base_unit, food.barcode) == ("custom", "g", "0036000291452")
    # Per 100 g, and the % Daily Value as an amount. An amount that's given wins over a percentage.
    assert food.nutrients["energy"] == pytest.approx(190 / 42 * 100, rel=1e-4)
    assert food.nutrients["iron"] == pytest.approx(0.10 * BY_KEY["iron"].daily_value / 42 * 100, rel=1e-4)
    assert food.nutrients["sodium"] == pytest.approx(140 / 42 * 100, rel=1e-4)
    # It's like any food someone added on the website, and can be logged in its own unit
    assert client.get(f"/api/foods/{food.id}").json()["can_edit"] is True
    logged = tool("log_food", meal="snacks", items=[{"food_id": food.id, "amount": 1, "unit": "bars"}])
    assert logged["logged"][0]["calories"] == 95
    # A second one with the same barcode isn't added
    assert tool("create_food", name="Oat bar", barcode="036000291452", serving={}, nutrients={"energy": 1}) == (
        f"Error executing tool create_food: Smidgen has that barcode already, as Oat bar (food_id {food.id})."
    )


def test_adding_foods_of_other_kinds(tool, session):
    # A restaurant's dish, whose weight nobody knows
    burrito = tool(
        "create_food", name="Chicken burrito", brand="Taqueria Sol", serving={"unit": "burrito"},
        nutrients={"energy": 1050, "protein": 52, "carbs": 120, "fat": 38},
    )
    assert session.get(Food, burrito["food_id"]).base_unit == "serving"
    assert tool("log_food", meal="lunch", items=[
        {"food_id": burrito["food_id"], "amount": 1, "unit": "burrito"},
    ])["logged"][0]["calories"] == 1050
    # Figures per 100 g
    tofu = tool("create_food", name="Firm tofu", serving={"amount": 100, "unit": "g"}, nutrients={"energy": 144})
    tofu_food = session.get(Food, tofu["food_id"])
    assert (tofu_food.base_unit, tofu_food.nutrients, tofu_food.servings) == ("g", {"energy": 144}, [])
    # A serving size in a unit that every food has is still its serving size
    nuts = tool("create_food", name="Almonds", serving={"unit": "oz", "weight": 28}, nutrients={"energy": 164})
    assert nuts["units"][0] == {"unit": "oz", "grams": 28}
    crisps = tool("create_food", name="Crisps", serving={"amount": 30, "unit": "g"}, nutrients={"energy": 160})
    assert [(s.label, s.default_amount) for s in session.get(Food, crisps["food_id"]).servings] == [("g", 30)]
    # A supplement doesn't need calories
    vitamin = tool("create_food", name="Vitamin D", serving={"unit": "softgel"}, nutrients={"vitamin_d": 25},
                   supplement=True)
    assert session.get(Food, vitamin["food_id"]).supplement is True
    assert tool("log_food", meal="supplements", items=[
        {"food_id": vitamin["food_id"], "amount": 1, "unit": "softgel"},
    ])["logged"][0]["calories"] == 0
    # Calories that protein, carbohydrate, and fat don't add up to
    odd = tool("create_food", name="Odd bar", serving={"unit": "bar", "weight": 40},
               nutrients={"energy": 50, "protein": 10, "carbs": 20, "fat": 9})
    assert odd["warning"].startswith("Protein, carbohydrate, and fat come to about 201 kcal, not 50.")


@pytest.mark.parametrize(("arguments", "problem"), [
    ({"nutrients": {"protein": 4}}, "Give the calories in one serving size, as energy."),
    ({"nutrients": {"energy": 90}, "percent_daily_value": {"caffeine": 10}},
     "Caffeine has no Daily Value. Give it in mg instead."),
    ({"nutrients": {"energy": 90}, "barcode": "123"}, "That barcode isn't right. Check the number under the bars."),
    ({"nutrients": {"energy": -1}}, "validation error"),
    ({"nutrients": {"energy": 90, "vitamin_x": 1}}, "Smidgen has no nutrient called vitamin_x. It knows: energy, water,"),
    ({"nutrients": {"energy": 90}, "percent_daily_value": {"iron_pct": 5}}, "no nutrient called iron_pct."),
])
def test_foods_that_arent_added(tool, session, arguments, problem):
    answer = tool("create_food", name="Something", serving={"unit": "piece"}, **arguments)
    assert isinstance(answer, str) and problem in answer
    assert session.query(Food).filter_by(name="Something").count() == 0


def test_adding_a_recipe(tool, foods, client):
    oat_milk = tool("create_food", name="Oat milk", serving={"amount": 1, "unit": "cup", "weight": 240, "weight_unit": "ml"},
                    nutrients={"energy": 120, "protein": 3, "carbs": 16, "fat": 5})
    made = tool("create_recipe", name="Banana smoothie", servings=2, notes="Blend until smooth.", ingredients=[
        {"food_id": foods("Bananas"), "amount": 2, "unit": "medium", "text": "2 bananas"},
        {"food_id": oat_milk["food_id"], "amount": 1, "unit": "cup"},
    ])
    # A banana is 105 kcal, and the cup of oat milk 120
    assert made["name"] == "Banana smoothie" and made["servings"] == 2
    assert made["per_serving"]["Calories"] == round((2 * 105.02 + 120) / 2)
    assert "Vitamin C" in made["incomplete"]
    recipe = tool("get_recipe", recipe_id=made["recipe_id"])
    assert [line["text"] for line in recipe["ingredients"]] == ["2 bananas", "1 cup Oat milk"]
    assert recipe["notes"] == "Blend until smooth." and recipe["can_change"] is True
    assert client.get(f"/api/recipes/{made['recipe_id']}").json()["name"] == "Banana smoothie"
    assert tool("log_food", meal="breakfast", items=[
        {"food_id": made["recipe_id"], "amount": 1, "unit": "serving"},
    ])["logged"][0]["calories"] == made["per_serving"]["Calories"]
    # An ingredient in a unit the food doesn't come in
    wrong = tool("create_recipe", name="Banana bread", servings=8, ingredients=[
        {"food_id": foods("Bananas"), "amount": 1, "unit": "loaf"},
    ])
    assert wrong.startswith("Error executing tool create_recipe: Bananas, raw can't be measured in “loaf”. Use one of:")
    assert tool("create_recipe", name="Nothing", servings=1, ingredients=[{"food_id": 999999, "amount": 1, "unit": "g"}]) == (
        "Error executing tool create_recipe: That food doesn't exist anymore."
    )


def test_changing_a_food(tool, session, client):
    bar = tool(
        "create_food", name="Oat bar", serving={"amount": 2, "unit": "bars", "weight": 42},
        nutrients={"energy": 190, "protein": 4, "carbs": 29, "fat": 7, "sodium": 140},
        other_measures=[{"unit": "box", "weight": 252}],
    )
    food_id = bar["food_id"]
    logged = tool("log_food", meal="snacks", items=[{"food_id": food_id, "amount": 2, "unit": "bars"}])
    entry_id = logged["logged"][0]["entry_id"]
    # What an app reads before changing it: the label's serving size, and the amounts in one
    read = tool("get_food", food_id=food_id)
    assert read["serving_size"] == {"amount": 2, "unit": "bars", "weight": 42, "weight_unit": "g"}
    assert read["per_serving_size"] == {"energy": 190, "protein": 4, "carbs": 29, "fat": 7, "sodium": 140}
    assert read["other_measures"] == [{"unit": "box", "weight": 252}] and read["can_change"] is True

    # One number that was wrong. The rest stays as it was, and so does what's logged.
    changed = tool("update_food", food_id=food_id, nutrients={"energy": 200}, forget_nutrients=["sodium"])
    assert changed["per_serving_size"]["Calories"] == 200 and changed["note"].endswith("stays as it was.")
    food = session.get(Food, food_id)
    session.refresh(food)
    assert food.nutrients["energy"] == pytest.approx(200 / 42 * 100, rel=1e-4)
    assert food.nutrients["protein"] == pytest.approx(4 / 42 * 100, rel=1e-4) and "sodium" not in food.nutrients
    assert {unit["unit"] for unit in changed["units"]} >= {"bars", "box"}
    assert tool("get_day")["meals"]["snacks"][0]["calories"] == 190

    # The serving size was one bar all along: the label's numbers stay, so a bar has twice as much
    tool("update_food", food_id=food_id, serving={"amount": 1, "unit": "bar", "weight": 42}, name="Big oat bar",
         update_diary=True)
    session.refresh(food)
    assert food.name == "Big oat bar" and food.nutrients["energy"] == pytest.approx(200 / 42 * 100, rel=1e-4)
    assert {unit["label"]: unit["grams"] for unit in client.get(f"/api/foods/{food_id}").json()["units"]}["bar"] == 42
    # And what was logged, 2 of the old 21 g bars, was corrected to the new numbers
    day = tool("get_day")["meals"]["snacks"][0]
    assert (day["entry_id"], day["food"], day["calories"]) == (entry_id, "Big oat bar", 200)


def test_foods_that_cant_be_changed(tool, foods, client, other):
    usda = tool("update_food", food_id=foods("Bananas"), nutrients={"energy": 1})
    assert usda == "Error executing tool update_food: USDA foods can't be changed. Make a copy and change that instead."
    recipe = client.post("/api/recipes", json={"name": "Mash", "servings": 1, "ingredients": [
        {"food_id": foods("Bananas"), "amount": 100, "unit": "g"},
    ]}).json()
    assert tool("update_food", food_id=recipe["id"], nutrients={"energy": 1}) == (
        "Error executing tool update_food: Mash is a recipe. Change it with update_recipe."
    )
    # Someone else's food, for someone who isn't an admin
    theirs = client.post("/api/foods", json={"name": "Admin's bread", "nutrients": {"energy": 250}}).json()
    key = other.post("/api/assistants/keys", json={"name": "Alex's app", "can_change": True}).json()["key"]
    with TestClient(app) as apps:
        answer = apps.post("/mcp", headers={"Authorization": f"Bearer {key}", **ACCEPT}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "update_food", "arguments": {"food_id": theirs["id"], "nutrients": {"energy": 1}}},
        }).json()["result"]
    assert answer["content"][0]["text"] == (
        "Error executing tool update_food: Only the person who added this, or an admin, can change it."
    )


def test_changing_a_recipe(tool, foods):
    made = tool("create_recipe", name="Banana rice", servings=2, ingredients=[
        {"food_id": foods("Bananas"), "amount": 200, "unit": "g"},
        {"food_id": foods("Rice, white, long-grain, regular, cooked"), "amount": 200, "unit": "g"},
    ])
    assert made["per_serving"]["Calories"] == 219
    logged = tool("log_food", meal="dinner", items=[{"food_id": made["recipe_id"], "amount": 1, "unit": "serving"}])
    # It makes 4 servings, not 2. The ingredients stay.
    fewer = tool("update_recipe", recipe_id=made["recipe_id"], servings=4, notes="Mash the bananas into the rice.")
    assert fewer["per_serving"]["Calories"] == round(219 / 2) and fewer["note"].endswith("stays as it was.")
    recipe = tool("get_recipe", recipe_id=made["recipe_id"])
    assert len(recipe["ingredients"]) == 2 and recipe["notes"] == "Mash the bananas into the rice."
    # Half the rice, with the diary corrected too
    lines = [{key: line[key] for key in ("food_id", "amount", "unit")} for line in recipe["ingredients"]]
    lines[1]["amount"] = 100
    tool("update_recipe", recipe_id=made["recipe_id"], ingredients=lines, update_diary=True)
    # What was logged, 200 g of it, now has the new mix in it: 200 g of banana and 100 g of rice, 308 kcal in all
    day = tool("get_day")["meals"]["dinner"][0]
    assert day["entry_id"] == logged["logged"][0]["entry_id"] and day["calories"] == round(308.04 * 200 / 300)
    assert tool("update_recipe", recipe_id=999999, servings=1) == (
        "Error executing tool update_recipe: There's no recipe 999999 in Smidgen. Use list_recipes to find one."
    )


def test_only_apps_that_may_make_changes_add_foods(client, foods):
    key = client.post("/api/assistants/keys", json={"name": "Reader", "can_change": False}).json()["key"]
    with TestClient(app) as apps:
        answer = apps.post("/mcp", headers={"Authorization": f"Bearer {key}", **ACCEPT}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "create_recipe", "arguments": {
                "name": "Bananas", "servings": 1, "ingredients": [{"food_id": foods("Bananas"), "amount": 1, "unit": "g"}],
            }},
        }).json()["result"]
    assert answer["isError"] and "without permission to make changes" in answer["content"][0]["text"]


def test_checking_a_meal_plan(tool, client, foods):
    client.put("/api/profile", json={"sex": "male", "birth_date": "1985-01-01", "height_cm": 180, "weight_kg": 80})
    tool("log_food", meal="breakfast", items=[{"food_id": foods("Bananas"), "amount": 1, "unit": "medium"}])
    plan = tool("check_meal_plan", days=[
        {"date": "today", "with_logged": True, "items": [{"food_id": foods("Beef"), "amount": 200, "unit": "g"}]},
        {"date": (TODAY + dt.timedelta(days=1)).isoformat(),
         "items": [{"food_id": foods("Cheese, cheddar"), "amount": 50, "unit": "g"}]},
    ])
    first, second = plan["days"]
    totals = {row["key"]: row for row in first["totals"]}
    # The banana that was logged, and the beef
    assert totals["energy"]["amount"] == round(105.02 + 418)
    assert "Fiber" in first["below_goal"] and first["items"] == [
        {"name": "Beef, chuck, roast, cooked", "amount": 200, "unit": "g", "calories": 418},
    ]
    assert {row["key"]: row for row in second["totals"]}["sodium"]["amount"] == 310
    assert plan["average_per_day"]["totals"][0]["nutrient"] == "Calories"
    # Nothing was logged
    assert [entry["food"] for entry in tool("get_day")["meals"]["breakfast"]] == ["Bananas, raw"]
    client.put("/api/diet", json={"diet": "vegetarian"})
    warned = tool("check_meal_plan", days=[{"items": [{"food_id": foods("Beef"), "amount": 100, "unit": "g"}]}])
    assert warned["days"][0]["items"][0]["fits_your_diet"] is False and "warning" in warned
    assert "can't be measured" in tool("check_meal_plan", days=[{"items": [
        {"food_id": foods("Beef"), "amount": 1, "unit": "slice"},
    ]}])


def test_shortages(tool, foods):
    assert tool("get_shortages")["note"].startswith("Smidgen needs at least 3 days")
    # Days count once they have at least half the day's calories
    for days in (1, 2, 3):
        tool("log_food", meal="lunch", date=(TODAY - dt.timedelta(days=days)).isoformat(),
             items=[{"food_id": foods("Rice, white, long-grain, regular, cooked"), "amount": 1500, "unit": "g"}])
    found = tool("get_shortages")
    assert found["days_logged"] == 3 and found["to"] == (TODAY - dt.timedelta(days=1)).isoformat()
    short = {row["key"]: row for row in found["short"]}
    assert short["protein"]["goal"] > short["protein"]["average"] == 40.4
    assert "Vitamin C" in found["not_enough_data"]


# --- Mealie ---

@pytest.fixture
def plan(monkeypatch):
    """Stands in for Mealie's meal plan"""
    monkeypatch.setattr(settings, "mealie_url", "http://mealie.test")
    monkeypatch.setattr(settings, "mealie_api_token", "token")
    added = []
    monkeypatch.setattr(mealie, "meal_plan", lambda start, end: [
        {"date": start.isoformat(), "entryType": "dinner", "recipeId": "uuid-1", "recipe": {"name": "Cheesy rice"}},
        {"date": start.isoformat(), "entryType": "lunch", "title": "Leftovers", "text": "From Sunday"},
    ])
    monkeypatch.setattr(mealie, "add_to_meal_plan", lambda *args: added.append(args) or {})
    monkeypatch.setattr(mealie, "list_recipes", lambda search="", per_page=30: {
        "items": [{"id": "uuid-1", "name": "Cheesy rice", "slug": "cheesy-rice"},
                  {"id": "uuid-2", "name": "Lentil soup", "slug": "lentil-soup"}], "total": 2,
    })
    return added


@pytest.fixture
def from_mealie(client, foods, session):
    made = client.post("/api/recipes", json={"name": "Cheesy rice", "servings": 4, "ingredients": [
        {"food_id": foods("Rice, white, long-grain, regular, cooked"), "amount": 400, "unit": "g"},
    ]}).json()
    session.get(Recipe, made["id"]).mealie_id = "uuid-1"
    session.commit()
    return made["id"]


def test_reading_mealies_meal_plan(tool, plan, from_mealie):
    planned = tool("get_mealie_meal_plan", start="2026-12-21")
    assert planned["end"] == "2026-12-27" and planned["planned"] == [
        {"date": "2026-12-21", "meal": "dinner", "title": "Cheesy rice", "note": None, "recipe_id": from_mealie},
        {"date": "2026-12-21", "meal": "lunch", "title": "Leftovers", "note": "From Sunday", "recipe_id": None},
    ]
    found = tool("find_mealie_recipes", search="rice")
    assert found["recipes"][0] == {"name": "Cheesy rice", "slug": "cheesy-rice", "recipe_id": from_mealie}
    assert found["recipes"][1]["recipe_id"] is None


def test_adding_to_mealies_meal_plan(tool, client, plan, from_mealie, foods):
    added = tool("add_to_mealie_meal_plan", entries=[
        {"date": "2026-12-23", "meal": "dinner", "recipe_id": from_mealie},
        {"date": "2026-12-24", "meal": "lunch", "title": "Salad from the deli", "note": "Get extra dressing"},
    ])
    assert added["added"] == [
        {"date": "2026-12-23", "meal": "dinner", "what": "Cheesy rice"},
        {"date": "2026-12-24", "meal": "lunch", "what": "Salad from the deli"},
    ]
    assert plan == [
        (dt.date(2026, 12, 23), "dinner", "uuid-1", "", ""),
        (dt.date(2026, 12, 24), "lunch", None, "Salad from the deli", "Get extra dressing"),
    ]
    own = client.post("/api/recipes", json={"name": "Toast", "servings": 1, "ingredients": [
        {"food_id": foods("Rice, white, long-grain, regular, cooked"), "amount": 100, "unit": "g"},
    ]}).json()
    assert "isn't from Mealie" in tool("add_to_mealie_meal_plan", entries=[{"date": "today", "recipe_id": own["id"]}])
    assert "a recipe_id or a title" in tool("add_to_mealie_meal_plan", entries=[{"date": "today"}])


def test_without_mealie(tool):
    assert "isn't connected to Mealie" in tool("get_mealie_meal_plan")
    assert "isn't connected to Mealie" in tool("add_to_mealie_meal_plan", entries=[{"date": "today", "title": "Soup"}])


def test_mealies_errors_reach_the_app(tool, monkeypatch, plan):
    def broken(*_args, **_kwargs):
        raise mealie.MealieError("Couldn't reach Mealie at http://mealie.test. Check that it's running.")

    monkeypatch.setattr(mealie, "meal_plan", broken)
    assert "Couldn't reach Mealie" in tool("get_mealie_meal_plan")


def test_dates_are_in_the_users_time_zone(tool, client, session):
    from app.models import User
    from app.profiles import get_profile
    user = session.query(User).one()
    get_profile(session, user).timezone = "Pacific/Kiritimati"
    session.commit()
    kiritimati = dt.datetime.now(dt.timezone(dt.timedelta(hours=14))).date()
    assert tool("get_day")["date"] == kiritimati.isoformat()
    assert connector.number(1234.4) == 1234 and connector.number(45.66) == 45.7 and connector.number(7.891) == 7.89
