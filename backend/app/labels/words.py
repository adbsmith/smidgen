"""The words and numbers on labels, and what's likely behind them when a photo wasn't sharp."""
import re
import unicodedata
from functools import lru_cache
from typing import NamedTuple, Optional

# Letters of other alphabets that look the same, and signs that stand between nutrients
_LOOKALIKES = str.maketrans("АВЕКМНОРСТХаеорсухіѕıμ×•·∙|", "ABEKMHOPCTXaeopcyxisiµx;;;I")
_FRACTIONS = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅛": "1/8"}

# The last line is French, which is on Canada's labels next to English
_WORDS = frozenset("""
    total saturated saturates polyunsaturated monounsaturated unsaturated trans cholesterol cholest sodium carbohydrate
    carbohydrates dietary fiber fibre soluble insoluble sugar sugars added includes including protein proteins vitamin
    calcium potassium thiamin thiamine riboflavin niacin folate folic biotin pantothenic pantothenate phosphorus iodine
    magnesium selenium copper manganese chromium molybdenum chloride choline omega serving servings container calories
    nutrition supplement facts amount daily value significant source energy starch caffeine alcohol ingredients contains
    energie lipides satures glucides sucres fibres proteines
""".split())


def _changes(word: str, other: str, most: int) -> int:
    """How many letters make the difference between two words. Above the most that matter, it stops counting."""
    if abs(len(word) - len(other)) > most:
        return most + 1
    row = list(range(len(other) + 1))
    for i, letter in enumerate(word, 1):
        before, row[0] = row[0], i
        for j, wanted in enumerate(other, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (letter != wanted))
    return row[-1]


@lru_cache(maxsize=10_000)
def fix(word: str, words: frozenset[str] = _WORDS) -> str:
    """The word that this must be, such as calcium for "cakium", or else the same word"""
    if word in words:
        return word
    # More can be wrong in a longer word
    near = []
    for known in words:
        most = 1 if len(known) < 7 else 2 if len(known) < 12 else 3
        if (changes := _changes(word, known, most)) <= most:
            near.append((changes, known))
    return min(near)[1] if near else word


# Letters that have to be digits, because there's a digit or a unit next to them
_UNIT_NEXT = r"(?= ?(?:c?g|mg|m[cgoe][gqoa9]|%)(?![a-z]))"
_DIGITS = [(re.compile(pattern), digit) for pattern, digit in (
    (rf"(?<![a-z\d.,])[oq]{_UNIT_NEXT}", "0"), (rf"(?<![a-z\d.,])[il]{_UNIT_NEXT}", "1"),
    (r"(?<=\d)o(?=[\d., %gm]|$)", "0"), (r"(?<=\d)[il](?=[\d., %gm]|$)", "1"),
    (rf"(?<=\d)s{_UNIT_NEXT}", "5"), (rf"(?<![a-z])s(?=\d+{_UNIT_NEXT})", "5"),
    (rf"(?<![a-z])[il](?=\d+{_UNIT_NEXT})", "1"), (r"(?<![a-z\d])o(?=[.,]\d)", "0"),
)]


def read(text: str) -> str:
    """Text in small letters and without accents, with the words and numbers of a label put right"""
    for sign, fraction in _FRACTIONS.items():
        text = text.replace(sign, f" {fraction}")
    # "TotalFat", when the space wasn't seen
    text = re.sub(r"(?<=[a-z]{3})(?=[A-Z][a-z]{2})", " ", text.translate(_LOOKALIKES))
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).lower()
    text = re.sub(r"[a-z]{4,}", lambda found: fix(found[0]), text)
    for pattern, digit in _DIGITS:
        text = pattern.sub(digit, text)
    return re.sub(r"\s+", " ", text).strip()


# --- Numbers ---

# An amount or a percentage
VALUE = re.compile(
    r"(?P<less><|less than|moins de)? ?(?P<number>\d+(?:[.,]\d+)*|[.,]\d+) ?(?P<unit>%|[a-zµ]{1,4}(?![a-z]))?"
)
_UNITS = {"g": "g", "q": "g", "mg": "mg", "mcg": "µg", "µg": "µg", "ug": "µg", "iu": "iu", "ui": "iu"}
_MISREAD_UNITS = [(re.compile(r"m[cgoe][gqoac]"), "µg"), (re.compile(r"mq|rng|ing|img|mng|ng|rg|mgs"), "mg")]


def ends(value: re.Match[str]) -> tuple[int, int]:
    """Where an amount starts and ends, without the spaces around it"""
    text = value[0]
    return value.end() - len(text.lstrip()), value.start() + len(text.rstrip())


def number(text: str) -> float:
    """1.5 from "1,5", 1520 from "1,520", and 0.7 from "07", because a point is easy to miss"""
    if re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+", text):
        return float(text.replace(",", ""))
    if re.fullmatch(r"0\d+", text):
        text = f"0.{text[1:]}"
    whole, *rest = re.split(r"[.,]", text)
    return float(f"{whole or 0}.{''.join(rest)}")


def unit(text: Optional[str]) -> Optional[str]:
    """g, mg, µg, or iu. None if it's something else, or can't be read."""
    text = text or ""
    return _UNITS.get(text) or next((sign for pattern, sign in _MISREAD_UNITS if pattern.fullmatch(text)), None)


def write(value: float) -> str:
    """A number the way someone would type it"""
    return f"{value:.4g}" if value < 10_000 else f"{value:.0f}"


# --- Nutrients ---

# What labels call each nutrient, with longer names before shorter ones that they start with. The first few have no
# key and aren't kept: they're here so that what's behind them doesn't go to the nutrient before. Salt, EPA, and DHA
# go into other nutrients.
_NAMES: list[tuple[Optional[str], str]] = [
    (None, r"calories from(?: \w+)? fat|fat calories|calories (?:a|per) day|(?:in)?soluble fib\w+|sugar alcohols?"),
    (None, r"erythritol|xylitol|maltitol|sorbitol|allulose|chloride|boron|nickel|silicon|vanadium|inositol|fish oil"),
    # Less than half of this is choline
    (None, r"choline (?:bi|di)\w+|other (?:carb\w*|omega ?-? ?[369]\S*)"),
    # Its letters are in heavy type, which is often cut off at the left or run together
    ("energy", r"calories|c\w{0,4}[ao]ries|[al]{0,2}ories|energy|energie"),
    ("saturated_fat", r"(?:of which )?(?:saturated|saturates|sa[tli1]\.? ?fat)(?: ?fat)?|(?:acides gras )?satures"),
    ("trans_fat", r"\+? ?trans(?: ?fat)?"),
    ("polyunsaturated_fat", r"polyunsaturate[ds](?: fat)?"),
    ("monounsaturated_fat", r"monounsaturate[ds](?: fat)?"),
    ("omega_3", r"(?:total )?omega ?-? ?3s?(?: fatty acids?)?"),
    ("omega_6", r"(?:total )?omega ?-? ?6s?(?: fatty acids?)?"),
    ("ala", r"alpha-? ?linolenic acid|ala\b"),
    ("epa_dha", r"epa ?(?:\+|&|and|/) ?dha|dha ?(?:\+|&|and|/) ?epa"),
    ("epa", r"epa\b|eicosapentaenoic acid"),
    ("dha", r"dha\b|docosahexaenoic acid"),
    ("fat", r"total ?[fp]a[tl]|fat\b|lipides|matieres grasses"),
    ("cholesterol", r"cholest(?:erol)?\b"),
    ("sodium", r"sodium"),
    ("salt", r"salt\b|sel\b"),
    ("carbs", r"(?:total )?carb(?:ohydrates?|s)?\b|glucides"),
    ("fiber", r"(?:dietary )?fib(?:er|re)s?"),
    ("starch", r"starch"),
    # "Includes 5g added sugars" has the amount inside
    ("added_sugars", r"inc\w{0,6}\W.{0,16}?added \w{4,7}\b|added \w{4,7}\b"),
    ("sugars", r"(?:total |of which )?sugars?|sucres"),
    ("protein", r"proteins?|proteines"),
    ("thiamin", r"thiamine?|VIT_B1\b"),
    ("riboflavin", r"ribo ?flavin|VIT_B[2z]\b"),
    ("niacin", r"niacin(?:amide)?|VIT_B3\b"),
    ("pantothenic_acid", r"pantothenic acid|pantothenate|VIT_B5\b"),
    ("vitamin_b12", r"VIT_B[1ilr][2z]\b"),
    ("vitamin_b6", r"VIT_B[6gse]\b"),
    ("biotin", r"biotin|VIT_B7\b"),
    ("folate", r"folate|folic acid|VIT_B9\b"),
    ("choline", r"choline"),
    ("vitamin_a", r"VITa\b"),
    ("vitamin_c", r"VITc\b"),
    ("vitamin_d", r"VITd(?:[ -]?[23](?![.,]?\d| ?(?:m\w?g|iu|%)))?(?![a-z])"),
    ("vitamin_e", r"VITe\b"),
    ("vitamin_k", r"VITk(?:[ -]?[12](?![.,]?\d| ?(?:m\w?g|iu|%)))?(?![a-z])"),
    ("calcium", r"calcium"),
    ("iron", r"[il1]{0,2}ron\b"),
    ("potassium", r"potas(?:sium)?\b"),
    ("phosphorus", r"phosphorus"),
    ("iodine", r"iodine"),
    ("magnesium", r"magnesium"),
    ("zinc", r"zinc\b"),
    ("selenium", r"selenium"),
    ("copper", r"copper"),
    ("manganese", r"manganese"),
    ("chromium", r"chromium"),
    ("molybdenum", r"molybdenum"),
    ("caffeine", r"caffeine"),
]
# "Vitamin" is often misread at the start, where a label goes around a bottle, and the B as an 8
_VITAMIN = r"(?:vitamin ?|[a-z]{0,4}amin |vit[., ] ?)"
_ANY_NAME = re.compile("|".join(
    rf"(?P<n{i}>(?<![a-z])(?:{pattern.replace('_B', '[b8] ?-? ?').replace('VIT', _VITAMIN)}))"
    for i, (_, pattern) in enumerate(_NAMES)
))


class Name(NamedTuple):
    """Where a text says a nutrient's name"""
    key: Optional[str]
    start: int
    end: int


def names(text: str, start: int = 0) -> list[Name]:
    """The nutrients that a text names, from left to right. Ones the app doesn't know have no key."""
    return [
        Name(_NAMES[int(found.lastgroup[1:])][0], found.start(), found.end())
        for found in _ANY_NAME.finditer(text, start)
    ]
