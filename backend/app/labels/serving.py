"""Finds the serving size on a label, and what the amounts are for."""
import re
from dataclasses import dataclass, field
from typing import Optional

from ..units import GRAMS, MILLILITERS, canonical
from .rows import Piece, Place, Row, line
from .words import fix, names, number, read

# The second is for a label that's cut off at the left
_NAMES = [re.compile(pattern) for pattern in (
    r"\bs\w{2,7}[.,]? ?s[il1]?z\w*|^per (?!serv|cont|\d+ ?serv|100 ?(?:g|ml)\b)", r"^\w{0,6} ?s[il1]?ze\b",
)]
# What comes after it
_END = re.compile(r"amount|servings|calories|daily|per serving|[\d.]+ ?%")
_WEIGHT = re.compile(r"(\d[\d.,]*) ?(g|ml|mi|fl\.? ?[o0c]z|[o0c]z)\b\.?")
_COUNT = re.compile(
    r"(?:about |approx\w*\.? )?(?P<amount>\d+ \d/\d|\d/\d|\d+(?:\.\d+)?|one|two|three|half)(?![\d/]) ?(?P<unit>\D.*)"
)
_COUNT_WORDS = {"one": "1", "two": "2", "three": "3", "half": "1/2"}
_HAS_COUNT = re.compile(rf"\d|\b(?:{'|'.join(_COUNT_WORDS)})\b")
# What's counted most often
_UNITS = frozenset("""
    tablet tablets capsule capsules softgel softgels caplet caplets gummy gummies packet packets lozenge lozenges scoop
    scoops container bottle cookie cookies cracker crackers piece pieces slice slices
""".split())
# Some supplements don't name a serving
_EACH = re.compile(r"\b(?:each|amount per) (tablet|capsule|softgel|caplet|gummy|packet|lozenge|scoop)\b")
# The columns of a label from outside of North America
_PER_100 = re.compile(r"(?:per|pour|/) ?100 ?(g|ml)\b|^100 ?(g|ml)$")
_PER_SERVING = re.compile(r"\b(?:per|pour|par) (?!100)(?!package|container)\w")


@dataclass
class Serving:
    """ "2/3 cup (55g)" is 2/3, "cup", 55, and "g" """
    amount: str
    unit: str
    weight: Optional[float] = None
    weight_unit: Optional[str] = None
    # Each line of it on the photo
    where: list[list[list[float]]] = field(default_factory=list)
    sure: bool = True

    @property
    def grams(self) -> Optional[float]:
        return self.weight if self.weight_unit == "g" else None

    @property
    def completeness(self) -> int:
        return 2 * bool(self.weight) + (self.unit != "serving")


def find_serving(rows: list[Row]) -> Optional[Serving]:
    pieces = [(piece, read(piece.text)) for row in rows for piece in row.pieces]
    for pattern in _NAMES:
        for piece, text in pieces:
            if (name := pattern.search(text)) and (serving := _read_size(piece, text[name.end():], pieces)):
                return serving
    for row in rows:
        if each := _EACH.search(row.text):
            return Serving("1", each[1], where=[Place(row, *each.span()).where])
    return None


def _read_size(name: Piece, text: str, pieces: list[tuple[Piece, str]]) -> Optional[Serving]:
    """The size after its name, or else in the same row or on the next two lines"""
    beside = sorted((
        (other.left, other, more) for other, more in pieces
        if other.left > name.right and abs(other.y - name.y) < 1.2 * max(other.height, name.height)
    ), key=lambda item: item[0])
    below = [(other.left, other, more) for other, more in pieces if other.is_below(name, 2)]
    size, same_line, next_lines = _END.split(text)[0].strip(" :.,"), [], []
    for _, other, more in beside[:4] + below:
        if _WEIGHT.search(size):
            break
        more = _END.split(more)[0].strip(" :.,")
        # There may be something else in the same row
        if more and not names(more) and (not _HAS_COUNT.search(size) or "(" in more and _WEIGHT.search(more)):
            size = f"{size} {more}".strip()
            (same_line if other.left > name.right else next_lines).append(other)
    if serving := take_apart(size):
        beside = [(same_line[0].start, same_line[-1].end, same_line[0].height)] if same_line else []
        serving.where = [
            line((name.start, name.end, name.height), *beside),
            *(line((piece.start, piece.end, piece.height)) for piece in next_lines),
        ]
    return serving


def take_apart(text: str) -> Optional[Serving]:
    """The parts of a serving size"""
    # The same in another language
    text = re.sub(r"^/[^\d]*|\s*/\s*(?:pour|por|para)\b.*$", "", text)
    text = re.sub(r"\b(?:[li][bo]?sp|tosp)\b", "tbsp", text)
    # "(50g)", with the g or the 0 misread
    text = re.sub(r"(?<=\(\d)ug(?=\))", "0g", re.sub(r"(?<=\(\d\d)9(?=\))", "g", text))

    serving = Serving("1", "serving")
    weights = {found[2][0]: number(found[1].rstrip(".,")) for found in reversed(list(_WEIGHT.finditer(text)))}
    for sign, factor, unit in (
        ("g", 1, "g"), ("m", 1, "ml"), ("f", MILLILITERS["fl oz"], "ml"), *((oz, GRAMS["oz"], "g") for oz in "o0c"),
    ):
        if weights.get(sign):
            serving.weight, serving.weight_unit = round(weights[sign] * factor, 0 if factor != 1 else 2), unit
            break

    for part in re.split(r"[()]", _WEIGHT.sub(" ", text)):
        count = _COUNT.match(part.strip(" /,.;:-"))
        # "1 gummy for children 2 and 3 years of age; 2 gummies for children 4 and up"
        unit = re.split(r"\s*/\s*\d|for\b|;", count["unit"])[0].strip(" /,.;:-*") if count else ""
        unit = re.sub(r"[a-z]{4,}", lambda found: fix(found[0], _UNITS), unit)
        if re.search(r"[a-z]{2}", unit) and canonical(unit) not in GRAMS:
            serving.amount = _COUNT_WORDS.get(count["amount"], count["amount"])
            serving.unit = unit[:60]
            return serving
    return serving if serving.weight else None


def find_per_100(rows: list[Row]) -> Optional[str]:
    """Whether the first amounts are for 100 g or 100 ml, as on most labels outside of North America, and which"""
    for row in rows:
        for piece in row.pieces:
            if found := _PER_100.search(read(piece.text)):
                servings = [
                    other.left for nearby in rows for other in nearby.pieces
                    if abs(other.y - piece.y) < 4 * piece.height and _PER_SERVING.search(read(other.text))
                ]
                return found[1] or found[2] if piece.left <= min(servings, default=piece.left) else None
    return None
