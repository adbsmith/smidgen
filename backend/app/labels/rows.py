"""
Puts the text on a photo back into rows.

A phone reads text in pieces, and says where the corners of each one are. A
gap ends a piece, so "Total Fat 8g" and the "10%" at the other end of the same
row come separately, and on a photo that's a little tilted, the 10% may be
closer to the row above.
"""
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import NamedTuple, Optional

from .words import VALUE, names, read


@dataclass(eq=False)
class Piece:
    """Some text, with where it is on the photo"""
    text: str
    # Where it starts and ends, halfway up the letters
    start: tuple[float, float]
    end: tuple[float, float]
    height: float
    # The same for a label that's flat and straight
    left: float = 0
    right: float = 0
    level: float = 0
    # The level, with a correction for what still isn't straight
    y: float = 0

    @classmethod
    def between(cls, text: str, corners: list[float]) -> Optional["Piece"]:
        """From x and y of the top left, top right, bottom right, and bottom left corner"""
        (x1, y1), (x2, y2), (x3, y3), (x4, y4) = zip(corners[::2], corners[1::2], strict=True)
        start, end = ((x1 + x4) / 2, (y1 + y4) / 2), ((x2 + x3) / 2, (y2 + y3) / 2)
        height = (math.dist((x1, y1), (x4, y4)) + math.dist((x2, y2), (x3, y3))) / 2
        return cls(text, start, end, height) if text.strip() and height >= 1 and start != end else None

    def turn_to(self, angle: float) -> None:
        """Turn it to an angle, as far as it doesn't know better itself"""
        length, (x1, y1), (x2, y2) = math.dist(self.start, self.end), self.start, self.end
        off = math.remainder(math.atan2(y2 - y1, x2 - x1) - angle, math.tau)
        # A phone isn't that good at it. Corners are a little off, which matters less the longer a piece is.
        angle += off / (1 + (20 * self.height / length) ** 2)
        middle, half = ((x1 + x2) / 2, (y1 + y2) / 2), (length / 2 * math.cos(angle), length / 2 * math.sin(angle))
        self.start, self.end = (
            (middle[0] + side * half[0], middle[1] + side * half[1]) for side in (-1, 1)
        )

    def is_below(self, other: "Piece", lines: int = 1) -> bool:
        """Whether this is in the same column as another piece, and no more than some lines further down"""
        line = 1.9 * max(self.height, other.height)
        both = min(self.right, other.right) - max(self.left, other.left)
        narrower = min(self.right - self.left, other.right - other.left)
        return 0.2 * line < self.y - other.y < (lines + 0.3) * line and both > 0.3 * narrower

    def is_right_after(self, other: "Piece") -> bool:
        """Whether this goes on where another piece ends, with no more than a space between them"""
        height = max(self.height, other.height)
        return abs(self.y - other.y) < 0.8 * height and abs(self.left - other.right) < height


@dataclass
class Row:
    """The text of a row, with | where there's a gap"""
    # How many there are above it
    number: int = 0
    pieces: list[Piece] = field(default_factory=list)
    text: str = ""
    # Where each piece is in the text
    spans: list[tuple[int, int]] = field(default_factory=list)
    # All that each piece says, with what was left out of the text
    wholes: list[str] = field(default_factory=list)

    def add(self, piece: Piece, text: str, whole: str) -> None:
        if re.search(r"\d\.$", self.text) and re.match(r"\.?\d", text):
            # "7." and ".5 mg" are one number, and there's no gap
            text = text.lstrip(".")
        elif self.pieces:
            self.text += " | "
        self.pieces.append(piece)
        self.spans.append((len(self.text), len(self.text) + len(text)))
        self.wholes.append(whole)
        self.text += text

    def piece_at(self, position: int) -> int:
        return next((i for i, (_, end) in enumerate(self.spans) if position <= end), len(self.spans) - 1)

    def share(self, position: int) -> float:
        """How far along its piece something in the text is, from 0 to 1"""
        index = self.piece_at(position)
        (begin, after), whole = self.spans[index], self.wholes[index]
        before, rest = self.text[begin:position], self.text[max(position, begin):after]
        # With what was left out, it's after the same words, and before the same word
        at = 0
        for word in before.split():
            at = whole.find(word, at) + len(word)
            if at < len(word):
                return len(before) / (after - begin)
        if rest.strip() and (not before or before[-1] == " "):
            at = max(whole.find(rest.split()[0], at), at)
        # Letters aren't equally wide, so this is a little off in the middle of a long line
        return at / max(len(whole), 1)


Point = tuple[float, float]


class Place(NamedTuple):
    """A part of a row, such as from the name of a nutrient to the end of its amount"""
    row: Row
    start: int
    end: int
    # Where the amount starts
    amount: Optional[int] = None

    @property
    def left(self) -> float:
        """How far to the right it starts on a straight label"""
        piece = self.row.pieces[self.row.piece_at(self.start)]
        return piece.left + self.row.share(self.start) * (piece.right - piece.left)

    @property
    def where(self) -> list[list[float]]:
        """Where it is on the photo, for the app"""
        name = self.row.pieces[self.row.piece_at(self.start)]
        start, end = self._point(self.start), self._point(self.end)
        if self.amount is None:
            return line((start, end, name.height))
        amount, middle = self.row.pieces[self.row.piece_at(self.amount)], self._point(self.amount)
        if amount is name:
            # That's a little off, so begin a little earlier
            share = min(0.6 * name.height / max(math.dist(start, middle), 1), 1)
            earlier = tuple(a + share * (b - a) for a, b in zip(middle, start, strict=True))
            return line((start, middle, name.height), (earlier, end, name.height))
        return line((start, name.end, name.height), (middle, end, amount.height))

    def _point(self, position: int) -> Point:
        piece, share = self.row.pieces[self.row.piece_at(position)], self.row.share(position)
        return tuple(a + share * (b - a) for a, b in zip(piece.start, piece.end, strict=True))


def line(*parts: tuple[Point, Point, float]) -> list[list[float]]:
    """
    A line of a label for the app: where it starts and ends on the photo, and how high its letters are.

    That's once for the name, and once for the amount if it's known where that is.
    """
    return [[round(value, 1) for value in (*start, *end, height)] for start, end, height in parts]


# What a supplement puts in parentheses: which form of a vitamin it has, or the same amount in another unit
_ASIDE = re.compile(r"\((?:[^()]|\([^()]*\))*(?:\)|$)")
# But these belong to the label itself: "(17% DV)", "(incl. 2g added sugars, 4% DV)", "omega-3 (EPA + DHA) 250 mg"
_NOT_ASIDE = re.compile(r"%|added|epa ?(?:\+|&|and|/) ?dha")


def _without_aside(found: re.Match[str]) -> str:
    return found[0].strip("()") if _NOT_ASIDE.search(found[0]) and " as " not in found[0][:12] else " "


def _unwrap(text: str) -> str:
    """The start of a row, where a name in parentheses is all there is, because the one before it wasn't read"""
    if text.startswith("(") and (known := names(text)) and known[0].start == 1:
        # In "(sodium selenate) 55 mcg", it's about the other half
        if known[0].key not in ("sodium", "potassium"):
            inside, _, after = text[1:].partition(")")
            return text[1:] if "(" in inside else f"{inside} {after}"
    return text


def _goes_on(text: str) -> bool:
    """Whether a line can be the rest of an aside, such as "beta-carotene) 900 mcg", and not a nutrient of its own"""
    inside, closed, _ = text.partition(")")
    starts_with_name = any(name.start == 0 for name in names(inside))
    return "(" not in inside and not (starts_with_name and (VALUE.search(inside) or not closed and "," not in inside))


def read_rows(pieces: list[Piece], lean: float = 0) -> list[Row]:
    """The rows of a label, from top to bottom, without what's in parentheses"""
    rows, unclosed = [], []
    for joined in _join(pieces, lean):
        row = Row(len(rows))
        for piece in joined:
            whole = read(piece.text)
            text = whole if row.pieces else _unwrap(whole)
            inside, closed, after = text.partition(")")
            if any(piece.is_below(other) for other in unclosed) and _goes_on(text):
                if closed or not VALUE.match(text):
                    text = after
                if not closed:
                    unclosed.append(piece)
            if closed and "(" not in inside:
                unclosed = [other for other in unclosed if not (piece.is_below(other) or piece.is_right_after(other))]
            if text.rfind("(") > text.rfind(")") and "%" not in text[text.rfind("("):]:
                unclosed.append(piece)
            row.add(piece, _ASIDE.sub(_without_aside, text), whole)
        rows.append(row)
    return rows


def _join(pieces: list[Piece], lean: float) -> list[list[Piece]]:
    """
    The pieces in each row of a straight label.

    If that doesn't come out right, rows may still go down a little towards
    the right, or up for a lean below 0: by 1 for every 100 if it's 0.01.
    """
    for piece in pieces:
        piece.y = piece.level - lean * (piece.left + piece.right) / 2
    # What's closest goes together first. Distances are in heights of a letter, and going up or down counts far more.
    pairs = []
    for piece in pieces:
        for other in pieces:
            height = min(piece.height, other.height)
            gap, apart = (other.left - piece.right) / height, abs(other.y - piece.y) / height
            if gap > -1 and other.left > piece.left and apart < 0.75:
                pairs.append((apart + 0.03 * max(gap, 0), len(pairs), piece, other))
    following: dict[Piece, Piece] = {}
    taken = set()
    for _, _, piece, other in sorted(pairs):
        if piece not in following and other not in taken:
            following[piece] = other
            taken.add(other)

    rows = []
    for first in sorted((piece for piece in pieces if piece not in taken), key=lambda piece: (piece.y, piece.left)):
        row = [first]
        while row[-1] in following:
            row.append(following[row[-1]])
        rows.append(row)
    return rows


# --- Straightening ---

def straighten(pieces: list[Piece]) -> None:
    """
    Work out where each piece would be if the label were flat and straight.

    Rows go up or down where the phone was tilted. They do so by a different
    amount on each side where it was held at an angle, or where the label goes
    around a bottle. The long pieces show how much.
    """
    turn = _middle(
        (math.atan2(p.end[1] - p.start[1], p.end[0] - p.start[0]), math.dist(p.start, p.end)) for p in pieces
    )
    cos, sin = math.cos(turn), math.sin(turn)
    ends = [
        [(x * cos + y * sin, y * cos - x * sin) for x, y in (piece.start, piece.end)] for piece in pieces
    ]
    left, right = min(a[0] for a, _ in ends), max(b[0] for _, b in ends)
    size = max(right - left, 1)
    middle_y = sum(a[1] + b[1] for a, b in ends) / 2 / len(ends)

    def place(point: tuple[float, float]) -> tuple[float, float]:
        return (point[0] - (left + right) / 2) / size, (point[1] - middle_y) / size

    # The slope of a row is about a + b * x + c * y, with the a, b, and c that fit the pieces best
    sums = [[0.01, 0, 0, 0], [0, 0.03, 0, 0], [0, 0, 0.03, 0]]
    for a, b in ends:
        (x1, y1), (x2, y2) = place(a), place(b)
        if abs(y2 - y1) < 0.2 * (x2 - x1):
            terms, weight = (1, (x1 + x2) / 2, (y1 + y2) / 2), (x2 - x1) ** 2
            for i in range(3):
                for j in range(3):
                    sums[i][j] += weight * terms[i] * terms[j]
                sums[i][3] += weight * terms[i] * (y2 - y1) / (x2 - x1)
    a, b, c = _solve(sums)

    for piece, both in zip(pieces, ends, strict=True):
        places = [place(point) for point in both]
        flat = [y - x * (a + b * x / 2 + c * y) for x, y in places]
        piece.left, piece.right, piece.level = both[0][0], both[1][0], sum(flat) / 2 * size
        x, y = (sum(values) / 2 for values in zip(*places, strict=True))
        piece.turn_to(turn + math.atan(a + b * x + c * y))


def _middle(weighted: Iterable[tuple[float, float]]) -> float:
    """The value with as much weight below it as above"""
    values = sorted(weighted)
    rest = sum(weight for _, weight in values) / 2
    for value, weight in values:
        rest -= weight
        if rest <= 0:
            return value
    return 0


def _solve(rows: list[list[float]]) -> list[float]:
    """What three unknowns are, from three equations"""
    for i in range(3):
        rows[i] = [value / rows[i][i] for value in rows[i]]
        for j in range(3):
            if j != i:
                rows[j] = [value - rows[j][i] * other for value, other in zip(rows[j], rows[i], strict=True)]
    return [row[3] for row in rows]
