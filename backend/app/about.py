"""
What each nutrient is, for the panel that opens when one is picked: a few
plain sentences about what it does, where it comes from, and what's worth
knowing about it.

The targets aren't repeated here, because the panel already says what they are
and where they come from. This is text for the app's pages, so its quotes and
apostrophes are curly.
"""
from typing import Optional

ABOUT: dict[str, str] = {
    # General
    "energy": (
        "Calories measure the energy in food. Your body uses it to breathe, think, and move, and stores what’s left "
        "over, mostly as fat. Whether your target is right for you shows in your weight over a few weeks."
    ),
    "water": (
        "Your body is mostly water, and loses some all day through breathing, sweat, and urine. About a fifth of what "
        "you take in usually comes from food, such as fruit, vegetables, and soup. Plain water only counts if you log "
        "it, and you need more when it’s hot or you’re active."
    ),
    "caffeine": (
        "Caffeine is a stimulant in coffee, tea, energy drinks, cola, and chocolate. It isn’t a nutrient, and your "
        "body doesn’t need it. For healthy adults, up to about 400 mg a day, around four cups of coffee, isn’t "
        "usually a problem, but less is advised during pregnancy."
    ),
    "alcohol": (
        "Alcohol has 7 calories per gram, almost as many as fat, and no vitamins or minerals. A standard drink in the "
        "US has 14 g of it: a can of beer, a glass of wine, or a shot of liquor. For your health, less is better."
    ),
    # Carbohydrates
    "carbs": (
        "Carbohydrates are your body’s main source of energy, and your brain’s main fuel. They’re made up of starch, "
        "sugars, and fiber, which are listed under them. Whole grains, beans, fruit, and vegetables bring fiber and "
        "vitamins along; white bread, sweets, and soda don’t."
    ),
    "fiber": (
        "Fiber is the part of plants that you can’t digest. It keeps your gut regular, feeds the helpful bacteria "
        "there, and slows how fast sugar reaches your blood. Beans, lentils, whole grains, vegetables, fruit, nuts, "
        "and seeds have it, and most people get far less than they need."
    ),
    "starch": (
        "Starch is how plants store energy: long chains of sugar that your body breaks down again. Grains, potatoes, "
        "corn, beans, and peas have the most. In whole grains and beans, fiber slows it down, so it raises your blood "
        "sugar more gently."
    ),
    "sugars": (
        "This counts every sugar: those naturally in fruit, vegetables, and milk, and those added to food. Fruit and "
        "milk bring other nutrients along, so the advice is to limit added sugars, listed under it, instead."
    ),
    "added_sugars": (
        "Added sugars are sugar, honey, and syrups put into food and drinks, unlike the sugar that’s naturally in "
        "fruit and milk. They bring calories but no other nutrients, and a lot of them is linked to weight gain, type "
        "2 diabetes, and tooth decay. Sweet drinks are the biggest source, then desserts and sweets."
    ),
    # Fats
    "fat": (
        "Fat stores energy, helps you take in vitamins A, D, E, and K, and is part of every cell. At 9 calories per "
        "gram, it has more than twice as many as carbohydrates or protein. The kind matters too: the fats in fish, "
        "nuts, seeds, and plant oils are better for your heart than saturated fat."
    ),
    "saturated_fat": (
        "Saturated fat raises LDL, the “bad” cholesterol, which builds up in the walls of your arteries over time. "
        "Fatty meat, butter, cheese, cream, and coconut and palm oil have the most. Eating fish, nuts, or oils such "
        "as olive or canola oil instead is better for your heart."
    ),
    "trans_fat": (
        "Trans fat raises LDL (“bad”) cholesterol and lowers HDL (“good”) cholesterol, so the less, the better. Most "
        "of it used to come from partially hydrogenated oils, which are no longer allowed in US food. A little occurs "
        "naturally in beef, lamb, and dairy."
    ),
    "monounsaturated_fat": (
        "Monounsaturated fat is the main kind in olive oil, avocados, and most nuts. In place of saturated fat, it "
        "lowers LDL (“bad”) cholesterol. Your body can make it, so there’s no amount that you need to eat."
    ),
    "polyunsaturated_fat": (
        "Polyunsaturated fat includes omega-3 and omega-6, which your body can’t make. Fish, walnuts, seeds, and oils "
        "such as sunflower, soybean, and corn oil have the most. Like monounsaturated fat, it’s good for your heart "
        "in place of saturated fat."
    ),
    "omega_3": (
        "Omega-3s are fats your body can’t make, so they have to come from food. They’re part of every cell, most of "
        "all in the brain and the eyes, and they help your heart and blood vessels. There are three main kinds: ALA "
        "from plants, and EPA and DHA from fish."
    ),
    "ala": (
        "ALA is the omega-3 in plants. Flaxseed, chia seeds, walnuts, and canola and soybean oil have the most. Your "
        "body turns a little of it into EPA and DHA, the kinds in fish."
    ),
    "epa_dha": (
        "EPA and DHA help keep your heart healthy, and DHA is a large part of your brain and eyes. Salmon, sardines, "
        "herring, mackerel, and trout have the most, and so do fish oil and algae oil. Many health groups suggest "
        "eating fatty fish twice a week."
    ),
    "omega_6": (
        "Omega-6 fats are needed for healthy skin and cells, and your body can’t make them. Oils such as soybean, "
        "corn, and sunflower oil have the most, and nuts and seeds have plenty too, so most people get enough. In "
        "place of saturated fat, they lower LDL (“bad”) cholesterol."
    ),
    "cholesterol": (
        "Your body makes all the cholesterol it needs, for cell walls, hormones, and vitamin D. In food, it only "
        "comes from animals: eggs, meat, shellfish, and dairy. For most people, saturated and trans fat raise blood "
        "cholesterol more than the cholesterol in food does."
    ),
    # Protein and amino acids
    "protein": (
        "Protein builds and repairs muscle, skin, and the rest of your body, and makes enzymes and hormones. It’s "
        "made of amino acids, nine of which your body can’t make. Meat, fish, eggs, dairy, beans, lentils, tofu, "
        "nuts, and seeds are good sources."
    ),
    "cystine": (
        "Cystine is made of two cysteines, an amino acid that’s part of hair, skin, and nails and helps protect cells "
        "from damage. Your body makes it from methionine. There’s only a recommended amount for methionine and "
        "cystine together, not for each alone."
    ),
    "histidine": (
        "Histidine is one of the nine amino acids that your body can’t make. It’s needed to grow and repair tissue, "
        "and your body turns it into histamine, which helps with immune responses and digestion. Meat, fish, poultry, "
        "dairy, soy, and beans have plenty."
    ),
    "isoleucine": (
        "Isoleucine is one of the three branched-chain amino acids, with leucine and valine. Muscles use them to "
        "build and repair, and for energy during exercise. Your body can’t make it, but meat, fish, eggs, dairy, soy, "
        "and lentils have plenty."
    ),
    "leucine": (
        "Leucine is the branched-chain amino acid that most strongly tells your muscles to grow, especially after "
        "exercise. Your body can’t make it. Meat, fish, dairy, eggs, soy, and beans have plenty."
    ),
    "lysine": (
        "Your body can’t make lysine, and needs it to build muscle and collagen and to take in calcium. Grains have "
        "little of it, while beans, lentils, meat, fish, and dairy have a lot. That’s why grains and beans together "
        "make a complete protein."
    ),
    "methionine": (
        "Your body can’t make methionine, an amino acid with sulfur in it, and uses it to make cystine and other "
        "compounds. Eggs, fish, meat, and grains have plenty, beans less. There’s only a recommended amount for "
        "methionine and cystine together, not for each alone."
    ),
    "phenylalanine": (
        "Your body can’t make phenylalanine, and turns it into tyrosine, and from there into dopamine and adrenaline. "
        "People with PKU, an inherited condition, can’t break it down and have to limit it, also in the sweetener "
        "aspartame. There’s only a recommended amount for phenylalanine and tyrosine together, not for each alone."
    ),
    "threonine": (
        "Your body can’t make threonine, and uses it for collagen and elastin, which hold skin and joints together, "
        "and for the mucus that protects your gut. Meat, fish, dairy, eggs, lentils, and soy have plenty."
    ),
    "tryptophan": (
        "Your body can’t make tryptophan, and uses it to make serotonin and melatonin, which affect mood and sleep, "
        "and some niacin (B3). Poultry, eggs, cheese, fish, nuts, and seeds have it. Despite its reputation, turkey "
        "doesn’t have more than other poultry."
    ),
    "tyrosine": (
        "Your body makes tyrosine from phenylalanine, and uses it to make dopamine, adrenaline, thyroid hormones, and "
        "melanin, the pigment in skin and hair. Cheese, meat, fish, soy, nuts, and seeds have it. There’s only a "
        "recommended amount for phenylalanine and tyrosine together, not for each alone."
    ),
    "valine": (
        "Valine is one of the three branched-chain amino acids, with leucine and isoleucine. Muscles use them to "
        "build and repair, and for energy during exercise. Your body can’t make it, but meat, dairy, soy, beans, and "
        "grains have plenty."
    ),
    # Vitamins
    "vitamin_a": (
        "Vitamin A helps you see in dim light and keeps your eyes, skin, and immune system healthy. Liver, fish, "
        "eggs, and dairy have it ready-made. Too much of that kind, as from liver or supplements, can be harmful, "
        "especially in pregnancy. Orange and dark green plants, such as carrots and spinach, have beta-carotene, "
        "which your body only turns into vitamin A as it needs it."
    ),
    "thiamin": (
        "Thiamin helps turn food, especially carbohydrates, into energy, and keeps your nerves and muscles working. "
        "Pork, whole grains, beans, and fortified bread and cereal have it. Drinking a lot of alcohol makes it hard "
        "for your body to take in and keep."
    ),
    "riboflavin": (
        "Riboflavin helps turn food into energy and helps other B vitamins do their work. Milk, yogurt, eggs, meat, "
        "mushrooms, and fortified cereal have it. Any extra from supplements turns urine bright yellow, which is "
        "harmless."
    ),
    "niacin": (
        "Niacin helps turn food into energy and keeps your skin, nerves, and digestion healthy. Meat, poultry, fish, "
        "peanuts, and fortified bread and cereal have it, and your body makes some from tryptophan. Large doses from "
        "supplements can make your skin flush red, hot, and itchy."
    ),
    "pantothenic_acid": (
        "Pantothenic acid helps turn food into energy and make fats. Nearly every food has some, which is where its "
        "name comes from: “pantothen” is Greek for “from everywhere.” Getting too little is very rare."
    ),
    "vitamin_b6": (
        "Vitamin B6 helps you use protein, make red blood cells, and keep your brain and immune system working. Fish, "
        "poultry, potatoes, chickpeas, bananas, and fortified cereal have it. Too much from supplements over a long "
        "time can damage the nerves in your hands and feet."
    ),
    "biotin": (
        "Biotin helps turn food into energy. Eggs, liver, fish, meat, nuts, seeds, and sweet potatoes have it, and "
        "too little is rare. High doses, as in hair and nail supplements, can make some lab tests wrong, so tell your "
        "doctor if you take them."
    ),
    "folate": (
        "Folate helps make DNA and new cells, including red blood cells. It matters most just before and early in "
        "pregnancy, when it helps prevent birth defects of the brain and spine. Leafy greens, beans, lentils, "
        "asparagus, and bread and cereal with added folic acid have it."
    ),
    "vitamin_b12": (
        "Vitamin B12 keeps your nerves and blood cells healthy and helps make DNA. Only animal foods have it "
        "naturally: meat, fish, eggs, and dairy. If you eat few of them, or you’re over 50 and absorb less, fortified "
        "foods or a supplement are the usual way to get enough."
    ),
    "choline": (
        "Your body uses choline to build cell walls and to make a messenger that nerves use for memory and movement. "
        "Eggs, meat, fish, and soybeans have the most. Your body makes some, but not enough, and many people get less "
        "than the target."
    ),
    "vitamin_c": (
        "Vitamin C helps heal wounds, keeps gums and skin healthy, and protects cells from damage. It also helps your "
        "body take in iron from plants. Citrus fruit, peppers, strawberries, kiwi, broccoli, and tomatoes have it, "
        "and cooking destroys some."
    ),
    "vitamin_d": (
        "Vitamin D helps your body take in calcium, for strong bones and muscles. Few foods have much: fatty fish, "
        "egg yolks, and milk or cereal with vitamin D added. Your skin also makes it in sunlight, which a food diary "
        "can’t count."
    ),
    "vitamin_e": (
        "Vitamin E protects cells from damage and helps your immune system. Nuts, seeds, and oils such as sunflower "
        "and safflower oil have the most, and leafy greens some. Too much from supplements can make bleeding more "
        "likely."
    ),
    "vitamin_k": (
        "Vitamin K helps your blood clot and keeps your bones healthy. Leafy greens such as kale, spinach, and "
        "collards have by far the most. If you take a blood thinner such as warfarin, keep the amount you eat steady "
        "from day to day."
    ),
    # Minerals
    "calcium": (
        "Calcium builds bones and teeth, and helps your muscles, nerves, and heart work. Dairy, tofu made with "
        "calcium, fortified plant milk, canned fish with the bones, and leafy greens such as kale have it. Vitamin D "
        "helps you take it in."
    ),
    "chromium": (
        "Chromium was long thought to help insulin move sugar from your blood into your cells, but newer research "
        "suggests that the body may not need it at all. Broccoli, whole grains, meat, and some spices have a little, "
        "and few foods list how much."
    ),
    "copper": (
        "Copper helps make red blood cells and connective tissue, and keeps your nerves and immune system healthy. "
        "Shellfish, liver, nuts, seeds, whole grains, and dark chocolate have it. Taking a lot of zinc can lead to "
        "too little copper."
    ),
    "iodine": (
        "Your thyroid uses iodine to make hormones that control how your body uses energy. Iodized salt, seafood, "
        "seaweed, dairy, and eggs have it. The salt in packaged food usually isn’t iodized, and few foods list how "
        "much iodine they have."
    ),
    "iron": (
        "Iron carries oxygen in your blood. Meat, fish, and poultry have the kind your body takes in best. Beans, "
        "lentils, spinach, and fortified cereal have another kind: vitamin C in the same meal helps you take it in, "
        "and tea or coffee makes it harder."
    ),
    "magnesium": (
        "Magnesium helps your muscles and nerves work, keeps your heartbeat steady, and is part of your bones. Nuts, "
        "seeds, beans, whole grains, leafy greens, and dark chocolate have it. Too much from supplements mostly "
        "causes diarrhea."
    ),
    "manganese": (
        "Manganese helps your body make energy, build bone, and protect cells from damage. Shellfish, nuts, beans, "
        "whole grains, tea, and pineapple have plenty, so most people get enough."
    ),
    "molybdenum": (
        "Your body uses molybdenum to process proteins and DNA, and to break down drugs and toxins. Beans, lentils, "
        "peas, whole grains, and nuts have it. Getting too little almost never happens, and few foods list how much "
        "they have."
    ),
    "phosphorus": (
        "Phosphorus builds bones and teeth together with calcium, and helps your cells store and use energy. Dairy, "
        "meat, fish, beans, nuts, and whole grains have it, and many packaged foods and colas have it added. Most "
        "people get more than enough, and with kidney disease it can build up."
    ),
    "potassium": (
        "Potassium helps your nerves and muscles work, your heart among them, and offsets the effect of sodium on "
        "blood pressure. Potatoes, beans, bananas, leafy greens, and other fruit and vegetables have it, and so do "
        "milk and yogurt. With kidney disease, it can build up, so ask your doctor how much is right."
    ),
    "selenium": (
        "Selenium helps make thyroid hormones and protects cells from damage. Fish, meat, eggs, and grains have it, "
        "and Brazil nuts so much that a single nut can cover a day. A handful of them every day can be too much over "
        "time."
    ),
    "sodium": (
        "Sodium keeps the right amount of water in your body and helps your nerves and muscles work. Most of it comes "
        "from the salt in packaged and restaurant food, not from the salt shaker. Bread, pizza, sandwiches, cold "
        "cuts, soup, and cheese are some of the biggest sources."
    ),
    "zinc": (
        "Zinc helps your immune system, wound healing, and your senses of taste and smell. Oysters have by far the "
        "most, and meat, crab, beans, nuts, and fortified cereal have it too. Too much from supplements can lead to "
        "too little copper."
    ),
}

# The fact sheets that the NIH's Office of Dietary Supplements writes for
# consumers: what a nutrient does, how much of it is in common foods, and who
# may get too little.
FACT_SHEET = "https://ods.od.nih.gov/factsheets/{}-Consumer/"
FACT_SHEETS = {
    "omega_3": "Omega3FattyAcids", "ala": "Omega3FattyAcids", "epa_dha": "Omega3FattyAcids", "vitamin_a": "VitaminA",
    "thiamin": "Thiamin", "riboflavin": "Riboflavin", "niacin": "Niacin", "pantothenic_acid": "PantothenicAcid",
    "vitamin_b6": "VitaminB6", "biotin": "Biotin", "folate": "Folate", "vitamin_b12": "VitaminB12",
    "choline": "Choline", "vitamin_c": "VitaminC", "vitamin_d": "VitaminD", "vitamin_e": "VitaminE",
    "vitamin_k": "VitaminK", "calcium": "Calcium", "chromium": "Chromium", "copper": "Copper", "iodine": "Iodine",
    "iron": "Iron", "magnesium": "Magnesium", "manganese": "Manganese", "molybdenum": "Molybdenum",
    "phosphorus": "Phosphorus", "potassium": "Potassium", "selenium": "Selenium", "zinc": "Zinc",
}


def fact_sheet(key: str) -> Optional[str]:
    """Where to read more about a nutrient, if the NIH has a fact sheet about it"""
    name = FACT_SHEETS.get(key)
    return FACT_SHEET.format(name) if name else None
