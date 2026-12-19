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
from typing import Optional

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
        return cls(text, start, end, height) if text.strip() and height and start != end else None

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
    pieces: list[Piece] = field(default_factory=list)
    text: str = ""
    # Where each piece is in the text
    spans: list[tuple[int, int]] = field(default_factory=list)
    # The pieces that something was left out of, so it can't be told where the rest is
    shortened: set[int] = field(default_factory=set)

    def add(self, piece: Piece, text: str) -> None:
        if len(text) < 0.8 * len(piece.text):
            self.shortened.add(len(self.pieces))
        if re.search(r"\d\.$", self.text) and re.match(r"\.?\d", text):
            # "7." and ".5 mg" are one number, and there's no gap
            text = text.lstrip(".")
        elif self.pieces:
            self.text += " | "
        self.pieces.append(piece)
        self.spans.append((len(self.text), len(self.text) + len(text)))
        self.text += text

    def piece_at(self, position: int) -> int:
        return next((i for i, (_, end) in enumerate(self.spans) if position <= end), len(self.spans) - 1)

    def where(self, start: int, end: int) -> list[float]:
        """Where a part of the text is on the photo: x and y of both ends, and how high the letters are"""
        first, last = self.piece_at(start), self.piece_at(end)

        def point(index: int, position: int) -> tuple[float, float]:
            # Letters aren't equally wide, so this is a little off in the middle of a long line
            (begin, after), piece = self.spans[index], self.pieces[index]
            share = min(max((position - begin) / max(after - begin, 1), 0), 1)
            if index in self.shortened:
                share = position != start
            return tuple(a + share * (b - a) for a, b in zip(piece.start, piece.end, strict=True))

        height = max(self.pieces[first].height, self.pieces[last].height)
        return [round(value, 1) for value in (*point(first, start), *point(last, end), height)]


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
        row = Row()
        for piece in joined:
            text = read(piece.text) if row.pieces else _unwrap(read(piece.text))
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
            row.add(piece, _ASIDE.sub(_without_aside, text))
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
        flat = [y - x * (a + b * x / 2 + c * y) for x, y in map(place, both)]
        piece.left, piece.right, piece.level = both[0][0], both[1][0], sum(flat) / 2 * size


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
