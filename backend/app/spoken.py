"""
Takes apart what someone says or types about a meal, such as "two eggs, toast with butter, and a large coffee".

An iPhone with Apple Intelligence does that itself, and understands more. This is for everything else: other
phones, browsers, and an iPhone whose answer doesn't come.
"""
import re
from collections.abc import Callable
from typing import Optional

from .models import MEALS
from .schemas import SeenFood
from .units import canonical

_NUMBERS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "couple": 2, "few": 3, "dozen": 12,
    "half": 0.5, "quarter": 0.25,
}
_FRACTIONS = {"½": ".5", "¼": ".25", "¾": ".75", "⅓": ".33", "⅔": ".67", "⅛": ".125"}

# What food comes in, with the word for it that "meals.py" looks for in a food's units
_UNITS = {
    "slice": "slice", "piece": "piece", "pc": "piece", "glass": "glass", "mug": "cup", "can": "can", "bottle": "bottle",
    "bowl": "bowl", "plate": "plate", "serving": "serving", "order": "serving", "portion": "serving",
    "helping": "serving", "side": "serving", "handful": "handful", "scoop": "scoop", "shot": "shot", "strip": "strip",
    "bag": "bag", "packet": "packet", "pack": "package", "package": "package", "box": "box", "stick": "stick",
    "pat": "pat", "bar": "bar", "ear": "ear", "wedge": "wedge", "fillet": "fillet", "patty": "patty",
    "container": "container",
}
# "Glass noodles" and "bar food" aren't measured in glasses and bars
_NEEDS_OF = {"glass", "bar", "stick", "can", "ear", "side", "order", "pat", "shot", "plate", "box", "l", "g", "c"}

_ANY_NUMBER = "|".join(_NUMBERS)
_ANY_UNIT = "|".join([*_UNITS, "cup", "pint", "pound", "ounce", "tablespoon", "teaspoon"])
_ANY_MEAL = r"breakfast|brunch|lunch|dinner|supper|dessert|snacks?"


def _either(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(patterns), re.I)


# --- When it was ---

_WHEN = _either(
    # "For lunch", but not "for breakfast tacos"
    rf"\b(?:for|at|as|my|on)\s+(?:my\s+|an?\s+|late\s+|early\s+)*({_ANY_MEAL})\b(?!\s+(?:burrito|sandwich|taco|bar|bowl))",
    rf"^\W*(?:my\s+)?({_ANY_MEAL})\s*(?:was\b|is\b|[:,-])",
)
_YESTERDAY = _either(r"\byesterday\b", r"\blast (?:night|evening)\b")
_LATE = _either(r"\b(?:last|yesterday) (?:night|evening)\b", r"\btonight\b", r"\bthis evening\b")
_EARLY = _either(r"\b(?:this|yesterday) morning\b")


def when(text: str) -> tuple[Optional[str], bool]:
    """Which meal it was, if someone said so, and whether that was yesterday."""
    found = _WHEN.search(text)
    said = next(filter(None, found.groups()), "").lower() if found else ""
    meal = {"supper": "dinner", "snack": "snacks"}.get(said, said)
    if meal not in MEALS:
        meal = "dinner" if _LATE.search(text) else "breakfast" if _EARLY.search(text) else None
    return meal, bool(_YESTERDAY.search(text))


# --- What it was ---

# What isn't about the food itself: "I just had … this morning, please"
_AROUND = _either(
    r"\b(?:i|we)(?:'d|\s+would)\s+like\b(?:\s+to\b)?",
    r"\b(?:and\s+)?(?:i|we)(?:'ve|\s+have)?(?:\s+(?:just|also|only|then))*"
    r"\s+(?:had|have|ate|drank|eaten|got|ordered|grabbed|finished|want|wanted)\b(?:\s+(?:myself|to)\b)?",
    r"\b(?:can|could) you\b",
    r"\b(?:just|please|thanks|thank you|today|tonight|earlier|now|um+|uh+|okay|ok)\b",
    r"\b(?:this|in the|yesterday) (?:morning|afternoon|evening|night)\b",
    r"\blast (?:night|evening)\b", r"\byesterday\b",
    r"^\W*(?:log|add|put|track|record|had|ate|drank|it was|there was|there were)\b",
    r"\b(?:to|in) (?:my|the) (?:diary|log)\b",
)
_BETWEEN = re.compile(
    r"((?:\s*(?:[,;\n]|\.(?=\s|$)|\s[+&]\s"
    r"|\b(?:and|plus|with|then|on|alongside|along with|as well as|followed by)\b)\s*)+)", re.I,
)
_WITHOUT = re.compile(r"\s*,?\s*\b(?:without|no|minus|hold the)\b.*$", re.I)
# How something is cooked or served, which says nothing about what it is
_MANNER = re.compile(r"(?:cooked )?(?:medium(?:[ -](?:rare|well))?|rare|well[ -]done|black|crispy|on ice|to go)", re.I)
_FILLER = re.compile(
    r"^(?:(?:about|around|roughly|maybe|like|only|some|the|my|of|also|another|other|side|a side|side order|a little"
    r"|a bit|little bit|lots|a lot|\d+[ -]?inch)\b(?:\s+of\b)?\s*)+", re.I,
)
_ONE_OF = r"(?:\s+of)?(?:\s+(?:an?|the|my)\b)?"
# Each with the number it stands for, unless that's in the text itself
_AMOUNTS = [(re.compile(pattern, re.I), number) for pattern, number in (
    # Not 7up, 2% milk, or a 6-inch sub
    (r"^(?:an?\s+)?(\d*\.?\d+)(?!\d|\.\d|\s*%|-?up\b|[\s-]*(?:inch|calorie|layer|grain|bean)\b)", None),
    (r"^(?:an?\s+)?half\s+(?:of\s+)?(?:an?\s+)?dozen\b(?:\s+of\b)?", 6),
    (rf"^(?:an?\s+)?half\b(?!\s+and\b){_ONE_OF}", 0.5),
    (rf"^three[\s-]quarters\b{_ONE_OF}", 0.75),
    (rf"^(?:an?\s+|one\s+)?quarter\b(?!\s+pound){_ONE_OF}", 0.25),
    (r"^an?\s+(couple|few|dozen)\b(?:\s+of\b)?", None),
    (rf"^({_ANY_NUMBER})\b(?!\s+and\b)", None),
)]
_UNIT = re.compile(
    r"^[\s-]*(?:(extra[ -]large|large|medium|small|big|huge|little|tiny|regular)\s+)?"
    r"((?:fluid |fl\.? )?[a-z]+)\b\.?(\s+of\b)?\s*(.*)$", re.I | re.S,
)
_QUOTES_AND_STOPS = " \t\n.,;:!?-\"“”"


def take_apart(text: str, is_food: Callable[[str], bool]) -> list[SeenFood]:
    """
    The foods in a sentence, each with its amount.

    "And" and "with" are between foods in "eggs and toast", but not in "mac and cheese". `is_food` tells
    whether a name with such a word in it is a food of its own.
    """
    text = _WHEN.sub(" ", _with_numbers(text.replace("’", "'")))
    # Twice, because "please log" starts with "log" only after the first time
    text = _AROUND.sub(" ", _AROUND.sub(" ", text))
    text = re.sub(r"\bchips and (?=salsa|guac|queso)", "tortilla chips and ", text, flags=re.I)
    parts = _BETWEEN.split(text)
    foods, between = parts[::2], parts[1::2]
    found = []
    at = 0
    while at < len(foods):
        # As much of it as is one food: "bacon, egg and cheese" before "bacon"
        for last in range(min(at + 3, len(foods) - 1), at - 1, -1):
            food = _one("".join(parts[2 * at:2 * last + 1]))
            ends = any("." in mark for mark in between[at:last])
            if last == at or (food and not ends and is_food(food.name)):
                break
        found += [food] if food else []
        at = last + 1
    return found


def _with_numbers(text: str) -> str:
    """The same text with "1 1/2", "1½", and "one and a half" as 1.5"""
    text = re.sub(rf"(?:(\d+)\s*)?([{''.join(_FRACTIONS)}])", lambda m: (m[1] or "0") + _FRACTIONS[m[2]], text)
    text = re.sub(
        r"(?:(\d+)\s+)?\b(\d+)\s*/\s*([1-9]\d*)\b", lambda m: f"{int(m[1] or 0) + int(m[2]) / int(m[3]):.3g}", text
    )

    def and_a_half(found: re.Match[str]) -> str:
        number, unit, part = found.groups()
        return f"{float(_NUMBERS.get(number.lower()) or number) + _NUMBERS[part.lower()]:g}{unit or ''}"

    # Also "a cup and a half of rice"
    text = re.sub(
        rf"\b(\d+|{_ANY_NUMBER})(\s+(?:{_ANY_UNIT}))?\s+and\s+(?:an?\s+)?(half|quarter)\b", and_a_half, text, flags=re.I
    )
    # "Eight-ounce"
    return re.sub(rf"\b({_ANY_NUMBER})-(?=[a-z])", r"\1 ", text, flags=re.I)


def _one(text: str) -> Optional[SeenFood]:
    """One food with its amount, such as "two slices of pizza", or nothing if there's no food in it"""
    name = _FILLER.sub("", _WITHOUT.sub("", text).strip(_QUOTES_AND_STOPS))
    amount, counted, joined = 1.0, False, False
    for pattern, number in _AMOUNTS:
        if found := pattern.match(name):
            said = found[1].lower() if found.groups() else ""
            amount = number or _NUMBERS.get(said) or float(said)
            counted, name = True, name[found.end():]
            # "150g", where the g can only be grams
            joined = name[:1].isalpha()
            break
    if counted and (dozen := re.match(r"^\s+dozen\b(?:\s+of\b)?", name, re.I)):
        amount, name = amount * 12, name[dozen.end():]
    unit, name = _unit(_FILLER.sub("", name.strip()), counted, joined)
    name = " ".join(_FILLER.sub("", name).split()).strip(_QUOTES_AND_STOPS)
    if not re.search(r"[^\W\d_]{2}", name) or _MANNER.fullmatch(name) or not 0 < amount <= 1000:
        return None
    return SeenFood(name=name[:100], amount=amount, unit=unit)


def _unit(text: str, counted: bool, joined: bool) -> tuple[str, str]:
    """What a food is counted in, if that comes first, and the rest"""
    found = _UNIT.match(text)
    if not found or not found[4]:
        return "", text
    size, word, of, rest = found.groups()
    word = word.lower()
    one = next((one for one in (word, word.removesuffix("s"), word.removesuffix("es")) if one in _UNITS), word)
    unit = _UNITS.get(one) or canonical(word)
    if not unit or not (of or joined or (counted and one not in _NEEDS_OF)):
        return "", text
    # "A large glass of milk" is a large milk
    matters = (size or "").lower().replace("-", " ") in ("extra large", "large", "medium", "small")
    return unit, f"{size} {rest}" if matters else rest
