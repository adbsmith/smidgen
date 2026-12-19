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
from .rows import Piece, Row, read_rows, straighten
from .serving import Serving, find_per_100, find_serving
from .words import write

Line = tuple[str, list[float]]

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

    def add(self, other: "Label") -> None:
        """Fill this in, and correct it, with what was read on a second look"""
        for key, amount in other.amounts.items():
            mine = self.amounts.get(key)
            if mine is None:
                self.amounts[key] = amount
            elif abs(mine.value - amount.value) <= 0.03 * mine.value:
                mine.sure = mine.sure or amount.sure
                if "%" in mine.text:
                    mine.text, mine.value = amount.text, amount.value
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
    return Label(
        supplement=supplement, serving=serving, per_100=per_100,
        fiber_apart=bool(per_100 or re.search(r"\d ?kj\b", text) and "%" not in text),
        amounts=amounts(rows, 100 if per_100 else serving and serving.grams, supplement),
    )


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
    serving, measures, without_fiber = label.serving, [], None
    if unit := label.per_100:
        if serving and serving.weight:
            name = f"{serving.amount} {serving.unit}".removeprefix("1 serving")
            measures = [{"label": f"serving ({name})" if name else "serving", "weight": serving.weight}]
        serving = Serving("100", unit, 100, unit)
    carbs, fiber = label.amounts.get("carbs"), label.amounts.get("fiber")
    if label.fiber_apart and carbs and fiber and fiber.value:
        # The app counts it in
        without_fiber = carbs.text
        carbs = replace(carbs, text=write(carbs.value + fiber.value))
    return {
        "supplement": label.supplement,
        "serving": serving and {
            "amount": serving.amount, "unit": serving.unit, "weight": serving.weight,
            "weight_unit": serving.weight_unit, "sure": serving.sure, "where": serving.where,
        },
        "measures": measures,
        "nutrients": [
            {
                "key": key, "text": (carbs if key == "carbs" else amount).text, "sure": amount.sure,
                "without_fiber": without_fiber if key == "carbs" else None, "where": amount.where,
            } for key, amount in label.amounts.items()
        ],
    }
