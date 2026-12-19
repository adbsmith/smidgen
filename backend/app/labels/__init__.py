"""
Makes sense of the text on a Nutrition Facts or Supplement Facts label.

The iPhone app reads the letters on a photo. From those, this works out which
amount belongs to which nutrient, and catches most of what was misread. That
works because a label says many things twice: saturated fat that's 23% of the
Daily Value has to be 4.5 g, so it can't be the 45 g that was read.

It knows the labels of the US and Canada, and others that are in English or
French.
"""
import re
from dataclasses import dataclass, replace
from typing import Any, Optional

from .facts import Amount, agreement, amounts
from .order import CANADIAN_LABEL, OTHER_LABEL, US_LABEL, fill_in, in_order, merge
from .rows import Piece, Row, read_rows, straighten
from .serving import Serving, find_per_100, find_serving
from .words import write

Line = tuple[str, list[float]]

# Canada has it next to English
_FRENCH = re.compile(r"valeur|nutritive|lipides|glucides|teneur")

# How much the rows may still lean after straightening them, the likeliest first
_LEANS = sorted((step / 125 for step in range(-16, 17)), key=abs)


@dataclass
class Label:
    supplement: bool
    serving: Optional[Serving]
    # What the amounts are for, if it isn't a serving: 100 "g" or "ml"
    per_100: Optional[str]
    # Whether fiber isn't in the carbohydrate, as everywhere but in North America
    fiber_apart: bool
    amounts: dict[str, Amount]
    # The nutrients from top to bottom
    order: list[str]
    # What a label like this has to have
    usual: tuple[str, ...]

    def add(self, other: "Label") -> None:
        """Fill this in, and correct it, with what was read on a second look"""
        for key, amount in other.amounts.items():
            mine = self.amounts.get(key)
            if mine is None:
                self.amounts[key] = amount
            elif abs(mine.value - amount.value) <= 0.03 * mine.value:
                mine.sure = mine.sure or amount.sure
                if "%" in mine.text:
                    mine.text, mine.value, mine.why = amount.text, amount.value, amount.why
            elif (amount.confirmed, amount.sure) > (mine.confirmed, mine.sure):
                self.amounts[key] = amount
            elif not mine.confirmed and amount.sure:
                mine.sure = False

        mine, theirs = self.serving, other.serving
        if theirs and (mine is None or theirs.completeness > mine.completeness):
            self.serving = theirs
        elif mine and theirs and theirs.completeness == mine.completeness:
            mine.sure = (mine.amount, mine.unit, mine.weight) == (theirs.amount, theirs.unit, theirs.weight)
        self.supplement = self.supplement or other.supplement
        self.per_100 = self.per_100 or other.per_100
        self.order = merge(self.order, other.order, self.supplement)
        # US labels have the most, which is also what it looks like if nothing says where it's from
        self.usual = min(self.usual, other.usual, key=len)


def read_label(looks: list[list[Line]]) -> dict[str, Any]:
    """
    What a label says.

    Each look is all the text that was read on it, with x and y of the four
    corners of each line. A second look often sees what the first one missed.
    """
    first, *more = [_make_out(look) for look in looks]
    for other in more:
        first.add(other)
    return _describe(first)


def _make_out(lines: list[Line]) -> Label:
    rows = _straight_rows([piece for text, corners in lines if (piece := Piece.between(text, corners))])
    text = "\n".join(row.text for row in rows)
    serving, per_100 = find_serving(rows), find_per_100(rows)
    supplement = bool(re.search(r"supplement\w* fa\w+", text))
    american = not per_100 and ("%" in text or not re.search(r"\d ?kj\b", text))
    found = amounts(rows, 100 if per_100 else serving and serving.grams, supplement)
    return Label(
        supplement=supplement, serving=serving, per_100=per_100, fiber_apart=not american,
        amounts=found, order=in_order(list(found.values()), supplement),
        usual=() if supplement else _usual(text, american),
    )


def _usual(text: str, american: bool) -> tuple[str, ...]:
    """What has to be on the label of a food like this"""
    if not american:
        return OTHER_LABEL
    return CANADIAN_LABEL if _FRENCH.search(text) else US_LABEL


def _straight_rows(pieces: list[Piece]) -> list[Row]:
    """The rows in which the most amounts have a percentage that goes with them"""
    if not pieces:
        return []
    straighten(pieces)
    scores = {}
    for lean in _LEANS:
        right, wrong = agreement(read_rows(pieces, lean))
        scores[lean] = right - wrong
        if not wrong:
            break
    return read_rows(pieces, max(scores, key=scores.get))


def _describe(label: Label) -> dict[str, Any]:
    serving, measures = label.serving, []
    if unit := label.per_100:
        if serving and serving.weight:
            name = f"{serving.amount} {serving.unit}".removeprefix("1 serving")
            measures = [{"label": f"serving ({name})" if name else "serving", "weight": serving.weight}]
        serving = Serving("100", unit, 100, unit)
    # "Not a significant source of" is the last thing a label says
    zeros = [key for key in label.order if label.amounts[key].why == "insignificant"]
    listed = [key for key in label.order if key not in zeros]
    found = {key: label.amounts[key] for key in (*listed, *zeros)}
    carbs, fiber = found.get("carbs"), found.get("fiber")
    if label.fiber_apart and carbs and fiber and fiber.value:
        # The app counts it in
        found["carbs"] = replace(carbs, text=write(carbs.value + fiber.value), why="with_fiber")
    where = {key: [place.where for place in amount.places] for key, amount in found.items()}
    _even_out([line for lines in where.values() for line in lines])
    _even_out(serving.where if serving else [])
    return {
        "supplement": label.supplement,
        "serving": serving and {
            "amount": serving.amount, "unit": serving.unit, "weight": serving.weight,
            "weight_unit": serving.weight_unit, "sure": serving.sure, "where": serving.where,
        },
        "measures": measures,
        # From top to bottom
        "nutrients": [
            {"key": key, "text": amount.text, "sure": amount.sure, "why": amount.why, "where": where[key]}
            for key, amount in found.items()
        ],
        # The same, with what should be on it as well, but wasn't found
        "order": [*fill_in(listed, [key for key in label.usual if key not in zeros]), *zeros] if found else [],
    }


def _even_out(lines: list[list[list[float]]]) -> None:
    """Make letters that are about the same size exactly the same, so that they also are in the app"""
    parts = [part for line in lines for part in line]
    usual = sorted(height for *_, height in parts)[len(parts) // 2] if parts else 0
    for part in parts:
        if 0.7 * usual < part[-1] < 1.2 * usual:
            part[-1] = usual
