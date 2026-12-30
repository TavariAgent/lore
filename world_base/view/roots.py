"""How what was poured meets the ground. Its cells are level steps of half a metre, and a slope is not: so what runs is drawn down to
the ground itself, and what has set there gets roots, more of the same just below it. All of it is only drawn, the rules know nothing of it."""

from typing import Final

from ..world.fluids import CELL
from ..world.ground import Ground
from ..world.ring import STEPS_PER_M
from ..world.works import BY_NAME, PIECES, Work, numbered

_ROCK, _CRUST, _ICE = BY_NAME["volcanic rock"], BY_NAME["volcanic crust"], BY_NAME["ice"]
SETS: Final = {_ROCK: _ROCK, _CRUST: _ROCK, _ICE: _ICE, BY_NAME["block"]: BY_NAME["block"]}  # what a pour leaves, and what its roots are of
MOST: Final = 3  # roots, one below the other
_CORNERS: Final = ((-1, -1), (1, -1), (1, 1), (-1, 1))
_KEPT: Final = 1 << 14


class Roots:
    def __init__(self, ground: Ground) -> None:
        self._ground = ground
        self._known: dict[int, tuple[int, int]] = {}

    def of(self, work: Work) -> tuple[int, int]:
        """How much higher it is drawn than it lies, in steps, and how many roots it needs."""
        if not work.poured or not work.stands or work.kind not in SETS:
            return 0, 0
        if work.number in self._known:
            return self._known[work.number]
        ground, half = self._ground, CELL // 2
        whole = ground.known(work.x, work.y, STEPS_PER_M)
        dug = whole and ground.broken(work.x, work.y)
        middle, *corners = (ground.soil(work.x + a * half, work.y + b * half, work.z, dug) for a, b in ((0, 0), *_CORNERS))
        found = 0, 0
        if abs(middle - work.z) <= CELL:  # else it lies on something else than the ground, or hangs there
            gap = work.z - min(corners)
            if gap > 0 and not any(numbered(kind, work.x, work.y, work.z - CELL, 0) in ground.works.all for kind in SETS):
                found = 0, min(-(-gap // CELL), MOST)
            if work.kind == _CRUST:  # so thin that the slope would hide it
                found = max(middle + STEPS_PER_M // 16 - work.z - PIECES[_CRUST].boxes[0][5] * STEPS_PER_M // 8, 0), found[1]
        if whole and not dug and work.z - CELL <= middle:
            if len(self._known) >= _KEPT:
                self._known.clear()
            self._known[work.number] = found
        return found
