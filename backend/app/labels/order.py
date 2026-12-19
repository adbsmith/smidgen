"""Works out in which order someone reads the nutrients on a label, so the app can list them the same way."""
from collections.abc import Iterator, Sequence
from itertools import combinations, pairwise

from .facts import IN_THE_US, Amount

# How labels in the US have to list them. Others don't, but this also helps to tell columns from rows on those.
_MACROS = (
    "energy", "fat", "saturated_fat", "trans_fat", "polyunsaturated_fat", "monounsaturated_fat", "cholesterol",
    "sodium", "carbs", "fiber", "sugars", "added_sugars", "protein",
)
_VITAMINS = (
    "vitamin_a", "vitamin_c", "vitamin_d", "vitamin_e", "vitamin_k", "thiamin", "riboflavin", "niacin", "vitamin_b6",
    "folate", "vitamin_b12", "biotin", "pantothenic_acid", "choline", "calcium", "iron", "phosphorus", "iodine",
    "magnesium", "zinc", "selenium", "copper", "manganese", "chromium", "molybdenum", "potassium",
)
_ON_A_FOOD = tuple(dict.fromkeys((*_MACROS, "vitamin_d", "calcium", "iron", "potassium", *_VITAMINS)))
_ON_A_SUPPLEMENT = (*_MACROS, *_VITAMINS)

# What has to be on the label of a food, in its order
US_LABEL = ("energy", *IN_THE_US)
CANADIAN_LABEL = (
    "energy", "fat", "saturated_fat", "trans_fat", "carbs", "fiber", "sugars", "protein", "cholesterol", "sodium",
    "potassium", "calcium", "iron",
)
OTHER_LABEL = ("energy", "fat", "saturated_fat", "carbs", "sugars", "protein", "sodium")

# Between columns
_MOST_GAPS = 3


def in_order(amounts: list[Amount], supplement: bool) -> list[str]:
    """
    The nutrients the way someone reads them.

    That's from top to bottom. On a label with several columns, it's down each
    column, and then row by row again through what's below them.
    """
    usual = _ON_A_SUPPLEMENT if supplement else _ON_A_FOOD
    rows = sorted(amounts, key=lambda amount: (amount.places[0].row.number, amount.places[0].start))
    # They're first on any label, or in a box to the left of everything
    calories = [item for item in rows if item.key == "energy"]
    rows = [item for item in rows if item.key != "energy"]
    ways = [rows]
    for count in range(len(rows), 0, -1):
        # A row stays together
        if count == len(rows) or rows[count - 1].places[0].row is not rows[count].places[0].row:
            ways += [[*top, *rows[count:]] for top in _in_columns(rows[:count])]
    best = min(ways, key=lambda way: _mixed_up([item.key for item in way], usual))
    return [item.key for item in (*calories, *best)]


def merge(first: list[str], second: list[str], supplement: bool) -> list[str]:
    """One order from two looks at a label, as each may have missed something"""
    usual = _ON_A_SUPPLEMENT if supplement else _ON_A_FOOD
    better, other = sorted((first, second), key=lambda order: _mixed_up(order, usual))
    return _put_in(better, other, usual)


def fill_in(order: list[str], label: Sequence[str]) -> list[str]:
    """The order with what else a label like this has"""
    return _put_in(order, label, _ON_A_FOOD)


def _put_in(order: list[str], other: Sequence[str], usual: Sequence[str]) -> list[str]:
    """Put what's only in another order next to what it's next to there"""
    for index, key in enumerate(other):
        if key in order:
            continue
        before = [order.index(one) + 1 for one in other[:index] if one in order]
        start = before[-1] if before else 0
        after = [order.index(one) for one in other[index:] if one in order]
        end = min((at for at in after if at >= start), default=len(order))
        places = [[*order[:at], key, *order[at:]] for at in range(start, end + 1)]
        order = min(places, key=lambda order: _mixed_up(order, usual))
    return order


def _mixed_up(order: list[str], usual: Sequence[str]) -> int:
    """How many pairs of nutrients are the other way around"""
    places = [usual.index(key) for key in order if key in usual]
    return sum(after < before for index, before in enumerate(places) for after in places[index + 1:])


def _in_columns(items: list[Amount]) -> Iterator[list[Amount]]:
    """The ways to read them column by column"""
    pieces = [piece for item in items for piece in item.places[0].row.pieces]
    width = max(piece.right for piece in pieces) - min(piece.left for piece in pieces)
    lefts = {item.key: item.places[0].left for item in items}
    gaps = [(after - before, after) for before, after in pairwise(sorted(lefts.values()))]
    # Further apart than lines are indented
    wide = sorted((gap for gap in gaps if gap[0] > 0.15 * width), reverse=True)[:_MOST_GAPS]
    # What's next to each other can also be one column, such as "Vitamin A 10% • Vitamin C 15%"
    for count in range(len(wide), 0, -1):
        for edges in combinations([edge for _, edge in wide], count):
            yield sorted(items, key=lambda item: sum(lefts[item.key] >= edge for edge in edges))
