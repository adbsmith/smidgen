"""
What's in a food, as far as anyone can tell, so that suggestions can leave out
what someone doesn't eat.

This errs on the safe side. A food counts as having something when it may well
have it, such as milk in bread from a store. A dish or product whose recipe
nobody knows counts as unknown, and isn't suggested to anyone who avoids
anything.

The USDA's foods are told apart by their food group and their name, and
recipes by their ingredients. Scanned products and people's own foods are
unknown, because nobody here knows their ingredients.
"""
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from .models import Food, UserProfile

# What someone can avoid, in the order the settings list them
ALLERGIES = ("milk", "egg", "fish", "shellfish", "tree_nut", "peanut", "wheat", "gluten", "soy", "sesame")
AVOIDABLE = (*ALLERGIES, "pork", "beef")

# What each diet leaves out. Pork and beef always count as meat as well.
DIETS: dict[str, frozenset[str]] = {
    "everything": frozenset(),
    "pescatarian": frozenset({"meat"}),
    "vegetarian": frozenset({"meat", "fish", "shellfish"}),
    "vegan": frozenset({"meat", "fish", "shellfish", "milk", "egg", "honey"}),
}

# --- What a food has in it ---


@dataclass(frozen=True)
class _Rule:
    tags: frozenset[str]
    words: re.Pattern[str]
    # Phrases that look like the words but aren't, which are taken out first
    blank: Optional[re.Pattern[str]] = None
    # When the name has this, the rule doesn't count at all
    unless: Optional[re.Pattern[str]] = None

    def matches(self, name: str) -> bool:
        if self.unless and self.unless.search(name):
            return False
        return bool(self.words.search(self.blank.sub(" ", name) if self.blank else name))


def _rule(tags: str, words: str, blank: Optional[str] = None, unless: Optional[str] = None) -> _Rule:
    return _Rule(
        frozenset(tags.split()), re.compile(rf"\b(?:{words})\b"),
        re.compile(blank) if blank else None, re.compile(unless) if unless else None,
    )


# Names are matched in lower case. Every rule lists the plural where there is one.
_RULES = (
    _rule(
        "meat pork",
        r"pork|hams?|bacon|prosciutto|pancetta|guanciale|lard|chorizo|chitterlings|hocks?|spareribs|boar|pigs?|"
        r"carnitas|chicharrones|cracklings|pepperoni|salami|bologna|frankfurters?|franks|hot ?dogs?|sausages?|"
        r"bratwurst|kielbasa|mortadella|scrapple|spam|gelatine?|drippings|animal fat|luncheon meat|liverwurst",
        blank=r"\b(?:turkey|chicken|beef) (?:bacon|ham)\b",
    ),
    _rule(
        "meat beef",
        r"beef|veal|beefalo|brisket|corned|oxtails?|hamburgers?|cheeseburgers?|pastrami|bologna|frankfurters?|"
        r"franks|hot ?dogs?|salami|pepperoni|meatballs?|meatloaf|gelatine?|drippings|animal fat|luncheon meat",
    ),
    _rule(
        "meat",
        r"lamb|mutton|goats?|venison|bison|buffalo|elk|moose|caribou|reindeer|deer|antelope|horse|rabbits?|"
        r"squirrels?|opossums?|raccoons?|beavers?|muskrats?|bears?|whales?|seals?|sea lions?|walrus|owls?|"
        r"chickens?|hens?|capons?|turkeys?|ducks?|goose|geese|quail|pheasants?|grouse|ptarmigans?|squab|ostrich|"
        r"emu|poultry|frogs?|turtles?|alligators?|giblets|gizzards?|tripe|sweetbreads?|tongues?|livers?|"
        r"hearts?|brains?|marrow|tallow|suet|broth|stock|bouillon|consomme|jerky|pemmican|pate|meats?|"
        r"steaks?|game|haggis|braunschweiger",
        blank=(
            r"^eggs?, \w+|\b(?:duck|goose|quail|turkey|chicken) eggs?\b|"
            r"\b(?:coconut|crab|lobster|clam|whelk|conch|snail|nut|kernel|seed|grated) meats?\b|"
            r"\bmeat (?:substitute|analog|extender)\w*|\bmeatless\b|\bblack turtle\b|\bbullock'?s-heart\b|"
            r"\bhearts? of (?:palm|romaine|celery|artichoke)\b|\b(?:artichoke|palm|romaine|lettuce|celery) hearts?\b|"
            r"\bcod liver\b|\b(?:milk|cheese), (?:goat|sheep|(?:indian |water )?buffalo|camel)\b|"
            r"\b(?:goat|sheep|buffalo|camel)'?s? (?:milk|cheese)\b|\bwater buffalo\b|"
            r"\b(?:chicken|hens?) of the woods\b|\b(?:vegetable|fish) (?:broth|stock)\b|\bvegetable marrow\b|"
            r"\b(?:salmon|tuna|swordfish|halibut|fish|cauliflower|tofu|portobello) steaks?\b|\bpoultry seasoning\b"
        ),
    ),
    _rule("meat", r"kidneys?", unless=r"\bbeans?\b"),
    _rule(
        "fish",
        r"(?!shellfish|crayfish|crawfish|cuttlefish|jellyfish|starfish)\w*fish(?:es)?|salmon|tuna|cod|haddock|"
        r"halibut|tilapia|trout|sardines?|anchovy|anchovies|mackerel|herring|pollock|bass|snapper|flounder|sole|"
        r"perch|pike|carp|mahimahi|mahi|roughy|whiting|smelts?|eels?|caviar|roe|lox|surimi|sturgeon|shad|pompano|"
        r"grouper|croaker|mullet|ling|lingcod|walleye|seatrout|crappie|wahoo|bonito|barracuda|marlin|shark|"
        r"skate|menhaden|isinglass|worcestershire|caesar|dashi|katsuobushi|gefilte|bottarga|seafood",
    ),
    _rule(
        "shellfish",
        r"shellfish|crustaceans?|mollusks?|molluscs?|shrimps?|prawns?|crabs?|crabmeat|lobsters?|crayfish|"
        r"crawfish|langostinos?|langoustines?|krill|clams?|oysters?|mussels?|scallops?|squid|calamari|octopus|"
        r"cuttlefish|snails?|escargots?|abalone|conch|whelks?|seafood|sea urchins?|sea cucumbers?|scampi|"
        r"cockles?|periwinkles?|chitons?|gumboots|ascidians?|tunicates?|oopah|sea squirts?",
        blank=(
            r"\boyster mushrooms?\b|\bmushrooms?, oyster\b|\bsummer, scallop\b|\bscallop squash\b|"
            r"\boyster ?(?:plant|crackers)\b|\bvegetable oyster\b|\b(?:emu|ostrich), oyster\b|\bcrab ?apples?\b|"
            r"\bapples?, crab\b"
        ),
    ),
    _rule(
        "milk",
        r"milks?|buttermilk|cheeses?|butter|buttered|cream|creams|creamer|yogh?urts?|kefir|whey|casein|"
        r"caseinates?|lactose|lactalbumin|ghee|custards?|ice cream|gelato|paneer|ricotta|mozzarella|parmesan|"
        r"cheddar|feta|brie|camembert|provolone|gouda|edam|mascarpone|halloumi|queso|quark|curds?|whiteners?|"
        r"half and half|milkfat|eggnog|latte|cappuccino|mocha|macchiato|alfredo|bechamel|leche|margarine|"
        # Scrambled eggs and omelets are mostly made with some milk
        r"scrambled|omelets?|omelettes?",
        blank=(
            r"\b(?:coconut|almond|soy|rice|oat|cashew|hemp|pea|flax|macadamia|hazelnut|walnut|pistachio|quinoa|"
            r"nut|seed|plant) (?:milks?|creams?|creamers?|yogh?urts?|cheeses?|butters?)\b|"
            r"\bmilks?, (?:coconut|almond|soy|rice|oat|cashew)\b|"
            r"\b(?:peanut|almond|cashew|hazelnut|sesame|sunflower|pumpkin|apple|cocoa|cacao|shea|pecan|walnut|"
            r"macadamia|pistachio|mango|kokum|nutmeg|ucuhuba|hard) butters?\b|"
            r"\bbutters?, (?:peanut|almond|cashew|sesame|apple|cocoa)\b|\bcream of (?:tartar|wheat|rice)\b|"
            r"\bcream[- ]style\b|\bcream soda\b|\b(?:soy)?bean,? curds?(?: cheese)?\b|\bmilk thistle\b|"
            r"\bbutter beans?\b|\bbeans?, (?:lima|butter)\b|\bcreamed coconut\b"
        ),
    ),
    _rule(
        "egg",
        r"eggs?|yolks?|albumen|albumin|mayonnaise|mayo|meringues?|custards?|eggnog|omelets?|omelettes?|"
        r"frittatas?|quiches?|souffles?|french toast|aioli|hollandaise|bearnaise|carbonara|challah|brioche|"
        r"tempura|eggwhites?|pastas?, fresh",
        blank=r"\begg ?plants?\b",
    ),
    _rule(
        "egg",
        r"noodles?",
        unless=r"\b(?:rice|cellophane|mung|soba|udon|ramen|somen|shirataki|kelp|glass|zucchini|yam|konjac)\b",
    ),
    _rule("honey", r"honey|honeys|honeycomb|bee pollen|royal jelly|propolis"),
    _rule("peanut", r"peanuts?|groundnuts?|goobers?|satay|mixed nuts"),
    _rule(
        "tree_nut",
        r"almonds?|cashews?|walnuts?|pecans?|pistachios?|hazelnuts?|filberts?|macadamias?|brazil ?nuts?|"
        r"brazilnuts?|pine ?nuts?|pinyons?|pinons?|pignolias?|chestnuts?|beechnuts?|butternuts?|hickory ?nuts?|"
        r"hickorynuts?|heartnuts?|ginkgo|acorns?|nuts?|praline|marzipan|nutella|pesto|baklava|frangipane|"
        r"gianduja|amaretto|amaretti|pili|pilinuts?|chinquapins?|chinkapins?|shea",
        blank=(
            r"\bwater ?chestnuts?\b|\bchestnuts?, water\b|\b(?:butternut|acorn) squash\b|"
            r"\bwinter, (?:butternut|acorn)\b|\btiger ?nuts?\b"
        ),
    ),
    _rule(
        "wheat gluten",
        r"wheat|semolina|durum|bulgur|bulghur|couscous|farina|spelt|kamut|khorasan|einkorn|emmer|farro|freekeh|"
        r"triticale|seitan|\w*breads?|breadcrumbs?|breadsticks?|breading|crumbs?|buns?|rolls|bagels?|pitas?|"
        r"naans?|croissants?|crackers?|pretzels?|pastas?|macaroni|spaghetti|linguine|fettuccine|penne|rigatoni|"
        r"vermicelli|lasagnas?|lasagne|ravioli|tortellini|gnocchi|orzo|udon|ramen|somen|soba|lo mein|chow mein|"
        r"dumplings?|wontons?|potstickers?|gyoza|matzo|matzoh|matzah|panko|croutons?|stuffing|cakes?|cupcakes?|"
        r"cookies?|muffins?|pancakes?|waffles?|biscuits?|scones?|pastry|pastries|pies?|pizzas?|soy sauce|"
        r"teriyaki|breaded|batter|battered|graham|bran|tabbouleh|roux|gluten|flours?|chapatis?|rotis?|"
        r"parathas?|empanadas?|samosas?|strudel|phyllo|filo|tempura",
        blank=(
            r"\bsweetbreads?\b|\b(?:rice|corn|potato|soy|almond|chickpea|garbanzo|coconut|oat|tapioca|arrowroot|"
            r"acorn|peanut|buckwheat|sorghum|millet|cassava|quinoa|amaranth|teff|carob|masa|bean|lupin|sesame|"
            r"sunflower|chestnut|cottonseed|rye|barley|nut|seed|banana|plantain|lentil|pea|fava|hemp|flaxseed|"
            r"mesquite) flours?\b|"
            r"\bflours?, (?:rice|corn|potato|soy|almond|chickpea|coconut|oat|tapioca|arrowroot|buckwheat|sorghum|"
            r"millet|cassava|quinoa|amaranth|teff|carob|masa|bean|chestnut|rye|barley|banana|lentil|pea|fava|hemp)\b|"
            r"\b(?:rice|corn) cakes?\b|\bcakes?, rice\b|\brice crackers?\b|\bcrackers?, rice\b|"
            r"\b(?:rice|oat|corn) bran\b|\bgluten[- ]free\b|\bvermicelli, made from soy\b|\bpie spice\b"
        ),
    ),
    _rule(
        "wheat gluten",
        r"noodles?",
        unless=r"\b(?:rice|cellophane|mung|shirataki|kelp|glass|zucchini|yam|konjac|bean thread)\b",
    ),
    # Corn tortillas are only corn
    _rule("wheat gluten", r"tortillas?|wraps?", unless=r"^(?!.*\bflour\b).*\bcorn\b"),
    _rule(
        "gluten",
        r"barley|rye|ryes|malt|malted|malts|oats?|oatmeal|beers?|ales?|lager|brewer'?s yeast|miso",
        blank=r"\b(?:ginger|root|birch) (?:ale|beer)s?\b|\bgluten[- ]free (?:oats?|beers?)\b",
    ),
    _rule(
        "soy",
        r"soy|soya|soybeans?|soymilks?|edamame|tofu|tempeh|miso|natto|tamari|shoyu|teriyaki|"
        r"textured vegetable protein|tvp|bean curds?|lecithin|okara|yuba|margarine|cooking spray|meat extender",
    ),
    _rule(
        "sesame",
        r"sesame|tahini|tahina|hummus|houmous|hommus|halva|halvah|halwa|benne|gomasio|gomashio|za'?atar|"
        r"baba (?:gh|g)anou(?:sh|j)|everything bagels?|furikake|dukkah|dukka",
    ),
)

# A dish, a mix, or something made in a factory, whose recipe nobody knows
_PREPARED = re.compile(
    r"\b(?:sauces?|gravy|gravies|breaded|breading|batter|battered|coated|coating|stuffed|stuffing|casseroles?|"
    r"pot pies?|soups?|stews?|chowders?|bisque|gumbo|chili con carne|chili with beans|sandwich(?:es)?|burgers?|"
    r"burritos?|tacos?|tamales?|enchiladas?|quesadillas?|nachos|pizzas?|lasagnas?|salads?|dressings?|dips?|"
    r"spreads?|mix|mixes|mixture|frozen dinner|tv dinner|entrees?|prepared from recipe|home recipe|"
    r"home[- ]prepared|homemade|recipe|restaurant|fast food|imitation|substitutes?|replacements?|replacers?|"
    r"analogs?|meatless|vegetarian|vegan|veggie|plant-based|nuggets?|tenders|fingers|sticks|fritters?|"
    r"croquettes?|puddings?|desserts?|candied|glazed|marinated|seasoned|flavou?red|flavou?rs?|au gratin|scalloped|"
    r"creamed|"
    r"souffles?|puffs|tots|french fried|fries|onion rings|fat added|babyfood|formulated|protein-fortified|"
    r"non-?dairy|dairy-free|ice cream|frozen yogurt|novelty|novelties|shakes?|smoothies?|bars?|granola|"
    r"trail mix|kimchi|surimi|refried|falafel|coleslaw|pie filling|pancakes|latkes|shortening|hash(?! browns?)|"
    r"syrups?|toppings?|fried rice|curry|curries|kebabs?|meatballs?|meatloaf|dumplings?|wontons?|egg rolls?|"
    r"spring rolls?|sushi|tempura|teriyaki|barbecue|bbq|deviled|jerky|sausages?|frankfurters?|hot ?dogs?|"
    r"bologna|salami|pepperoni|luncheon|deli|cold cuts|pate|liverwurst|braunschweiger|scrapple|spam|"
    r"instant breakfast|protein powder|lightened|almond paste|marzipan|baked beans|beans, baked|pork and beans|"
    r"covered)\b"
)
# Words in names that look like a dish's or an ingredient's but aren't: olive oil is "salad or cooking",
# and a custard apple is a fruit
_MISLEADING = re.compile(
    r"\bsalad or cooking\b|\b(?:extra )?(?:heavy|light) syrup(?: pack)?\b|\bsyrup pack\b|\bfor stew(?: or kabob)?\b|"
    r"\bcottage, creamed\b|\bcurry powder\b|\bcustard[- ]apples?\b|\bspaghetti squash\b|\bwinter, spaghetti\b|"
    r"\bbread and butter pickles\b|\brelish, (?:hamburger|hot dog)\b|\b(?:hamburger|hot dog) relish\b"
)
# A brand, such as KRAFT or MORNINGSTAR, says that it's a product
_BRAND = re.compile(r"\b[A-Z][A-Z'&.-]{2,}\b")
_NOT_BRANDS = {"USDA", "KAMUT", "NFS", "DHA", "EPA", "ALA"}

# Meat that doesn't say which animal it's from may be pork or beef
_ANIMAL = re.compile(
    r"\b(?:chickens?|hens?|capons?|roosters?|turkeys?|ducks?|goose|geese|lamb|mutton|goats?|venison|bison|"
    r"buffalo|elk|moose|caribou|reindeer|deer|antelope|horse|rabbits?|squirrels?|opossums?|raccoons?|beavers?|"
    r"muskrats?|bears?|whales?|seals?|sea lions?|walrus|owls?|quail|pheasants?|grouse|ptarmigans?|squab|"
    r"ostrich|emu|guinea|poultry|frogs?|turtles?|alligators?)\b"
)

# Cooking that may use butter, lard, or oil, and names that say which
_COOKED_IN_FAT = re.compile(
    r"\b(?:cooked|fried|baked|broiled|roasted|grilled|sauteed|scrambled|omelets?|stir-fried|braised|stewed|"
    r"barbecued|smothered|toasted|rotisserie)\b"
)
_FAT_SAID = re.compile(
    r"\bno added fat\b|\bfat not added\b|\bwithout (?:added )?fat\b|\bfat added\b|"
    r"\b(?:made |fried )?with (?:oil|butter|margarine|lard|cooking spray|animal fat|shortening)\b"
)


# How meat, fish, or eggs were cooked. Without it, nobody said, and they may have been fried in batter.
_METHOD = re.compile(
    r"\b(?:raw|baked|broiled|roasted|grilled|fried|steamed|poached|boiled|stewed|braised|smoked|dried|canned|"
    r"pickled|cured|sauteed|scrambled|omelets?)\b"
)
# Dishes in the survey's categories of plain foods, such as "Salmon loaf" or "Egg, Benedict"
_DISH = re.compile(
    r"\b(?:style|a la|loaf|loaves|patty|patties|cakes?|imperial|newburg|scampi|casino|rockefeller|creole|"
    r"benedict|foo yung|pot roast|cocktail|fondue|balls?|turnovers?|pies?|chop suey|chow mein|kabobs?|chips|"
    r"on (?:a )?(?:bun|biscuit|bagel|english muffin|bread|toast|roll|croissant)|plate|platter|dinner|fajitas?|"
    r"risotto|paella|pilaf|jambalaya|biryani|huevos|rancheros)\b|"
    r"\bwith (?!(?:added )?(?:oil|salt|butter|margarine|cooking spray|animal fat|lard|shortening|skin|bones?|"
    r"peanuts|water|milk|sugar|added|no)\b)"
)


def _key(category: Optional[str]) -> str:
    """A category's name without what varies from one USDA file to another, like "Otherfruit" for "Other fruit\""""
    return re.sub(r"[^a-z]", "", (category or "").lower())


# The USDA's food groups whose foods are mostly one thing, and what they always have.
# These are SR Legacy's and Foundation Foods' groups, where cooked means cooked without fat.
_GROUPS: dict[str, frozenset[str]] = {
    "Beef Products": frozenset({"meat", "beef"}),
    "Pork Products": frozenset({"meat", "pork"}),
    "Poultry Products": frozenset({"meat"}),
    "Lamb, Veal, and Game Products": frozenset({"meat"}),
    "Finfish and Shellfish Products": frozenset(),
    "Dairy and Egg Products": frozenset(),
    "Fruits and Fruit Juices": frozenset(),
    "Vegetables and Vegetable Products": frozenset(),
    "Legumes and Legume Products": frozenset(),
    "Nut and Seed Products": frozenset(),
    "Cereal Grains and Pasta": frozenset(),
    "Spices and Herbs": frozenset(),
    "Fats and Oils": frozenset(),
    "Beverages": frozenset(),
    "American Indian/Alaska Native Foods": frozenset(),
}
_DAIRY = "Dairy and Egg Products"
_SEAFOOD = "Finfish and Shellfish Products"

# The same for the survey's categories. The survey's names leave out what
# people didn't say, such as the fat that eggs were fried in.
_SURVEY: dict[str, frozenset[str]] = {
    _key(name): frozenset(tags.split()) for name, tags in {
        "Milk, whole": "milk", "Milk, reduced fat": "milk", "Milk, lowfat": "milk", "Milk, nonfat": "milk",
        "Flavored milk, whole": "milk", "Flavored milk, reduced fat": "milk", "Flavored milk, lowfat": "milk",
        "Flavored milk, nonfat": "milk", "Cheese": "milk", "Cottage/ricotta cheese": "milk",
        "Yogurt, regular": "milk", "Yogurt, Greek": "milk", "Plant-based milk": "", "Milk substitutes": "",
        "Beef, excludes ground": "meat beef", "Ground beef": "meat beef", "Pork": "meat pork",
        "Lamb, goat, game": "meat", "Liver and organ meats": "meat", "Chicken, whole pieces": "meat",
        "Turkey, duck, other poultry": "meat", "Fish": "fish", "Shellfish": "shellfish", "Eggs and omelets": "egg",
        "Bacon": "meat", "Beans, peas, legumes": "", "Nuts and seeds": "", "Rice": "",
        "Pasta, noodles, cooked grains": "", "Oatmeal": "gluten", "Grits and other cooked cereals": "",
        "Apple": "", "Apples": "", "Bananas": "", "Grapes": "", "Peaches and nectarines": "", "Strawberries": "",
        "Blueberries and other berries": "", "Citrus fruits": "", "Melons": "", "Dried fruits": "",
        "Other fruit and fruit salads": "", "Other fruits and fruit salads": "", "Pears": "", "Pineapple": "",
        "Mango and papaya": "", "Tomatoes": "", "Carrots": "", "Other red and orange vegetables": "",
        "Broccoli": "", "Spinach": "", "Lettuce and lettuce salads": "", "Other dark green vegetables": "",
        "Dark green vegetables, excludes lettuce": "", "String beans": "", "Cabbage": "", "Onions": "", "Corn": "",
        "Other starchy vegetables": "", "Other vegetables and combinations": "",
        "White potatoes, baked or boiled": "", "Citrus juice": "", "Apple juice": "", "Other fruit juice": "",
        "Vegetable juice": "", "Salad dressings and vegetable oils": "", "Olives, pickles, pickled vegetables": "",
    }.items()
}
# What isn't cooked, or nothing hides in
_AS_IS = {_key(name) for name in (
    "Milk, whole", "Milk, reduced fat", "Milk, lowfat", "Milk, nonfat", "Flavored milk, whole",
    "Flavored milk, reduced fat", "Flavored milk, lowfat", "Flavored milk, nonfat", "Cheese",
    "Cottage/ricotta cheese", "Yogurt, regular", "Yogurt, Greek", "Plant-based milk", "Milk substitutes",
    "Nuts and seeds", "Citrus juice", "Apple juice", "Other fruit juice", "Vegetable juice",
    "Salad dressings and vegetable oils", "Olives, pickles, pickled vegetables",
)}
# Cereal cooked with milk or water, where the survey leaves out which when nobody said
_MILK_OR_WATER = {_key("Oatmeal"), _key("Grits and other cooked cereals")}
_MEAT_FISH_EGGS = {_key(name) for name in (
    "Beef, excludes ground", "Ground beef", "Pork", "Lamb, goat, game", "Liver and organ meats",
    "Chicken, whole pieces", "Turkey, duck, other poultry", "Fish", "Shellfish", "Eggs and omelets", "Bacon",
)}

# Bread from a store may have milk, eggs, soy, or sesame in it, or traces of them
_BREAD = frozenset({"wheat", "gluten", "milk", "egg", "soy", "sesame"})
_BREADS = {_key(name) for name in ("Yeast breads", "Rolls and buns", "Bagels and English muffins")}
_SOY_FOODS = {_key("Soy and meat-alternative products"), _key("Processed soy products")}


def _base(text: str, category: Optional[str]) -> Optional[frozenset[str]]:
    """What a food has for sure, from its group. None for a dish or product, or what's in a group of those."""
    if category in _GROUPS:
        return _GROUPS[category]
    group = _key(category)
    if group in _SURVEY:
        return _SURVEY[group]
    # Groups that are mostly dishes and products, with a few plain foods
    if group in _BREADS or (category == "Baked Products" and text.startswith("bread,")):
        return _BREAD
    if group == "tortillas" or (category == "Baked Products" and text.startswith("tortillas")):
        return frozenset() if re.search(r"\bcorn\b", text) and "flour" not in text else None
    if group in _SOY_FOODS:
        # Soy itself, but not what's made to taste like meat
        plain = re.match(r"(?:tofu|tempeh|edamame|soybeans?|textured vegetable protein)\b", text)
        return frozenset({"soy"}) if plain else None
    if category == "Breakfast Cereals":
        if "ready-to-eat" not in text:
            return frozenset()
        return frozenset({"wheat", "gluten"}) if text == "cereals ready-to-eat, wheat germ, toasted, plain" else None
    if category == "Snacks" or group == "popcorn":
        plain = re.search(r"\b(?:air|oil)[- ]popped\b|\bpopped in oil\b|\brice cakes, brown rice, plain\b", text)
        return frozenset() if plain and not re.search(r"\b(?:butter|cheese|caramel|kettle|microwave)", text) else None
    return None


@lru_cache(maxsize=20000)
def usda_contents(name: str, category: Optional[str]) -> Optional[frozenset[str]]:
    """What one of the USDA's foods has, or may have, in it. None when there's no telling."""
    text = _MISLEADING.sub(" ", name.lower())
    base = _base(text, category)
    if base is None or set(_BRAND.findall(name)) - _NOT_BRANDS or ("yogurt" in text and "plain" not in text):
        return None
    if _PREPARED.search(text):
        return None
    group = _key(category)
    if group in _SURVEY and (
        _DISH.search(text)
        or (group in _MEAT_FISH_EGGS and not _METHOD.search(text))
        or (group not in _AS_IS and _COOKED_IN_FAT.search(text) and not _FAT_SAID.search(text))
        or (group in _MILK_OR_WATER and not re.search(r"\b(?:water|milk)\b", text))
    ):
        return None
    if category == _DAIRY and re.search(r"\b(?:fried|scrambled|omelets?)\b", text) and not _FAT_SAID.search(text):
        return None
    # "Nuts, coconut meat" is in the group of nuts, but it isn't one
    text = re.sub(r"^nuts, ", "", text)
    tags = set(base)
    for rule in _RULES:
        if rule.matches(text):
            tags |= rule.tags
    if category == _DAIRY and not tags & {"milk", "egg"}:
        tags.add("milk")
    if category == _SEAFOOD and not tags & {"fish", "shellfish"}:
        tags |= {"fish", "shellfish"}
    if re.search(r"\bgluten[- ]free\b", text):
        tags -= {"wheat", "gluten"}
    if tags & {"pork", "beef"}:
        tags.add("meat")
    elif "meat" in tags and not _ANIMAL.search(text):
        tags |= {"pork", "beef"}
    return frozenset(tags)


def contents(food: Food, inside: frozenset[int] = frozenset()) -> Optional[frozenset[str]]:
    """What a food has, or may have, in it. None when there's no telling."""
    if food.source == "usda":
        return usda_contents(food.name, food.category)
    if food.source == "recipe" and food.recipe and food.recipe.ingredients and food.id not in inside:
        tags: set[str] = set()
        for ingredient in food.recipe.ingredients:
            part = contents(ingredient.food, inside | {food.id})
            if part is None:
                return None
            tags |= part
        return frozenset(tags)
    return None


def names_in(food: Food, inside: frozenset[int] = frozenset()) -> list[str]:
    """A food's names, and its ingredients' for a recipe"""
    names = [food.name, food.aliases or ""]
    if food.source == "recipe" and food.recipe and food.id not in inside:
        for ingredient in food.recipe.ingredients:
            names += [*names_in(ingredient.food, inside | {food.id}), ingredient.original_text or ""]
    return names


# --- What someone avoids ---

# Words that people may type for what the settings have a box for
_WORD_TAGS: dict[str, frozenset[str]] = {
    word: frozenset(tags.split()) for word, tags in {
        "milk": "milk", "dairy": "milk", "lactose": "milk", "casein": "milk", "whey": "milk", "egg": "egg",
        "eggs": "egg", "fish": "fish", "shellfish": "shellfish", "seafood": "fish shellfish",
        "nut": "tree_nut peanut", "nuts": "tree_nut peanut", "tree nut": "tree_nut", "tree nuts": "tree_nut",
        "peanut": "peanut", "peanuts": "peanut", "wheat": "wheat", "gluten": "gluten", "soy": "soy",
        "soya": "soy", "soybean": "soy", "soybeans": "soy", "sesame": "sesame", "pork": "pork", "beef": "beef",
        "meat": "meat", "honey": "honey",
    }.items()
}


def forms(word: str) -> set[str]:
    """A word in the singular and the plural: "berry" and "berries", "peach" and "peaches"."""
    word = " ".join(word.lower().split())
    if not word:
        return set()
    one = word
    if len(word) > 4 and word.endswith("ies"):
        one = word[:-3] + "y"
    elif re.search(r"(?:ch|sh|ss|x|z|o)es$", word):
        one = word[:-2]
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        one = word[:-1]
    found = {word, one}
    if re.search(r"[^aeiou]y$", one):
        found.add(one[:-1] + "ies")
    elif re.search(r"(?:ch|sh|ss|us|is|x|z)$", one):
        found.add(one + "es")
    elif one.endswith("o"):
        found |= {one + "s", one + "es"}
    else:
        found.add(one + "s")
    return found


@lru_cache(maxsize=256)
def _words_pattern(words: tuple[str, ...]) -> Optional[re.Pattern[str]]:
    """
    What matches any of the words. Longer ones count inside other words too,
    like "corn" in "popcorn", but "pea" isn't in "chickpeas" or "peanuts".
    """
    parts = set()
    for word in words:
        found = forms(word)
        inside = min(map(len, found), default=0) >= 4
        parts |= {re.escape(form) if inside else rf"\b{re.escape(form)}\b" for form in found}
    return re.compile("|".join(sorted(parts, key=len, reverse=True))) if parts else None


@dataclass(frozen=True)
class Avoided:
    diet: str = "everything"
    avoid: frozenset[str] = frozenset()
    # Other foods, as people wrote them, such as "mushrooms"
    words: tuple[str, ...] = ()

    @property
    def anything(self) -> bool:
        return bool(self.tags) or bool(self.words)

    @property
    def tags(self) -> frozenset[str]:
        typed = (_WORD_TAGS.get(" ".join(word.lower().split()), frozenset()) for word in self.words)
        return DIETS.get(self.diet, frozenset()).union(self.avoid, *typed)


def avoided_by(profile: UserProfile) -> Avoided:
    return Avoided(profile.diet or "everything", frozenset(profile.avoid or ()), tuple(profile.avoid_words or ()))


def fits(food: Food, avoided: Avoided, name: Optional[str] = None) -> bool:
    """Whether a food can be suggested to someone. With nothing set, everything can."""
    if not avoided.anything:
        return True
    found = contents(food)
    if found is None or found & avoided.tags:
        return False
    pattern = _words_pattern(avoided.words)
    return not (pattern and pattern.search(" | ".join([name or "", *names_in(food)]).lower()))
