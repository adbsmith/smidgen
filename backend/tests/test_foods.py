"""Adding your own foods, and recipes made from foods."""
import pytest

BREAD = {
    "name": "Sourdough", "brand": "Corner Bakery",
    "nutrients": {"energy": 250, "protein": 9, "carbs": 50, "iron": 3},
    "servings": [{"label": "slice", "grams": 45}],
}


@pytest.fixture
def bread(client):
    return client.post("/api/foods", json=BREAD).json()


def test_adding_and_changing_a_food(client, bread):
    assert bread["calories"] == 250
    assert [u["label"] for u in bread["units"]] == ["slice", "g", "oz", "lb", "kg"]
    assert bread["can_edit"] is True
    changed = client.put(f"/api/foods/{bread['id']}", json=BREAD | {"name": "Rye", "servings": []}).json()
    assert changed["name"] == "Rye"
    assert [u["label"] for u in changed["units"]] == ["g", "oz", "lb", "kg"]
    assert [f["name"] for f in client.get("/api/foods").json()] == ["Rye"]
    assert client.get("/api/foods/search", params={"q": "rye"}).json()[0]["id"] == bread["id"]
    assert client.get("/api/foods/search", params={"q": "sourdough"}).json() == [], "the search index follows"


def test_foods_are_shared_but_only_their_owner_or_an_admin_changes_them(client, other, bread, foods):
    assert other.get("/api/foods/search", params={"q": "sourdough"}).json()[0]["id"] == bread["id"]
    assert other.get(f"/api/foods/{bread['id']}").json()["can_edit"] is False
    assert other.put(f"/api/foods/{bread['id']}", json=BREAD).status_code == 403
    assert other.delete(f"/api/foods/{bread['id']}").status_code == 403

    theirs = other.post("/api/foods", json=BREAD | {"name": "Alex's loaf"}).json()
    assert client.put(f"/api/foods/{theirs['id']}", json=BREAD).status_code == 200
    assert client.put(f"/api/foods/{foods('Bananas')}", json=BREAD).status_code == 403, "USDA foods are read-only"


def test_changing_a_food_leaves_the_past_alone_unless_asked(client, bread):
    entry = client.post("/api/diary/2026-12-18/entries", json={
        "food_id": bread["id"], "amount": 2, "unit": "slice", "meal": "lunch",
    }).json()

    def logged():
        return client.get("/api/diary/2026-12-18").json()["meals"]["lunch"][0]

    better = BREAD | {"nutrients": {"energy": 260}}
    client.put(f"/api/foods/{bread['id']}", json=better)
    assert logged() == entry
    client.put(f"/api/foods/{bread['id']}", json=better | {"update_diary": True})
    assert logged()["nutrients"] == {"energy": 234}


def test_a_food_that_turns_out_to_be_a_supplement(client):
    pill = {
        "name": "Vitamin C", "base_unit": "serving", "servings": [{"label": "pill", "grams": 1}],
        "nutrients": {"vitamin_c": 50000},
    }
    food = client.post("/api/foods", json=pill).json()
    client.post("/api/diary/2026-12-18/entries", json={
        "food_id": food["id"], "amount": 1, "unit": "pill", "meal": "breakfast",
    })

    def supplements():
        return client.get("/api/diary/2026-12-18").json()["supplements"]

    client.put(f"/api/foods/{food['id']}", json=pill | {"supplement": True})
    assert supplements() == {}
    client.put(f"/api/foods/{food['id']}", json=pill)
    client.put(f"/api/foods/{food['id']}", json=pill | {"supplement": True, "update_diary": True})
    assert supplements() == {"vitamin_c": 500}

    # Someone who'd rather have it with a meal can move it back, and it stays there
    entry = client.get("/api/diary/2026-12-18").json()["meals"]["supplements"][0]
    client.patch(f"/api/diary/entries/{entry['id']}", json={"meal": "breakfast"})
    client.put(f"/api/foods/{food['id']}", json=pill | {"supplement": True, "update_diary": True})
    assert supplements() == {}


def test_deleted_foods_stay_in_the_diary(client, bread):
    client.post("/api/diary/2026-12-18/entries", json={
        "food_id": bread["id"], "amount": 1, "unit": "slice", "meal": "lunch",
    })
    assert client.delete(f"/api/foods/{bread['id']}").status_code == 204
    assert client.get("/api/foods/search", params={"q": "sourdough"}).json() == []
    assert client.get("/api/foods").json() == []
    assert client.get("/api/foods/recent").json() == []
    assert client.get("/api/diary/2026-12-18").json()["totals"]["energy"] == pytest.approx(112.5)


def test_a_food_nobody_knows_the_weight_of(client):
    burrito = client.post("/api/foods", json={
        "name": "Burrito", "base_unit": "serving", "nutrients": {"energy": 71_000},
    }).json()
    assert [u["label"] for u in burrito["units"]] == ["serving"]
    entry = client.post("/api/diary/2026-12-18/entries", json={
        "food_id": burrito["id"], "amount": 0.5, "unit": "serving", "meal": "lunch",
    }).json()
    assert entry["nutrients"]["energy"] == 355


@pytest.mark.parametrize("changes, problem", [
    ({"nutrients": {"energy": -1}}, "negative"),
    ({"nutrients": {"unobtainium": 1}}, "unknown"),
    ({"name": "  "}, "Name"),
    ({"barcode": "123456789013"}, "barcode"),
    ({"servings": [{"label": "slice", "grams": 0}]}, "greater than 0"),
])
def test_mistakes_are_explained(client, changes, problem):
    response = client.post("/api/foods", json=BREAD | changes)
    assert response.status_code == 422
    assert problem.lower() in response.json()["detail"].lower()


# --- Recipes ---

@pytest.fixture
def rice_and_eggs(client, foods):
    return client.post("/api/recipes", json={
        "name": "Rice and eggs", "servings": 2,
        "ingredients": [
            {"food_id": foods("Rice, white, long-grain, regular, raw"), "amount": 1, "unit": "cup"},
            {"food_id": foods("Egg, whole, raw"), "amount": 2, "unit": "large"},
            {"food_id": foods("Salt"), "amount": 0.5, "unit": "tsp"},
        ],
    }).json()


def test_recipe_nutrients_are_the_sum_of_the_ingredients(rice_and_eggs):
    # 185 g rice at 365 kcal, 100 g egg at 143 kcal, 3 g salt
    assert rice_and_eggs["serving_grams"] == pytest.approx(144)
    assert rice_and_eggs["calories_per_serving"] == pytest.approx((185 * 3.65 + 143) / 2, rel=1e-4)
    per_100 = rice_and_eggs["nutrients"]
    assert per_100["protein"] == pytest.approx((185 * 0.0713 + 12.56) / 288 * 100, rel=1e-4)
    assert per_100["sodium"] == pytest.approx((142 + 3 * 387.58) / 288 * 100, rel=1e-4)


def test_recipe_says_which_nutrients_are_incomplete(rice_and_eggs):
    # The test rice has no sodium data. Salt has no vitamin D data either, but
    # there's too little of it to matter; the rice is what makes that incomplete.
    assert rice_and_eggs["incomplete"] == ["sodium", "vitamin_d"]


def test_cooked_weight_changes_weight_but_not_servings(client, foods):
    body = {
        "name": "Rice", "servings": 4, "cooked_weight_g": 555,
        "ingredients": [{"food_id": foods("Rice, white, long-grain, regular, raw"), "amount": 1, "unit": "cup"}],
    }
    recipe = client.post("/api/recipes", json=body).json()
    assert recipe["serving_grams"] == pytest.approx(138.75)
    assert recipe["calories_per_serving"] == pytest.approx(185 * 3.65 / 4, rel=1e-4)
    assert recipe["nutrients"]["energy"] == pytest.approx(365 * 185 / 555, rel=1e-4)


def test_logging_a_recipe(client, rice_and_eggs):
    entry = client.post("/api/diary/2026-12-18/entries", json={
        "food_id": rice_and_eggs["id"], "amount": 1, "unit": "serving", "meal": "dinner",
    }).json()
    assert entry["nutrients"]["energy"] == pytest.approx(rice_and_eggs["calories_per_serving"], rel=1e-4)
    today = client.get("/api/diary/2026-12-18").json()
    assert today["missing"]["sodium"] == [entry["id"]], "an incomplete total is marked in the diary too"


def test_recipes_inside_recipes_follow_changes(client, foods, bread, rice_and_eggs):
    toast = client.post("/api/recipes", json={
        "name": "Cheese toast", "servings": 1, "ingredients": [
            {"food_id": bread["id"], "amount": 1, "unit": "slice"},
            {"food_id": foods("Cheese"), "amount": 1, "unit": "oz"},
        ],
    }).json()
    brunch = client.post("/api/recipes", json={
        "name": "Brunch", "servings": 1, "ingredients": [
            {"food_id": toast["id"], "amount": 1, "unit": "serving"},
            {"food_id": rice_and_eggs["id"], "amount": 1, "unit": "serving"},
        ],
    }).json()
    assert brunch["calories_per_serving"] == pytest.approx(
        toast["calories_per_serving"] + rice_and_eggs["calories_per_serving"], rel=1e-4)

    client.put(f"/api/foods/{bread['id']}", json=BREAD | {"nutrients": {"energy": 350}})
    after = client.get(f"/api/recipes/{brunch['id']}").json()
    assert after["calories_per_serving"] - brunch["calories_per_serving"] == pytest.approx(45, rel=1e-3)


def test_a_recipe_cannot_contain_itself(client, rice_and_eggs):
    outer = client.post("/api/recipes", json={
        "name": "Outer", "servings": 1,
        "ingredients": [{"food_id": rice_and_eggs["id"], "amount": 1, "unit": "serving"}],
    }).json()
    for inner in (outer["id"], rice_and_eggs["id"]):
        response = client.put(f"/api/recipes/{rice_and_eggs['id']}", json={
            "name": "Rice and eggs", "servings": 2, "ingredients": [{"food_id": inner, "amount": 1, "unit": "g"}],
        })
        assert response.status_code == 422
        assert "contains this recipe" in response.json()["detail"]
    assert len(client.get(f"/api/recipes/{rice_and_eggs['id']}").json()["ingredients"]) == 3


def test_recipe_list_and_delete(client, other, rice_and_eggs):
    listed = client.get("/api/recipes").json()
    assert [(r["name"], r["servings"]) for r in listed] == [("Rice and eggs", 2)]
    assert "nutrients" not in listed[0]
    assert other.delete(f"/api/recipes/{rice_and_eggs['id']}").status_code == 403
    assert client.delete(f"/api/recipes/{rice_and_eggs['id']}").status_code == 204
    assert client.get("/api/recipes").json() == []
    assert client.get("/api/recipes/999").status_code == 404


def test_ingredients_can_have_their_own_unit(client, foods):
    recipe = client.post("/api/recipes", json={
        "name": "Packet", "servings": 1,
        "ingredients": [{"food_id": foods("Cheese"), "amount": 2, "unit": "pack", "unit_grams": 20,
                         "original_text": "2 packs cheese"}],
    }).json()
    assert recipe["calories_per_serving"] == pytest.approx(161.2, rel=1e-4)
    ingredient = recipe["ingredients"][0]
    assert (ingredient["unit"], ingredient["unit_grams"]) == ("pack", 20)
    assert ingredient["food"]["units"][0] == {"label": "pack", "grams": 20, "default_amount": 1, "custom": True}
