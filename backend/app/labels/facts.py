"""Works out which amount on a label belongs to which nutrient, and what it was before it was misread."""
import re
from dataclasses import dataclass, field, replace
from itertools import zip_longest
from typing import NamedTuple, Optional

from ..nutrients import BY_KEY, GRAMS_PER_UNIT
from .rows import Place, Row
from .words import VALUE, ends, names, number, read, unit, write

KJ_PER_KCAL = 4.184
# The first of these that's there counts: "2252 kJ / 539 kcal"
_ENERGY_UNITS = ("kcal", "cal", None, "kj")

# What has to be on US labels after the calories, in this order
IN_THE_US = (
    "fat", "saturated_fat", "trans_fat", "cholesterol", "sodium", "carbs", "fiber", "sugars", "added_sugars", "protein",
    "vitamin_d", "calcium", "iron", "potassium",
)
# There can't be more of each than of what it's part of
_WHOLES = {
    "saturated_fat": "fat", "trans_fat": "fat", "polyunsaturated_fat": "fat", "monounsaturated_fat": "fat",
    "omega_3": "fat", "omega_6": "fat", "fiber": "carbs", "starch": "carbs", "sugars": "carbs",
    "added_sugars": "sugars",
}
# Labels don't have these with a decimal point
_WHOLE_NUMBERS = {"cholesterol", "sodium", "potassium", "calcium", "phosphorus", "magnesium"}
# Not nutrients of their own in the app: what they go into, and how much of that is in a gram
_PARTS = {"salt": ("sodium", 1000 / 2.5), "epa": ("epa_dha", 1000), "dha": ("epa_dha", 1000)}

# What the percentages were of in the US until 2020, and what they're of in Canada, where that's different
_BEFORE_2020 = {
    "fat": 65, "carbs": 300, "fiber": 25, "sodium": 2400, "vitamin_a": 1500, "vitamin_c": 60, "vitamin_d": 10,
    "vitamin_e": 20, "vitamin_k": 80, "thiamin": 1.5, "riboflavin": 1.7, "niacin": 20, "vitamin_b6": 2,
    "vitamin_b12": 6, "biotin": 300, "pantothenic_acid": 10, "calcium": 1000, "phosphorus": 1000, "magnesium": 400,
    "zinc": 15, "selenium": 70, "copper": 2, "manganese": 2, "chromium": 120, "molybdenum": 75, "potassium": 3500,
}
_IN_CANADA = {"fat": 75, "sugars": 100, "potassium": 3400}
# "Not a significant source of trans fat, added sugars, and vitamin D" means there's none to speak of
_NONE_OF = re.compile(r"\bn\w{0,2}t a \w+ \w{4,8} of ")
# One IU in the app's unit. For vitamin E it depends on the kind, and this is for the one in most supplements.
_PER_IU = {"vitamin_a": 0.3, "vitamin_d": 0.025, "vitamin_e": 0.45}


# --- Finding ---

@dataclass
class Found:
    """What a label says about a nutrient, in one place"""
    # None if the name can't be read
    key: Optional[str]
    row: Row
    start: int
    end: int
    number: Optional[str] = None
    unit: Optional[str] = None
    less: bool = False
    percent: Optional[float] = None
    # Whether the name is clear only from what's around it
    guessed: bool = False
    # Where the amount starts in the row, or where it is if that's on the next line
    amount: Optional[int] = None
    below: Optional[Place] = None

    @property
    def is_empty(self) -> bool:
        return self.number is None and self.percent is None

    @property
    def places(self) -> list[Place]:
        return [Place(self.row, self.start, self.end, self.amount), *([self.below] if self.below else [])]

    def take(self, row: Row, start: int, end: int) -> int:
        """Use the first amount and the first percentage in a part of a row, and return where what's left starts"""
        text, rest = row.text, start
        for value in VALUE.finditer(text, start, end):
            before = re.findall(r"[a-z]{3,}", text[start:value.start()])
            # In a sentence, or in the ingredients: "iron, contains 2% or less of"
            if len(before) > 5 or "contains" in before:
                break
            if value["unit"] == "%" and self.percent is None:
                # "<1%" doesn't say much. And no label says 1.042%, so that's 1,042%.
                digits = re.sub(r"[.,](?=\d{3}$)", "", value["number"])
                self.percent = None if value["less"] else number(digits)
                # If there's an amount, that's what matters, and as far as someone has to look
                needed = not self.number
            elif value["unit"] != "%" and self.is_empty:
                self.number, self.unit, self.less = value["number"], unit(value["unit"]), bool(value["less"])
                needed = True
            else:
                break
            rest = value.end()
            if needed and row is self.row:
                self.amount, self.end = ends(value)
            elif needed:
                self.below = Place(row, *ends(value))
        return rest


def find(rows: list[Row]) -> list[Found]:
    """Every nutrient that has an amount or a percentage, in the order of the label"""
    result = []

    def add_unnamed(row: Row, start: int, end: int) -> None:
        value = VALUE.search(row.text, start, end)
        if value and unit(value["unit"]) and re.search(r"[a-z]", row.text[start:value.start()]):
            found = Found(None, row, start, start, guessed=True)
            found.take(row, start, end)
            result.append(found)

    for index, row in enumerate(rows):
        if _NONE_OF.search(row.text):
            continue
        known = names(row.text)
        if not known:
            add_unnamed(row, 0, len(row.text))
        for name, after in zip_longest(known, known[1:]):
            found = Found(name.key, row, name.start, name.end)
            if name.key == "added_sugars":
                # "Includes 5g added sugars"
                found.take(row, name.start, name.end)
                found.amount, found.end = None, name.end
            end = after.start if after else len(row.text)
            rest = found.take(row, name.end, end)
            if found.is_empty and not after:
                _look_below(found, rows[index + 1:index + 8])
            if name.key and not found.is_empty:
                result.append(found)
            add_unnamed(row, rest, end)
    _guess_names(result)
    return [found for found in result if found.key]


def _look_below(found: Found, rows: list[Row]) -> None:
    """For a name at the end of a line, with the amount at the start of the next one"""
    if len(re.findall(r"[a-z]{3,}", found.row.text[found.end:])) > 2:
        return
    name, lines = found.row.pieces[found.row.piece_at(found.start)], 1
    for row in rows:
        if not row.pieces[0].is_below(name, lines):
            continue
        if not row.text.strip(" |"):
            # All of it was in parentheses
            lines += 1
            continue
        value = VALUE.match(row.text.lstrip(" |"))
        if value and (value["unit"] == "%" or unit(value["unit"])):
            other = names(row.text)
            found.take(row, 0, other[0].start if other else len(row.text))
        return


def _guess_names(found: list[Found]) -> None:
    """Name what can't be read from what's around it, and from its percentage"""
    taken = {item.key for item in found}
    for before, item, after in zip(found, found[1:], found[2:], strict=False):
        # On a US label, iron is what's between calcium and potassium
        if item.key is None and before.key in IN_THE_US and after.key in IN_THE_US:
            between = IN_THE_US[IN_THE_US.index(before.key) + 1:IN_THE_US.index(after.key)]
            if len(between) == 1 and between[0] not in taken:
                item.key = between[0]
    for item in found:
        # And it's the only one that 18 mg are 100% of
        if item.key is None and item.number and (item.percent or 0) >= 20:
            daily_value = number(item.number) / item.percent * 100
            same = [
                n.key for n in BY_KEY.values()
                if n.unit == item.unit and n.daily_value and abs(daily_value / n.daily_value - 1) < 0.03
            ]
            if len(same) == 1 and same[0] not in taken:
                item.key = same[0]


# --- Making sense of it ---

@dataclass
class Amount:
    """A nutrient's amount in the app's unit"""
    key: str
    value: float
    # The way someone would type it from the label, such as "4.5", "15%", or "1000 IU"
    text: str
    # Where it is on the label. That can be more than one line, such as for EPA and DHA.
    places: list[Place]
    # Whether it was easy to read, and goes with the rest of the label
    sure: bool = True
    # Whether something else on the label confirms it
    confirmed: bool = False
    # Why it's not the number on the label, if it isn't. The app says so next to it.
    why: Optional[str] = None
    # What else it may have been
    others: list[float] = field(default_factory=list)

    def has_to_be_below(self, most: float) -> bool:
        """Make sure there isn't too much, and say whether that worked out"""
        most *= 1.02
        if self.value <= most + 0.6:
            return True
        self.sure = False
        smaller = [value for value in self.others if value <= most]
        if smaller and not self.confirmed:
            self.value, self.text = smaller[0], write(smaller[0])
        return self.value <= most


class _Reading(NamedTuple):
    value: float
    unit: str
    # How unlikely it is. Above 0, it takes a mistake.
    doubt: float


def _readings(found: Found) -> list[_Reading]:
    """What an amount may have been before it was misread, the likeliest first"""
    digits, usual = found.number, BY_KEY[found.key].unit
    value = number(digits)
    result = [_Reading(value, found.unit or usual, 0 if found.unit else 1)]
    if not found.unit and usual == "g" and len(digits) > 1 and digits[-1] in "9806":
        # Labels always have the unit, so what looks like 89 is 8g
        result.append(_Reading(number(digits[:-1].rstrip(".,")), usual, 0.5 if digits[-1] == "9" else 0.8))
    if found.unit and found.unit != usual:
        # 85 g of magnesium is 85 mg. But some labels have sodium in grams, such as 0.1 g.
        result.append(_Reading(value, usual, -1 if found.unit == "g" and value >= 1 else 2))
    if digits.isdigit() and len(digits) > 1 and found.key not in _WHOLE_NUMBERS:
        # A point is easy to miss
        result += [_Reading(r.value / 10, r.unit, r.doubt + 3) for r in result[:]]
        result += [_Reading(r.value / 10, r.unit, r.doubt + 1) for r in result if r.doubt >= 3]
    return sorted(result, key=lambda reading: reading.doubt)


def _convert(reading: _Reading, key: str) -> Optional[float]:
    """An amount in the app's unit for a nutrient"""
    if reading.unit == "iu":
        return reading.value * _PER_IU[key] if key in _PER_IU else None
    return reading.value * GRAMS_PER_UNIT[reading.unit] / GRAMS_PER_UNIT[BY_KEY[key].unit]


def _fits(key: str, amount: float, percent: float, strict: bool = False) -> bool:
    """Whether an amount and a percentage can be about the same thing"""
    # Both are rounded: amounts to about two digits, and the percentages of vitamins to 5 or 10 from a certain point
    off = amount * 0.04 + (0.5 if amount >= 5 and amount == int(amount) else 0.25 if amount >= 1 else 0.06)
    coarse = BY_KEY[key].group in ("vitamins", "minerals") and key != "sodium"
    slack = max(2.5, percent * 0.1) if coarse and not strict else 1
    for daily_value in (BY_KEY[key].daily_value, *(() if strict else (_BEFORE_2020.get(key), _IN_CANADA.get(key)))):
        if not daily_value:
            continue
        low, high = (amount - off) / daily_value * 100 - slack, (amount + off) / daily_value * 100 + slack
        # Protein that the body can't use as well counts for less
        if (low <= percent or key == "protein") and percent <= high:
            return True
    return False


def agreement(rows: list[Row]) -> tuple[int, int]:
    """How many amounts have a percentage that goes with them, and how many percentages are in the wrong place"""
    fits = [
        _fits(found.key, value, found.percent) for found in find(rows)
        if found.number and found.percent is not None and not found.less and not found.guessed
        and found.key in BY_KEY and found.key != "energy" and BY_KEY[found.key].daily_value
        and (value := _convert(_readings(found)[0], found.key)) is not None
    ]
    alone = sum(re.fullmatch(r"[^a-z]*\d ?%[^a-z]*", row.text) is not None for row in rows)
    return sum(fits), len(fits) - sum(fits) + alone


def _amount(found: Found, old: bool, supplement: bool) -> Optional[Amount]:
    nutrient = BY_KEY[found.key]
    if found.number is None:
        daily_value = _BEFORE_2020.get(found.key) if old else None
        if not (daily_value or nutrient.daily_value):
            return None
        value = found.percent / 100 * (daily_value or nutrient.daily_value)
        text = write(value) if daily_value else f"{found.percent:g}%"
        # Labels of foods may leave out the amounts of vitamins and minerals, but not of anything else
        sure = nutrient.group in ("vitamins", "minerals") and not found.guessed and not supplement
        why = "old_percentage" if daily_value else None
        return Amount(found.key, value, text, found.places, sure, confirmed=sure, why=why)

    if nutrient.unit == "g" and found.unit in ("µg", "iu"):
        return None
    readings = [
        (reading, value) for reading in _readings(found) if (value := _convert(reading, found.key)) is not None
    ]
    if not readings:
        return None
    check = found.percent is not None and nutrient.daily_value is not None and not found.less

    def fits(reading: _Reading, value: float) -> bool:
        if reading.doubt >= 3:
            # With the point in another place, almost any amount would do next to 0%. And supplements don't round much.
            off = abs(value / nutrient.daily_value * 100 - found.percent)
            if found.percent <= 1 or supplement and off > 1 + found.percent * 0.02:
                return False
        return _fits(found.key, value, found.percent, strict=reading.doubt > 1)

    fitting = [item for item in readings if check and fits(*item)]
    reading, value = (fitting or readings)[0]
    if value * GRAMS_PER_UNIT[nutrient.unit] > 1000:
        # A batch number, or a telephone number
        return None
    text = write(reading.value) + " IU" if reading.unit == "iu" and found.key != "vitamin_e" else None
    why = "iu" if reading.unit == "iu" and not text else None
    # Where a vitamin or mineral has no percentage, something wasn't read. That's fine, unless it's a lot.
    much = not check and nutrient.group in ("vitamins", "minerals") and value > (nutrient.daily_value or value)
    if found.less:
        value, why = value / 2, "less_than"
    sure = bool(fitting) if check else reading.doubt <= 0 and not much
    return Amount(
        found.key, value, text or write(value), found.places, sure and not found.guessed, bool(fitting), why,
        others=[other for _, other in readings if other != value],
    )


def amounts(rows: list[Row], serving: Optional[float], supplement: bool) -> dict[str, Amount]:
    """Every nutrient on the label, with its amount in a serving. If that's known to weigh something, it helps."""
    text = "\n".join(row.text for row in rows)
    # Supplements still say this today
    old = "calories from" in text or "daily values are" in text and not supplement
    found = find(rows)
    result: dict[str, Amount] = {}
    ranks: dict[str, tuple[bool, ...]] = {}
    for item in found:
        if item.key in BY_KEY and item.key != "energy" and (amount := _amount(item, old, supplement)):
            rank = (amount.sure, amount.confirmed, not item.below)
            if item.key not in result or rank > ranks[item.key]:
                result[item.key], ranks[item.key] = amount, rank
    _add_parts(result, found)
    _add_omega_3(result, rows)
    _add_zeros(result, rows)

    right, wrong = agreement(rows) if supplement else (0, 0)
    if wrong > right / 3:
        # Nearly everything on a supplement has a percentage. Where many are in the wrong row, so are amounts.
        for amount in result.values():
            amount.sure = amount.sure and amount.confirmed

    for amount in result.values():
        if serving and BY_KEY[amount.key].unit == "g":
            amount.has_to_be_below(serving)
    for key, whole in _WHOLES.items():
        if key in result and whole in result and not result[key].has_to_be_below(result[whole].value):
            result[whole].sure = False
    if energy := _energy(rows, result):
        result["energy"] = energy
    return result


def _add_parts(result: dict[str, Amount], found: list[Found]) -> None:
    seen, sums = set(), {}
    for item in found:
        if item.key not in _PARTS or item.key in seen or not item.number or item.unit in (None, "iu"):
            continue
        whole, per_gram = _PARTS[item.key]
        if whole in result:
            continue
        seen.add(item.key)
        total = sums.setdefault(whole, Amount(whole, 0, "", []))
        total.why = "salt" if item.key == "salt" else "added_up" if total.places else "less_than" if item.less else None
        total.places += item.places
        total.value += number(item.number) * GRAMS_PER_UNIT[item.unit] * per_gram / (2 if item.less else 1)
        total.text = write(total.value)
    result.update(sums)


def _add_omega_3(result: dict[str, Amount], rows: list[Row]) -> None:
    """Work out which kind of omega-3 it is if there's only one, or the total of the kinds"""
    total, plants, fish = (result.get(key) for key in ("omega_3", "ala", "epa_dha"))
    if total and not plants and not fish:
        text = " ".join(read(piece.text) for row in rows for piece in row.pieces)
        if re.search(r"alpha-? ?linolenic|\bala\b", text) and not re.search(r"\b(?:epa|dha|fish)\b", text):
            result["ala"] = replace(total, key="ala")
    elif not total and (kinds := [kind for kind in (plants, fish) if kind]):
        value = (plants.value if plants else 0) + (fish.value / 1000 if fish else 0)
        places = [place for kind in kinds for place in kind.places]
        sure, why = all(kind.sure for kind in kinds), "added_up" if len(kinds) > 1 else kinds[0].why
        result["omega_3"] = Amount("omega_3", value, write(value), places, sure, why=why)


def _add_zeros(result: dict[str, Amount], rows: list[Row]) -> None:
    for index, row in enumerate(rows):
        if not (start := _NONE_OF.search(row.text)):
            continue
        for line in rows[index:index + 3]:
            if line is not row and re.search(r"%|daily|ingredients", line.text):
                break
            for name in names(line.text, start.end() if line is row else 0):
                if name.key in BY_KEY and name.key not in result:
                    place = Place(line, name.start, name.end)
                    result[name.key] = Amount(name.key, 0, "0", [place], why="insignificant")


def _energy(rows: list[Row], macros: dict[str, Amount]) -> Optional[Amount]:
    """The calories, checked against what the fat, carbohydrate, and protein come to"""
    if not (energy := _find_energy(rows)):
        return None
    if all(key in macros for key in ("fat", "carbs", "protein")):
        fat, carbs, protein = (macros[key].value for key in ("fat", "carbs", "protein"))
        most = 9 * fat + 4 * carbs + 4 * protein
        # Fiber has fewer calories than other carbohydrate, or none, depending on the kind
        least = most - 4 * min(macros["fiber"].value if "fiber" in macros else 0, carbs)
        off = max(least - energy.value, energy.value - most, 0)
        energy.confirmed, energy.sure = off <= max(10, energy.value * 0.1), off <= max(30, energy.value * 0.3)
    return energy


def _find_energy(rows: list[Row]) -> Optional[Amount]:
    words = []
    for row, next_row in zip_longest(rows, rows[1:]):
        known = names(row.text)
        for name, after in zip_longest(known, known[1:]):
            if name.key != "energy":
                continue
            word = Place(row, name.start, name.end)
            words.append(word)
            end = after.start if after else len(row.text)
            values = [(value, row) for value in VALUE.finditer(row.text, name.end, end)]
            if next_row and not after and not names(next_row.text):
                # The kcal can be under the kJ
                values += [(value, next_row) for value in VALUE.finditer(next_row.text) if value["unit"] == "kcal"]
            values = [item for item in values if item[0]["unit"] in _ENERGY_UNITS]
            if values:
                value, its_row = min(values, key=lambda item: _ENERGY_UNITS.index(item[0]["unit"]))
                energy, why = number(value["number"]), None
                if value["unit"] == "kj":
                    energy, why = round(energy / KJ_PER_KCAL), "kilojoules"
                first, last = ends(value)
                places = [word, Place(its_row, first, last)]
                if its_row is row:
                    places = [Place(row, name.start, last, first)]
                return Amount("energy", energy, write(energy), places, why=why)

    # The number is in much larger type, so it can be a little higher or lower than the word
    near = []
    for row in rows:
        for piece, (start, end) in zip(row.pieces, row.spans, strict=True):
            if not re.fullmatch(r"\d{1,4}", row.text[start:end]):
                continue
            for word in words:
                its_piece = word.row.pieces[word.row.piece_at(word.start)]
                height = its_piece.height
                down, right = (piece.y - its_piece.y) / height, (piece.left - its_piece.right) / height
                if -2 < down < 3 and -12 < right < 25:
                    near.append((abs(down) + max(right, 0) / 10, [word, Place(row, start, end)]))
    if not near:
        return None
    _, places = min(near, key=lambda item: item[0])
    calories = number(places[1].row.text[places[1].start:places[1].end])
    return Amount("energy", calories, write(calories), places)
