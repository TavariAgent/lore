"""Who is near whom, asked for everybody at once.

A map of squares, made anew for each picture from where everybody is now, so it can't be out of date. A square is wider than anybody sees. Whoever is in reach
is therefore in the same one or in one of the eight round it, and nobody else has to be looked at. All who stand in one square share that short list.
"""

from collections.abc import Iterable
from operator import itemgetter

from .planet import apart, home
from .ring import FACE_STEPS


class Nearby[T]:
    """Things and where they are, to be found by place. `reach` is in steps, east and north each by itself."""

    def __init__(self, reach: int, things: Iterable[tuple[int, int, T]]) -> None:
        self._reach, self._bits = reach, reach.bit_length()
        self._rows: list[tuple[int, int, int, T]] = []
        self._squares: dict[tuple[int, int], list[tuple[int, int, int, T]]] = {}
        self._round: dict[tuple[int, int], list[tuple[int, int, int, T]]] = {}
        for number, (x, y, thing) in enumerate(things):
            x, y, _ = home(x, y)
            row = number, x, y, thing
            self._rows.append(row)
            self._squares.setdefault((x >> self._bits, y >> self._bits), []).append(row)

    def to(self, x: int, y: int) -> list[tuple[int, int, T]]:
        """All in reach of a place, and how far east and north they are of it, in the order they were given."""
        reach = self._reach
        x, y, _ = home(x, y)
        if not (reach <= x % (2 * FACE_STEPS) < FACE_STEPS - reach and reach <= y < FACE_STEPS - reach):  # an edge of the planet is near, and squares don't fit across it
            over = ((*apart(x, y, at_x, at_y), thing) for _, at_x, at_y, thing in self._rows)
            return [each for each in over if -reach <= each[0] <= reach and -reach <= each[1] <= reach]
        square = x >> self._bits, y >> self._bits
        rows = self._round.get(square)
        if rows is None:
            rows = [row for i in (-1, 0, 1) for j in (-1, 0, 1) for row in self._squares.get((square[0] + i, square[1] + j), ())]
            rows.sort(key=itemgetter(0))
            self._round[square] = rows
        return [(at_x - x, at_y - y, thing) for _, at_x, at_y, thing in rows if -reach <= at_x - x <= reach and -reach <= at_y - y <= reach]
