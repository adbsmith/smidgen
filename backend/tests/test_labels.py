"""Making sense of the text on a photo of a label."""
import json
import math
from pathlib import Path

import pytest

from app.labels import read_label

FOOD = """
Nutrition Facts
8 servings per container
Serving size\t2/3 cup (55g)
Amount per serving
Calories\t230
% Daily Value*
Total Fat 8g\t10%
Saturated Fat 1g\t5%
Trans Fat 0g
Cholesterol 0mg\t0%
Sodium 160mg\t7%
Total Carbohydrate 37g\t13%
Dietary Fiber 4g\t14%
Total Sugars 12g
Includes 10g Added Sugars\t20%
Protein 3g
Vitamin D 2mcg\t10%
Calcium 260mg\t20%
Iron 8mg\t45%
Potassium 235mg\t6%
* The % Daily Value (DV) tells you how much a nutrient in a
serving of food contributes to a daily diet. 2,000 calories a
day is used for general nutrition advice.
"""
AMOUNTS = {
    "energy": "230", "fat": "8", "saturated_fat": "1", "trans_fat": "0", "cholesterol": "0", "sodium": "160",
    "carbs": "37", "fiber": "4", "sugars": "12", "added_sugars": "10", "protein": "3", "vitamin_d": "2",
    "calcium": "260", "iron": "8", "potassium": "235",
}


def photo(label, bend=lambda x, y: (x, y), column=200):
    """
    The text of a label the way a phone reads it: in pieces, with the corners of each one.

    A tab is a gap, and what's behind the last one ends at the right. A bend moves every point, for a photo that
    isn't straight.
    """
    lines = []
    for row, text in enumerate(label.strip().splitlines()):
        *left, right = text.split("\t") if "\t" in text else [text, ""]
        places = [(40 + column * index, part) for index, part in enumerate(left)]
        places += [(max(640, 160 + column * len(left)) - 10 * len(right), right)] if right else []
        for x, part in places:
            if not part:
                continue
            y, width = 40 + 32 * row, 10 * len(part)
            corners = [(x, y), (x + width, y), (x + width, y + 20), (x, y + 20)]
            lines.append((part, [value for corner in corners for value in bend(*corner)]))
    return lines


def texts(result):
    return {item["key"]: item["text"] for item in result["nutrients"]}


def unsure(result):
    return {item["key"] for item in result["nutrients"] if not item["sure"]}


def size(result):
    serving = result["serving"]
    return serving and (serving["amount"], serving["unit"], serving["weight"], serving["weight_unit"])


def make_out(label, **layout):
    return read_label([photo(label, **layout)])


# --- What labels look like ---

def test_a_us_label():
    result = make_out(FOOD)
    assert texts(result) == AMOUNTS
    assert unsure(result) == set()
    assert size(result) == ("2/3", "cup", 55, "g")
    assert (result["supplement"], result["measures"]) == (False, [])


def rotated(angle):
    return lambda x, y: (x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle))


@pytest.mark.parametrize("bend", [
    rotated(0.08), rotated(-0.08), rotated(math.pi / 2),
    # Held at an angle, so one side is larger
    lambda x, y: (x * (1 + y / 4000), y * (1 + x / 4000)),
    # Around a bottle
    lambda x, y: (340 + 450 * math.sin((x - 340) / 450), y + 60 * math.cos((x - 340) / 450)),
], ids=["down", "up", "on its side", "from the side", "around a bottle"])
def test_photos_that_are_not_straight(bend):
    result = read_label([photo(FOOD, bend)])
    assert texts(result) == AMOUNTS
    assert size(result) == ("2/3", "cup", 55, "g")


def test_small_packages_have_it_side_by_side():
    result = make_out("""
Nutrition\tAmount/serving\t% DV\tAmount/serving\t% DV
Facts\tTotal Fat 11g\t14%\tTotal Carb. 22g\t8%
10 servings\tSat. Fat 4g\t20%\tFiber 1g\t4%
Serving size\tTrans Fat 0g\t\tTotal Sugars 21g
2 tbsp. (37g)\tCholest. <5mg\t0%\tIncl. 19g Added Sugars 38%
Calories\tSodium 15mg\t1%\tProtein 2g
200\tVit. D 0mcg 0% • Calcium 40mg 4% • Iron 1mg 6%
per serving\tPotas. 170mg 4%
""")
    assert texts(result) == {
        "energy": "200", "fat": "11", "saturated_fat": "4", "trans_fat": "0", "cholesterol": "2.5", "sodium": "15",
        "carbs": "22", "fiber": "1", "sugars": "21", "added_sugars": "19", "protein": "2", "vitamin_d": "0",
        "calcium": "40", "iron": "1", "potassium": "170",
    }
    assert size(result) == ("2", "tbsp", 37, "g")


def test_or_in_one_long_text():
    result = make_out("""
Nutrition Facts Servings: 1, Serv. size: 1 bar (52g),
Amount per serving: Calories 260, Total Fat 13g (17% DV),
Sat. Fat 4.5g (23% DV), Trans Fat 0g, Cholest. 0mg (0% DV), Sodium
130mg (6% DV), Total Carb. 34g (12% DV), Fiber 2g (7% DV),
Total Sugars 23g (Incl. 20g Added Sugars, 40% DV), Protein 4g,
Vit. D 0mcg (0% DV), Calcium 50mg (4% DV), Iron 1mg (6% DV),
Potas. 190mg (4% DV).
""")
    assert texts(result) == {
        "energy": "260", "fat": "13", "saturated_fat": "4.5", "trans_fat": "0", "cholesterol": "0", "sodium": "130",
        "carbs": "34", "fiber": "2", "sugars": "23", "added_sugars": "20", "protein": "4", "vitamin_d": "0",
        "calcium": "50", "iron": "1", "potassium": "190",
    }
    assert size(result) == ("1", "bar", 52, "g")


def test_two_columns_start_with_the_one_that_counts():
    result = make_out("""
Nutrition Facts
Serving size\t1 ½ cup (39g)
\tCereal\twith ¾ cup skim milk
Calories\t140\t210
\t% DV**\t% DV**
Total Fat 2.5g*\t3%\t4%
Sodium 190mg\t8%\t12%
Iron 12.6mg\t70%\t70%
Thiamin\t20%\t25%
* Amount in cereal. A serving of cereal plus skim milk
provides 3g Total Fat (1g Saturated Fat), less than 5mg
Cholesterol, 270mg Sodium, 38g Total Carbohydrate.
""")
    amounts = texts(result)
    assert (amounts["energy"], amounts["fat"], amounts["sodium"], amounts["iron"]) == ("140", "2.5", "190", "12.6")
    assert amounts["thiamin"] == "20%", "that's all it says"
    assert size(result) == ("1 1/2", "cup", 39, "g")


def test_a_canadian_label():
    result = make_out("""
Nutrition Facts / Valeur nutritive
Per 6 crackers (28 g) / pour 6 craquelins (28 g)
Calories 120\t% Daily Value*
\t% valeur quotidienne*
Fat / Lipides 3.5 g\t5 %
Saturated / saturés 0.3 g\t2 %
+ Trans / trans 0 g
Carbohydrate / Glucides 20 g
Fibre / Fibres 3 g\t11 %
Sugars / Sucres 0 g\t0 %
Protein / Protéines 3 g
Cholesterol / Cholestérol 0 mg
Sodium 50 mg\t2 %
Potassium 125 mg\t4 %
Iron / Fer 1.5 mg\t8 %
*5% or less is a little, 15% or more is a lot
""")
    assert texts(result) == {
        "energy": "120", "fat": "3.5", "saturated_fat": "0.3", "trans_fat": "0", "carbs": "20", "fiber": "3",
        "sugars": "0", "protein": "3", "cholesterol": "0", "sodium": "50", "potassium": "125", "iron": "1.5",
    }
    assert size(result) == ("6", "crackers", 28, "g")


def test_labels_from_elsewhere_are_for_100_grams():
    result = make_out("""
Nutrition\tper 100g\tper biscuit
Serving size: 2 biscuits (25g)
Energy\t1820kJ/435kcal\t228kJ/54kcal
Fat\t15.5g\t1.9g
of which saturates\t4.9g\t0.6g
Carbohydrate\t60.2g\t7.5g
of which sugars\t15.9g\t2.0g
Fibre\t9.2g\t1.2g
Protein\t9.6g\t1.2g
Salt\t0.82g\t0.10g
""")
    assert texts(result) == {
        "energy": "435", "fat": "15.5", "saturated_fat": "4.9", "carbs": "69.4", "sugars": "15.9", "fiber": "9.2",
        "protein": "9.6", "sodium": "328",
    }
    carbs = next(item for item in result["nutrients"] if item["key"] == "carbs")
    assert carbs["without_fiber"] == "60.2", "only US labels count the fiber in"
    assert size(result) == ("100", "g", 100, "g")
    assert result["measures"] == [{"label": "serving (2 biscuits)", "weight": 25}]


def test_a_supplement():
    result = make_out("""
Supplement Facts
Serving Size 2 Softgels
Servings Per Container 60
Amount Per Serving\t% Daily Value
Calories\t15
Vitamin A (as beta-carotene and\t900 mcg RAE\t100%
retinyl palmitate)
Vitamin D3 (as cholecalciferol)\t50 mcg (2,000 IU)\t250%
Vitamin E (as d-alpha tocopherol)\t15 mg\t100%
Folate (as folic acid)\t680 mcg DFE\t170%
\t(400 mcg folic acid)
Vitamin B12 (as cyanocobalamin)\t1,000 mcg\t41,667%
Iodine (as potassium iodide)\t150 mcg\t100%
Magnesium (as magnesium\t100 mg\t24%
oxide and citrate)
Fish Oil\t1,200 mg\t*
EPA (Eicosapentaenoic Acid)\t360 mg\t*
DHA (Docosahexaenoic Acid)\t240 mg\t*
* Daily Value not established.
Other ingredients: gelatin, glycerin, niacin, iron.
""", column=400)
    assert result["supplement"]
    assert texts(result) == {
        "energy": "15", "vitamin_a": "900", "vitamin_d": "50", "vitamin_e": "15", "folate": "680",
        "vitamin_b12": "1000", "iodine": "150", "magnesium": "100", "epa_dha": "600", "omega_3": "0.6",
    }
    assert unsure(result) == set()
    assert size(result) == ("2", "softgels", None, None)


def test_what_there_is_none_of():
    result = make_out("""
Nutrition Facts
Serving size 1 tbsp (15g)
Calories 120
Total Fat 14g\t18%
Protein 0g
Not a significant source of saturated fat, trans fat,
cholesterol, sodium, added sugars, and vitamin D.
""")
    zeros = {key for key, text in texts(result).items() if text == "0"}
    assert zeros == {"protein", "saturated_fat", "trans_fat", "cholesterol", "sodium", "added_sugars", "vitamin_d"}


def test_percentages_from_before_2020_were_of_something_else():
    result = make_out("""
Nutrition Facts
Serving Size 1 cup (30g)
Amount Per Serving
Calories 110\tCalories from Fat 10
Total Fat 1g\t2%
Sodium 200mg\t8%
Vitamin A\t10%
Calcium\t10%
""")
    assert texts(result) == {"energy": "110", "fat": "1", "sodium": "200", "vitamin_a": "150", "calcium": "100"}


# --- What goes wrong ---

def change(*changes):
    label = FOOD
    for old, new in changes:
        assert old in label
        label = label.replace(old, new)
    return make_out(label)


@pytest.mark.parametrize("label, misread, key, text", [
    ("Total Fat 8g", "Total Fat 89", "fat", "8"),
    ("Total Fat 8g", "TotalPat 8g", "fat", "8"),
    ("Saturated Fat 1g\t5%", "Saturated Fat 45g\t23%", "saturated_fat", "4.5"),
    ("Trans Fat 0g", "Trans Fat Og", "trans_fat", "0"),
    ("Sodium 160mg", "Sodlum l60mg", "sodium", "160"),
    ("Dietary Fiber 4g", "Dietary Fber 4g", "fiber", "4"),
    ("Includes 10g Added Sugars", "Incudes 1Og Addod Sugars", "added_sugars", "10"),
    ("Vitamin D 2mcg", "Vitamin D 2mog", "vitamin_d", "2"),
    ("Vitamin D 2mcg\t10%", "Vitamin D Omcg\t0%", "vitamin_d", "0"),
    ("Calcium 260mg", "Cakium 260rng", "calcium", "260"),
    ("Iron 8mg\t45%", "lron 12.\t6mg\t70%", "iron", "12.6"),
    ("Protein 3g", "Protein less than 1g", "protein", "0.5"),
    ("Calories\t230", "Crsaries\t230", "energy", "230"),
])
def test_putting_right_what_was_misread(label, misread, key, text):
    result = change((label, misread))
    assert texts(result) == {**AMOUNTS, key: text}
    assert key not in unsure(result)


@pytest.mark.parametrize("label, misread, key, text", [
    # 60 mg would be 3%, and it can't be told which one is wrong
    ("Sodium 160mg", "Sodium 60mg", "sodium", "60"),
    ("Total Sugars 12g", "Total Sugars 98", "sugars", "9"),
    # There's only 37 g of carbohydrate
    ("Total Sugars 12g", "Total Sugars 72g", "sugars", "7.2"),
    ("Iron 8mg", "uon 8mg", "iron", "8"),
    ("Calories\t230", "Calories\t30", "energy", "30"),
])
def test_what_can_not_be_told_is_not_sure(label, misread, key, text):
    result = change((label, misread))
    assert texts(result)[key] == text
    assert key in unsure(result)


@pytest.mark.parametrize("lines, amounts, hard_to_read", [
    ("Vitamin B -6\t5 mg\t294%\nVitamin Brz (as cyanocobalamin)\t25 mcg\t1.042%", {"vitamin_b6": "5", "vitamin_b12": "25"}, ""),
    # What's in parentheses doesn't count, unless it's all there is
    ("Niacin (as niacinamide and\ninositol hexanicotinate)\t20 mg\t125%", {"niacin": "20"}, ""),
    ("(Vitamin B-2)\t1.7 mg\t131%", {"riboflavin": "1.7"}, ""),
    ("(as sodium selenate)\t55 mcg\t100%", {}, ""),
    # Only iron has 18 mg as its Daily Value
    ("von\t18 mg\t100%", {"iron": "18"}, "iron"),
    # The percentage is from another row, and no reason to move the point
    ("Zinc\t11 mg\t12%", {"zinc": "11"}, "zinc"),
    ("Iron\t22%", {"iron": "22%"}, "iron"),
    ("Pantothenic Acid\n(as calcium pantothenate) 10 mg\t200%", {"pantothenic_acid": "10"}, ""),
    ("Sodium\nProprietary blend\t650 mg", {}, ""),
    ("Omega-3 (as alpha-linolenic acid)\t440 mg", {"omega_3": "0.44", "ala": "0.44"}, ""),
    ("Omega-3 Fatty Acids (EPA + DHA)\t250 mg", {"epa_dha": "250", "omega_3": "0.25"}, ""),
])
def test_lines_of_supplements(lines, amounts, hard_to_read):
    result = make_out(f"Supplement Facts\nServing Size 1 Tablet\n{lines}\nVitamin C\t90 mg\t100%", column=400)
    assert texts(result) == {"vitamin_c": "90", **amounts}
    assert unsure(result) == set(hard_to_read.split())


def test_a_second_look_fills_the_gaps():
    first = FOOD.replace("Sodium 160mg", "S0nm 1B0ng").replace("Total Sugars 12g", "Total Sugars 17g")
    second = FOOD.replace("2/3 cup (55g)", "2/3 oup").replace("Potassium 235mg\t6%", "").replace("Iron 8mg", "Iron 3mg")
    result = read_label([photo(first), photo(second)])
    assert texts(result) == {**AMOUNTS, "sugars": "17"}
    assert unsure(result) == {"sugars"}, "the two don't agree, and nothing says which is right"
    assert size(result) == ("2/3", "cup", 55, "g")


def test_no_label():
    nothing = {"supplement": False, "serving": None, "measures": [], "nutrients": []}
    assert read_label([[]]) == nothing
    assert make_out("INGREDIENTS: WHEAT FLOUR, NIACIN, REDUCED IRON,\nCONTAINS 2% OR LESS OF SALT. BEST BY 12 2026") == nothing


@pytest.mark.parametrize("text, expected", [
    ("1 Slice (28g/1.0oz)", ("1", "slice", 28, "g")),
    ("8 fl oz (240mL)", ("1", "serving", 240, "ml")),
    ("1 Shake (11 fl oz)", ("1", "shake", 325, "ml")),
    ("32g (About 1 Scoop)", ("1", "scoop", 32, "g")),
    ("1oz (28g/about 15 pieces)", ("15", "pieces", 28, "g")),
    ("1 ½ cup/1 ½ taza (39g)", ("1 1/2", "cup", 39, "g")),
    ("2 Gummies", ("2", "gummies", None, None)),
    ("1 bar (509)", ("1", "bar", 50, "g")),
    ("1bar (5Ug)", ("1", "bar", 50, "g")),
    ("one tabiet", ("1", "tablet", None, None)),
    ("1 Gummyfor Children 2 and 3; 2 Gummies for 4+", ("1", "gummy", None, None)),
])
def test_serving_sizes(text, expected):
    assert size(change(("2/3 cup (55g)", text))) == expected


def test_where_each_amount_is():
    places = {item["key"]: item["where"] for item in make_out(FOOD)["nutrients"]}
    # From the start of the name to the end of the amount, halfway up the letters
    assert places["fat"] == [40, 242, 160, 242, 20]
    assert places["energy"] == [40, 178, 640, 178, 20]


# --- Real ones ---

REAL = json.loads((Path(__file__).parent / "data" / "labels.json").read_text())


@pytest.mark.parametrize("label", REAL, ids=[label["what"] for label in REAL])
def test_real_labels(label):
    result = read_label([[(text, corners) for text, *corners in look] for look in label["looks"]])
    assert texts(result) == label["amounts"]
    assert unsure(result) == set(label["unsure"])
    assert size(result) == (label["size"] and tuple(label["size"]))


def test_asking_the_server(client, other):
    looks = [[{"text": text, "corners": corners} for text, corners in photo(FOOD)]]
    assert texts(client.post("/api/foods/label", json={"looks": looks}).json()) == AMOUNTS
    looks[0][0]["corners"].pop()
    assert client.post("/api/foods/label", json={"looks": looks}).status_code == 422
    client.cookies.clear()
    assert client.post("/api/foods/label", json={"looks": []}).status_code == 401
