"""Telling what's in a food, and leaving out what someone doesn't eat."""
import pytest

from app.diets import Avoided, contents, fits, forms, usda_contents
from app.models import Food, Recipe, RecipeIngredient

# The everyday foods that suggestions come from, by their real names and groups
EVERYDAY = [
    ("Nuts, almonds", "Nut and Seed Products", "tree_nut"),
    ("Nuts, cashew nuts, dry roasted, without salt added", "Nut and Seed Products", "tree_nut"),
    ("Nuts, hazelnuts or filberts", "Nut and Seed Products", "tree_nut"),
    ("Peanuts, all types, dry-roasted, without salt", "Legumes and Legume Products", "peanut"),
    ("Peanut butter, smooth style, without salt", "Legumes and Legume Products", "peanut"),
    ("Nuts, pistachio nuts, dry roasted, without salt added", "Nut and Seed Products", "tree_nut"),
    ("Nuts, walnuts, english", "Nut and Seed Products", "tree_nut"),
    ("Seeds, pumpkin and squash seed kernels, roasted, without salt", "Nut and Seed Products", ""),
    ("Seeds, sunflower seed kernels, dry roasted, without salt", "Nut and Seed Products", ""),
    ("Seeds, chia seeds, dried", "Nut and Seed Products", ""),
    ("Seeds, flaxseed", "Nut and Seed Products", ""),
    ("Beans, black, mature seeds, cooked, boiled, without salt", "Legumes and Legume Products", ""),
    ("Beans, kidney, red, mature seeds, cooked, boiled, without salt", "Legumes and Legume Products", ""),
    ("Beans, pinto, mature seeds, cooked, boiled, without salt", "Legumes and Legume Products", ""),
    ("Beans, white, mature seeds, cooked, boiled, without salt", "Legumes and Legume Products", ""),
    ("Chickpeas (garbanzo beans, bengal gram), mature seeds, cooked, boiled, without salt",
     "Legumes and Legume Products", ""),
    ("Lentils, mature seeds, cooked, boiled, without salt", "Legumes and Legume Products", ""),
    ("Peas, split, mature seeds, cooked, boiled, without salt", "Legumes and Legume Products", ""),
    ("Edamame, frozen, prepared", "Vegetables and Vegetable Products", "soy"),
    ("Tofu, raw, firm, prepared with calcium sulfate", "Legumes and Legume Products", "soy"),
    ("Tempeh", "Legumes and Legume Products", "soy"),
    ("Soymilk, original and vanilla, with added calcium, vitamins A and D", "Legumes and Legume Products", "soy"),
    ("Spinach, cooked, boiled, drained, without salt", "Vegetables and Vegetable Products", ""),
    ("Kale, cooked, boiled, drained, without salt", "Vegetables and Vegetable Products", ""),
    ("Collards, cooked, boiled, drained, without salt", "Vegetables and Vegetable Products", ""),
    ("Chard, swiss, cooked, boiled, drained, without salt", "Vegetables and Vegetable Products", ""),
    ("Broccoli, cooked, boiled, drained, without salt", "Vegetables and Vegetable Products", ""),
    ("Brussels sprouts, cooked, boiled, drained, without salt", "Vegetables and Vegetable Products", ""),
    ("Asparagus, cooked, boiled, drained", "Vegetables and Vegetable Products", ""),
    ("Peas, green, frozen, cooked, boiled, drained, without salt", "Vegetables and Vegetable Products", ""),
    ("Carrots, raw", "Vegetables and Vegetable Products", ""),
    ("Peppers, sweet, red, raw", "Vegetables and Vegetable Products", ""),
    ("Lettuce, cos or romaine, raw", "Vegetables and Vegetable Products", ""),
    ("Mushrooms, white, cooked, boiled, drained, without salt", "Vegetables and Vegetable Products", ""),
    ("Mushrooms, shiitake, cooked, without salt", "Vegetables and Vegetable Products", ""),
    ("Squash, winter, acorn, cooked, baked, without salt", "Vegetables and Vegetable Products", ""),
    ("Squash, winter, butternut, cooked, baked, without salt", "Vegetables and Vegetable Products", ""),
    ("Sweet potato, cooked, baked in skin, without salt", "Vegetables and Vegetable Products", ""),
    ("Potato, baked, flesh and skin, without salt", "Vegetables and Vegetable Products", ""),
    ("Beets, cooked, boiled, drained", "Vegetables and Vegetable Products", ""),
    ("Artichokes, (globe or french), cooked, boiled, drained, without salt", "Vegetables and Vegetable Products", ""),
    ("Avocados, raw, all commercial varieties", "Fruits and Fruit Juices", ""),
    ("Bananas, raw", "Fruits and Fruit Juices", ""),
    ("Oranges, raw, all commercial varieties", "Fruits and Fruit Juices", ""),
    ("Kiwifruit, green, raw", "Fruits and Fruit Juices", ""),
    ("Strawberries, raw", "Fruits and Fruit Juices", ""),
    ("Raspberries, raw", "Fruits and Fruit Juices", ""),
    ("Blackberries, raw", "Fruits and Fruit Juices", ""),
    ("Pears, raw", "Fruits and Fruit Juices", ""),
    ("Melons, cantaloupe, raw", "Fruits and Fruit Juices", ""),
    ("Papayas, raw", "Fruits and Fruit Juices", ""),
    ("Grapefruit, raw, pink and red, all areas", "Fruits and Fruit Juices", ""),
    ("Plums, dried (prunes), uncooked", "Fruits and Fruit Juices", ""),
    ("Cereals, oats, regular and quick, unenriched, cooked with water (includes boiling and microwaving), "
     "without salt", "Breakfast Cereals", "gluten"),
    ("Rice, brown, long-grain, cooked", "Cereal Grains and Pasta", ""),
    ("Quinoa, cooked", "Cereal Grains and Pasta", ""),
    ("Barley, pearled, cooked", "Cereal Grains and Pasta", "gluten"),
    ("Spaghetti, whole-wheat, cooked", "Cereal Grains and Pasta", "gluten wheat"),
    # Bread from a store may well have any of these in it
    ("Bread, whole-wheat, commercially prepared", "Baked Products", "egg gluten milk sesame soy wheat"),
    ("Cereals ready-to-eat, wheat germ, toasted, plain", "Breakfast Cereals", "gluten wheat"),
    ("Snacks, popcorn, air-popped", "Snacks", ""),
    ("Milk, lowfat, fluid, 1% milkfat, with added vitamin A and vitamin D", "Dairy and Egg Products", "milk"),
    ("Yogurt, plain, low fat, 12 grams protein per 8 ounce", "Dairy and Egg Products", "milk"),
    ("Yogurt, Greek, plain, nonfat", "Dairy and Egg Products", "milk"),
    ("Cheese, cottage, lowfat, 2% milkfat", "Dairy and Egg Products", "milk"),
    ("Cheese, swiss", "Dairy and Egg Products", "milk"),
    ("Egg, whole, cooked, hard-boiled", "Dairy and Egg Products", "egg"),
    ("Fish, salmon, Atlantic, farmed, cooked, dry heat", "Finfish and Shellfish Products", "fish"),
    ("Fish, trout, rainbow, farmed, cooked, dry heat", "Finfish and Shellfish Products", "fish"),
    ("Fish, sardine, Atlantic, canned in oil, drained solids with bone", "Finfish and Shellfish Products", "fish"),
    ("Fish, tuna, light, canned in water, without salt, drained solids", "Finfish and Shellfish Products", "fish"),
    ("Crustaceans, shrimp, mixed species, cooked, moist heat", "Finfish and Shellfish Products", "shellfish"),
    ("Mollusks, clam, mixed species, cooked, moist heat", "Finfish and Shellfish Products", "shellfish"),
    ("Mollusks, mussel, blue, cooked, moist heat", "Finfish and Shellfish Products", "shellfish"),
    ("Mollusks, oyster, eastern, farmed, cooked, dry heat", "Finfish and Shellfish Products", "shellfish"),
    ("Chicken, broilers or fryers, breast, meat only, cooked, roasted", "Poultry Products", "meat"),
    ("Turkey, all classes, light meat, cooked, roasted", "Poultry Products", "meat"),
    ('Beef, round, eye of round, roast, separable lean only, trimmed to 1/8" fat, select, cooked, roasted',
     "Beef Products", "beef meat"),
    ("Pork, fresh, loin, center loin (chops), bone-in, separable lean only, cooked, broiled", "Pork Products",
     "meat pork"),
    ("Oil, olive, salad or cooking", "Fats and Oils", ""),
    ("Oil, canola", "Fats and Oils", ""),
]

# Names with words that look like something they aren't
LOOKALIKES = [
    ("Beans, kidney, red, mature seeds, canned, drained solids", "Legumes and Legume Products", ""),
    ("Nuts, coconut meat, raw", "Nut and Seed Products", ""),
    ("Nuts, coconut milk, raw (liquid expressed from grated meat and water)", "Nut and Seed Products", ""),
    ("Hearts of palm, canned", "Vegetables and Vegetable Products", ""),
    ("Mushrooms, oyster, raw", "Vegetables and Vegetable Products", ""),
    ("Salsify, (vegetable oyster), raw", "Vegetables and Vegetable Products", ""),
    ("Squash, summer, scallop, raw", "Vegetables and Vegetable Products", ""),
    ("Squash, winter, spaghetti, raw", "Vegetables and Vegetable Products", ""),
    ("Waterchestnuts, chinese, (matai), raw", "Vegetables and Vegetable Products", ""),
    ("Corn, sweet, yellow, canned, cream style, regular pack", "Vegetables and Vegetable Products", ""),
    ("Pickles, cucumber, sweet (includes bread and butter pickles)", "Vegetables and Vegetable Products", ""),
    ("Beans, black turtle, mature seeds, raw", "Legumes and Legume Products", ""),
    ("Custard-apple, (bullock's-heart), raw", "Fruits and Fruit Juices", ""),
    ("Cherries, sweet, canned, extra heavy syrup pack, solids and liquids", "Fruits and Fruit Juices", ""),
    ("Seeds, sunflower seed butter, with salt added", "Nut and Seed Products", ""),
    ("Spices, garlic powder", "Spices and Herbs", ""),
    ("Spices, poultry seasoning", "Spices and Herbs", ""),
    ("Milk, goat, fluid, with added vitamin D", "Dairy and Egg Products", "milk"),
    ("Milk, indian buffalo, fluid", "Dairy and Egg Products", "milk"),
    ("Cheese, goat, hard type", "Dairy and Egg Products", "milk"),
    ("Egg, duck, whole, fresh, raw", "Dairy and Egg Products", "egg"),
    ("Noodles, chinese, cellophane or long rice (mung beans), dehydrated", "Cereal Grains and Pasta", ""),
    ("Rice noodles, cooked", "Cereal Grains and Pasta", ""),
    ("Rice flour, white, unenriched", "Cereal Grains and Pasta", ""),
    ("Buckwheat flour, whole-groat", "Cereal Grains and Pasta", ""),
    ("Pasta, gluten-free, corn and rice flour, cooked", "Cereal Grains and Pasta", ""),
    ("Tortillas, ready-to-bake or -fry, corn", "Baked Products", ""),
    # What they do have
    ("Noodles, egg, cooked, enriched", "Cereal Grains and Pasta", "egg gluten wheat"),
    ("Noodles, japanese, soba, cooked", "Cereal Grains and Pasta", "gluten wheat"),
    ("Pasta, fresh-refrigerated, plain, cooked", "Cereal Grains and Pasta", "egg gluten wheat"),
    ("Rye flour, dark", "Cereal Grains and Pasta", "gluten"),
    ("Bread, gluten-free, white, made with rice flour, corn starch, and/or tapioca", "Baked Products",
     "egg milk sesame soy"),
    ("Miso", "Legumes and Legume Products", "gluten soy"),
    ("Hummus, commercial", "Legumes and Legume Products", "sesame"),
    ("Margarine, regular, 80% fat, composite, stick, with salt", "Fats and Oils", "milk soy"),
    ("Mayonnaise, reduced fat, with olive oil", "Fats and Oils", "egg"),
    ("Lard", "Fats and Oils", "meat pork"),
    ("Meat drippings (lard, beef tallow, mutton tallow)", "Fats and Oils", "beef meat pork"),
    ("Fat, chicken", "Fats and Oils", "meat"),
    ("Fish oil, cod liver", "Fats and Oils", "fish"),
    ("Alcoholic beverage, beer, regular, all", "Beverages", "gluten"),
    ("Beverages, almond milk, unsweetened, shelf stable", "Beverages", "tree_nut"),
    ("Nuts, mixed nuts, dry roasted, with peanuts, without salt added", "Nut and Seed Products", "peanut tree_nut"),
    ("Nuts, almonds, honey roasted, unblanched", "Nut and Seed Products", "honey tree_nut"),
    ("Seeds, sesame butter, tahini, from roasted and toasted kernels (most common type)", "Nut and Seed Products",
     "sesame"),
    ("Game meat, boar, wild, raw", "Lamb, Veal, and Game Products", "meat pork"),
    ("Veal, leg (top round), separable lean only, raw", "Lamb, Veal, and Game Products", "beef meat"),
    ("Frog legs, raw", "Finfish and Shellfish Products", "fish meat shellfish"),
    ("Owl, horned, flesh, raw (Alaska Native)", "American Indian/Alaska Native Foods", "meat"),
    ("Chicken, broilers or fryers, breast, meat and skin, cooked, fried, flour", "Poultry Products",
     "gluten meat wheat"),
    ("Beef, chuck for stew, separable lean and fat, all grades, raw", "Beef Products", "beef meat"),
    ("Cowpeas, common (blackeyes, crowder, southern), mature seeds, canned with pork", "Legumes and Legume Products",
     "meat pork"),
]

# Dishes, products, and what nobody can tell
UNKNOWN = [
    ("Beans, baked, canned, plain or vegetarian", "Legumes and Legume Products"),
    ("Beans, baked, canned, no salt added", "Legumes and Legume Products"),
    ("Soy sauce made from soy and wheat (shoyu)", "Legumes and Legume Products"),
    ("Chicken, broilers or fryers, breast, meat and skin, cooked, fried, batter", "Poultry Products"),
    ("MORNINGSTAR FARMS Grillers Original, frozen, unprepared", "Legumes and Legume Products"),
    ("Vitasoy USA Azumaya, Firm Tofu", "Legumes and Legume Products"),
    ("Pizza, cheese topping, regular crust, frozen, cooked", "Fast Foods"),
    ("Soup, chicken noodle, canned, condensed", "Soups, Sauces, and Gravies"),
    ("Sausage, Italian, pork, mild, cooked, pan-fried", "Sausages and Luncheon Meats"),
    ("Yogurt, fruit, low fat, 9 grams protein per 8 ounce", "Dairy and Egg Products"),
    ("Egg, whole, cooked, fried", "Dairy and Egg Products"),
    ("Egg, whole, cooked, scrambled", "Dairy and Egg Products"),
    ("Tortillas, ready-to-bake or -fry, flour, refrigerated", "Baked Products"),
    ("Snacks, popcorn, microwave, regular (butter) flavor, made with partially hydrogenated oil", "Snacks"),
    ("Cereals ready-to-eat, KELLOGG'S RAISIN BRAN", "Breakfast Cereals"),
    ("Tamales (Navajo)", "American Indian/Alaska Native Foods"),
    ("Coffee, instant, with sugar, french-flavor, powder", "Beverages"),
    ("A food without a group", None),
]

# The survey's foods, whose names leave out what nobody said
SURVEY = [
    ("Egg, whole, boiled or poached", "Eggs and omelets", "egg"),
    ("Egg, whole, fried with butter", "Eggs and omelets", "egg milk"),
    ("Egg, whole, fried with animal fat or meat drippings", "Eggs and omelets", "beef egg meat pork"),
    ("Egg omelet or scrambled egg, made with oil", "Eggs and omelets", "egg milk"),
    ("Salmon, baked or broiled, made with oil", "Fish", "fish"),
    ("Shrimp, steamed or boiled", "Shellfish", "shellfish"),
    ("Spinach, fresh, cooked, no added fat", "Spinach", ""),
    ("Spinach, fresh, cooked with butter or margarine", "Spinach", "milk soy"),
    ("Oatmeal, regular or quick, made with water, no added fat", "Oatmeal", "gluten"),
    ("Oatmeal, regular or quick, made with milk, no added fat", "Oatmeal", "gluten milk"),
    ("Milk, low fat (1%)", "Milk, lowfat", "milk"),
    ("Almond milk, unsweetened", "Plant-based milk", "tree_nut"),
    ("Cashews, honey roasted", "Nuts and seeds", "honey tree_nut"),
    ("Tofu, raw", "Soy and meat-alternative products", "soy"),
    ("Bread, white", "Yeast breads", "egg gluten milk sesame soy wheat"),
    ("Tortilla, corn", "Tortillas", ""),
    ("Popcorn, air-popped, unbuttered", "Popcorn", ""),
    ("Apple, raw", "Apples", ""),
    ("Pear, canned, juice pack", "Other fruit and fruit salads", ""),
    # Meat that doesn't say which animal it's from
    ("Liver, raw", "Liver and organ meats", "beef meat pork"),
]
SURVEY_UNKNOWN = [
    # The fat they were fried in, or the way they were cooked, was left out of these names
    ("Egg, whole, fried", "Eggs and omelets"),
    ("Chicken breast, skin eaten", "Chicken, whole pieces"),
    ("Chicken breast, baked, broiled, or roasted, skin eaten, from raw", "Chicken, whole pieces"),
    ("Spinach, fresh, cooked, fat added", "Spinach"),
    # Made with milk or water
    ("Oatmeal, regular or quick", "Oatmeal"),
    # Dishes in a category of plain foods
    ("Egg, Benedict", "Eggs and omelets"),
    ("Salmon loaf", "Fish"),
    ("Shrimp scampi", "Shellfish"),
    ("Cheese, cottage, with fruit", "Cottage/ricotta cheese"),
    ("Almonds, chocolate covered", "Nuts and seeds"),
    ("Veggie burger", "Soy and meat-alternative products"),
    ("Soy chorizo", "Soy and meat-alternative products"),
    ("Tortilla, flour", "Tortillas"),
    ("Popcorn, air-popped, with added butter or margarine", "Popcorn"),
    ("Pad Thai with chicken", "Fried rice and lo/chow mein"),
]


def tags(text):
    return frozenset(text.split())


@pytest.mark.parametrize(("name", "category", "expected"), EVERYDAY + LOOKALIKES)
def test_what_a_food_has(name, category, expected):
    assert usda_contents(name, category) == tags(expected)


@pytest.mark.parametrize(("name", "category"), UNKNOWN)
def test_dishes_and_products_are_unknown(name, category):
    assert usda_contents(name, category) is None


@pytest.mark.parametrize(("name", "category", "expected"), SURVEY)
def test_the_survey_foods(name, category, expected):
    assert usda_contents(name, category) == tags(expected)


@pytest.mark.parametrize(("name", "category"), SURVEY_UNKNOWN)
def test_what_the_survey_leaves_out_makes_a_food_unknown(name, category):
    assert usda_contents(name, category) is None


def usda(name, category):
    return Food(id=hash(name) % 10_000, source="usda", name=name, category=category, nutrients={})


def recipe(food_id, name, *parts):
    food = Food(id=food_id, source="recipe", name=name, nutrients={})
    food.recipe = Recipe(ingredients=[
        RecipeIngredient(food=part, amount=1, unit="g", unit_grams=1, original_text=text) for part, text in parts
    ])
    return food


SALMON = usda("Fish, salmon, Atlantic, farmed, cooked, dry heat", "Finfish and Shellfish Products")
RICE = usda("Rice, brown, long-grain, cooked", "Cereal Grains and Pasta")
CHEESE = usda("Cheese, swiss", "Dairy and Egg Products")
ALMONDS = usda("Nuts, almonds", "Nut and Seed Products")
CHICKEN = usda("Chicken, broilers or fryers, breast, meat only, cooked, roasted", "Poultry Products")
PORK = usda("Pork, fresh, loin, center loin (chops), bone-in, separable lean only, cooked, broiled", "Pork Products")
BEEF = usda("Beef, round, eye of round, roast, separable lean only, cooked, roasted", "Beef Products")
MUSHROOMS = usda("Mushrooms, white, cooked, boiled, drained, without salt", "Vegetables and Vegetable Products")
POPCORN = usda("Snacks, popcorn, air-popped", "Snacks")
OATS = usda("Cereals, oats, regular and quick, unenriched, cooked with water", "Breakfast Cereals")
SCANNED = Food(id=9001, source="openfoodfacts", name="Granola", nutrients={})
OWN = Food(id=9002, source="custom", name="Grandma's soup", nutrients={})


def test_a_recipe_has_what_its_ingredients_have():
    bowl = recipe(1, "Salmon bowl", (SALMON, "6 oz salmon"), (RICE, "1 cup brown rice"))
    assert contents(bowl) == {"fish"}
    # One ingredient that nobody can tell is enough
    assert contents(recipe(2, "Salmon and granola", (SALMON, None), (SCANNED, None))) is None
    # Recipes in recipes
    assert contents(recipe(3, "Bowl with cheese", (bowl, None), (CHEESE, None))) == {"fish", "milk"}
    assert contents(recipe(4, "Nothing in it")) is None


def test_a_recipe_in_itself_is_unknown():
    loop = recipe(5, "Loop", (RICE, None))
    loop.recipe.ingredients.append(RecipeIngredient(food=loop, amount=1, unit="g", unit_grams=1))
    assert contents(loop) is None


def test_scanned_and_own_foods_are_unknown():
    assert contents(SCANNED) is None and contents(OWN) is None


def test_words_in_the_singular_and_the_plural():
    assert forms("Berries") == {"berries", "berry"}
    assert forms("peach") == {"peach", "peaches"}
    assert {"tomato", "tomatoes"} <= forms("tomato") and "tomato" in forms("tomatoes")
    assert forms("  pine   nuts ") == {"pine nuts", "pine nut"}
    assert "asparagus" in forms("asparagus") and "asparagu" not in forms("asparagus")
    assert forms(" ") == set()


def test_nothing_set_leaves_everything_in():
    assert all(fits(food, Avoided()) for food in (SALMON, CHICKEN, SCANNED, OWN))


def test_diets():
    vegetarian, pescatarian, vegan = Avoided("vegetarian"), Avoided("pescatarian"), Avoided("vegan")
    assert [fits(food, vegetarian) for food in (SALMON, CHICKEN, CHEESE, RICE)] == [False, False, True, True]
    assert [fits(food, pescatarian) for food in (SALMON, CHICKEN, PORK)] == [True, False, False]
    assert [fits(food, vegan) for food in (CHEESE, ALMONDS, RICE)] == [False, True, True]
    honey = usda("Nuts, almonds, honey roasted, unblanched", "Nut and Seed Products")
    assert not fits(honey, vegan) and fits(honey, vegetarian)


def test_what_nobody_can_tell_is_left_out_for_anyone_who_avoids_something():
    for avoided in (Avoided("vegan"), Avoided(avoid=frozenset({"sesame"})), Avoided(words=("kiwi",))):
        assert not fits(SCANNED, avoided) and not fits(OWN, avoided)


def test_allergies_and_meats():
    assert not fits(ALMONDS, Avoided(avoid=frozenset({"tree_nut"})))
    assert fits(usda("Nuts, coconut meat, raw", "Nut and Seed Products"), Avoided(avoid=frozenset({"tree_nut"})))
    gluten = Avoided(avoid=frozenset({"gluten"}))
    assert not fits(OATS, gluten) and fits(RICE, gluten)
    no_pork = Avoided(avoid=frozenset({"pork"}))
    assert [fits(food, no_pork) for food in (PORK, BEEF, CHICKEN)] == [False, True, True]
    assert not fits(usda("Meat drippings (lard, beef tallow, mutton tallow)", "Fats and Oils"), no_pork)


def test_other_foods_in_someones_own_words():
    mushrooms = Avoided(words=("Mushrooms",))
    assert not fits(MUSHROOMS, mushrooms) and fits(RICE, mushrooms)
    # In a recipe's ingredients, as the recipe says them
    stew = recipe(6, "Rice stew", (RICE, "1 cup rice"), (CHEESE, "2 cups button mushrooms, sliced"))
    assert not fits(stew, mushrooms)
    # The name a suggestion is shown with counts too
    assert not fits(RICE, mushrooms, name="Rice with mushrooms")
    # Longer words count inside others, short ones only on their own
    assert not fits(POPCORN, Avoided(words=("corn",)))
    peas = Avoided(words=("pea",))
    assert not fits(usda("Peas, split, mature seeds, cooked, boiled, without salt", "Legumes and Legume Products"), peas)
    assert fits(usda("Peanuts, all types, dry-roasted, without salt", "Legumes and Legume Products"), peas)
    assert fits(usda("Chickpeas, mature seeds, cooked, boiled", "Legumes and Legume Products"), peas)


def test_words_for_what_the_settings_have_a_box_for():
    assert not fits(CHEESE, Avoided(words=("Dairy",)))
    assert not fits(ALMONDS, Avoided(words=("nuts",)))
    assert not fits(SALMON, Avoided(words=("seafood",)))
    assert fits(RICE, Avoided(words=("dairy",)))


# --- The settings ---

def test_the_diet_starts_with_nothing_avoided(client):
    assert client.get("/api/diet").json() == {"diet": "everything", "avoid": [], "words": []}


def test_changing_the_diet(client, other):
    answer = client.put("/api/diet", json={
        "diet": "vegetarian", "avoid": ["sesame", "peanut", "sesame"], "words": [" Mushrooms ", "mushrooms", "kiwi  fruit"],
    })
    expected = {"diet": "vegetarian", "avoid": ["peanut", "sesame"], "words": ["Mushrooms", "kiwi fruit"]}
    assert answer.status_code == 200 and answer.json() == expected
    assert client.get("/api/diet").json() == expected
    assert other.get("/api/diet").json()["diet"] == "everything"
    # The profile's own page doesn't touch it
    client.put("/api/profile", json={"sex": "female", "birth_date": "1990-05-01", "height_cm": 165, "weight_kg": 60})
    assert client.get("/api/diet").json() == expected


@pytest.mark.parametrize("body", [
    {"diet": "carnivore"},
    {"avoid": ["kryptonite"]},
    {"words": [""]},
    {"words": ["x" * 41]},
    {"words": [f"food {n}" for n in range(21)]},
    {"diet": "vegan", "extra": True},
])
def test_what_the_diet_can_be(client, body):
    assert client.put("/api/diet", json=body).status_code == 422


def test_the_diet_is_private(anonymous):
    assert anonymous.get("/api/diet").status_code == 401
