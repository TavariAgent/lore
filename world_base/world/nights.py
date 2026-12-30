"""How many come at night: a couple at first, and more the longer they are left alone.

The world is counted in squares of 8 km. The first night that somebody spends out in one, two packs find their way there. Each night after that brings another one, or two
where the land is hard, and whatever nobody has felled is still there, and comes again. A pack that is left alone grows as well, and one day somebody with a name leads it.
So a new home has quiet nights, and whoever fights for it keeps it quiet.

Nights that nobody spends in a square are not counted, or a world where nobody was for a year would be full to the brim for whoever comes next.

Where there are too many, others hear of it. **Wolves** come more often, and **wardens** walk there: people who go about by night and hunt what hunts people (herds.py). And
some evenings one finds that they have been, and only a couple of packs are left.

All there is to know about a pack follows from the seed, its square and its number: what it is, how many, and how late in the night it comes. So nothing is written down but
which numbers are out there, and since which night.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, NamedTuple

import numpy as np

from .creatures import BEATS, KINDS
from .noise import lattice
from .ring import STEPS_PER_M

if TYPE_CHECKING:
    from .ground import Ground

type Square = tuple[int, int]

SQUARE: Final = 8192 * STEPS_PER_M
FIRST: Final = 2  # packs out there on any night, at least
CROWDED: Final = 6  # from here on, others come to help
MOST: Final = 10  # and there are never more, but for a few where the land is hard
AT_ONCE: Final = 2  # near one player
AGAIN: Final = 4 * 60 * BEATS  # beats before one that was left behind finds somebody again
BEGINS, LASTS = 0.27, 0.36  # when the first come and how long the last wait, of a day from noon to noon
SKELETON, GHOUL, BAT = (next(i for i, kind in enumerate(KINDS) if kind.name == name) for name in ("Skeleton", "Ghoul", "Bat"))
MORE: Final = "There are more of them out there every night. Word of it gets round"
HELPED: Final = "Wardens have been through here. Fewer of them are left tonight"


class Pack(NamedTuple):
    kind: int
    many: int
    at: float  # how far through the night it comes, of a day from noon to noon


@dataclass(slots=True)
class Host:
    """What is out there at night in one square."""

    square: Square
    night: int = -1  # the last one somebody was there for
    given: int = 0  # the last number that was
    packs: dict[int, int] = field(default_factory=dict[int, int])  # by number, since which night

    @property
    def crowded(self) -> bool:
        return len(self.packs) >= CROWDED

    def dusk(self, ground: Ground, night: int, hard: int) -> str:
        """A night somebody is here for. Says what they hear of it, if anything."""
        if night == self.night:
            return ""
        self.night, was = night, self.crowded
        luck = _luck(ground, self.square, -1 - night)
        if was and (luck & 1 or len(self.packs) >= MOST):
            for number in sorted(self.packs)[:-FIRST]:  # the oldest are the largest
                del self.packs[number]
            return HELPED
        for _ in range(max(1 + (luck >> 8 & 15 < hard), FIRST - len(self.packs))):
            if len(self.packs) < MOST + hard // 3:
                self.given += 1
                self.packs[self.given] = night
        return MORE if self.crowded and not was else ""

    def pack(self, ground: Ground, number: int, hard: int) -> Pack:
        """What that one is, by now."""
        luck, older = _luck(ground, self.square, number), max(self.night - self.packs[number], 0)
        kind = (SKELETON, SKELETON, BAT, BAT, GHOUL)[(luck & 0xFFFF) % 5]
        if kind == GHOUL and number <= FIRST and hard < 4:
            kind = SKELETON  # not on the very first night
        many = {SKELETON: min(1 + older // 3, 3), GHOUL: min(1 + older // 4, 2), BAT: min(2 + (luck >> 16 & 1) + older // 2, 6)}[kind]
        return Pack(kind, many, BEGINS + (luck >> 32 & 0xFFFF) * LASTS / 65536)

    def text(self) -> str:
        return json.dumps([self.night, self.given, *(part for each in self.packs.items() for part in each)])


def read(square: Square, text: str) -> Host:
    night, given, *rest = map(int, json.loads(text))
    return Host(square, night, given, dict(zip(rest[::2], rest[1::2], strict=True)))


def square_of(x: int, y: int) -> Square:
    return x // SQUARE, y // SQUARE


def _luck(ground: Ground, square: Square, number: int) -> int:
    return int(lattice(ground.seed ^ number * 0x9E3779B1, 141, np.array([square[0]]), np.array([square[1]]))[0])
