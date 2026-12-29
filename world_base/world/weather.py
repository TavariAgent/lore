"""Clouds, rain, snow, and now and then something worse.

Like the land, weather is worked out and not stored: from the seed, the place and the beat. Lumps of it some kilometres wide drift over
the planet and turn into others within minutes. How humid the land is says how much of a lump has to be there before it rains. Every machine
gets the same answer, so a player sees the same rain that the server counts against them.

Toxic rain is rare. A sickly green spreads over the sky for a while before any of it falls. It is an emission like any other: see needs.py.

An `Omen` is weather that was ordered, by an admin or one day by magic. Everyone is told of it, and until it ends it is what there is.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Final, NamedTuple

import numpy as np

from .air import DEGREE
from .heavens import DAY
from .noise import lattice
from .planet import apart, home
from .ring import STEPS_PER_M

if TYPE_CHECKING:
    from .ground import Ground

M: Final = STEPS_PER_M
_WIDE: Final = 5000 * M  # a lump of weather
_LASTS: Final = 9 * 60 * 16  # beats until it is another
_DRIFT: Final = 6 * M // 16  # steps east in a beat, with the wind high up
_SICK_WIDE: Final = 16_000 * M
_SICK_LASTS: Final = 25 * 60 * 16
_SICK_FROM: Final = 208  # of 256: how high that lump has to be before the sky turns
CEILING: Final = 3000 * M  # over this one stands above the clouds
CALM: Final = 2 * DAY  # beats a new world has before the first toxic rain
STRENGTH: Final = 14  # of toxic rain, as an emission
SNOWS: Final = 1 * DEGREE  # colder than this, and it is snow
# By how humid the land is: how high a lump has to be before it rains there.
_RAINS_FROM: Final = ((0, 212), (60, 204), (90, 182), (125, 164), (165, 152), (200, 144), (255, 136))
KINDS: Final = ("clear", "cloudy", "rain", "storm", "toxic")


class Sky(NamedTuple):
    """The weather over one place. Everything is of 256."""

    cover: int  # how much of the sky is cloud
    falls: int  # how hard it rains, or snows
    toxic: int  # how sick the clouds are

    @property
    def storm(self) -> bool:
        return self.falls > 170


_ORDERED: Final = {"clear": Sky(0, 0, 0), "cloudy": Sky(210, 0, 0), "rain": Sky(240, 130, 0), "storm": Sky(256, 256, 0), "toxic": Sky(256, 150, 256)}


@dataclass(frozen=True, slots=True)
class Omen:
    """Weather by order, over some land, for some time."""

    kind: int  # of `KINDS`
    x: int
    y: int
    wide: int  # steps from its middle to its rim
    begins: int  # beats
    ends: int


@lru_cache(maxsize=8192)
def _luck(seed: int, salt: int, i: int, j: int, spell: int) -> int:
    return int(lattice(seed, salt + spell % 997, np.array([i]), np.array([j]))[0] >> np.uint64(40)) & 0xFF


def _ease(part: int) -> int:
    """Of 1024, and smooth at both ends."""
    return part * part * (3072 - 2 * part) >> 20


def _lump(seed: int, salt: int, x: int, y: int, beat: int, wide: int, lasts: int) -> int:
    """Smooth luck, 0 to 255, over space and time."""
    i, u = divmod(x, wide)
    j, v = divmod(y, wide)
    spell, w = divmod(beat, lasts)
    a, b, c = _ease((u << 10) // wide), _ease((v << 10) // wide), _ease((w << 10) // lasts)
    total = 0
    for di, dj, dk in ((di, dj, dk) for di in (0, 1) for dj in (0, 1) for dk in (0, 1)):
        flat = _luck(seed, salt, i + di, j + dj, spell + dk) * (a if di else 1024 - a) * (b if dj else 1024 - b) >> 10
        total += flat * (c if dk else 1024 - c) >> 10
    return min(total >> 10, 255)


def _from(humidity: int) -> int:
    for (dry, high), (wet, low) in zip(_RAINS_FROM, _RAINS_FROM[1:], strict=False):
        if humidity <= wet:
            return high + (low - high) * (humidity - dry) // (wet - dry)
    return _RAINS_FROM[-1][1]


def over(seed: int, clime: int, x: int, y: int, beat: int, omen: Omen | None = None) -> Sky:
    """The weather above a place now."""
    x, y, _ = home(x, y)
    if omen is not None and omen.begins <= beat < omen.ends and max(map(abs, apart(omen.x, omen.y, x, y))) < omen.wide:
        return _ORDERED[KINDS[omen.kind]]
    drift = beat * _DRIFT
    high = (_lump(seed, 1300, x - drift, y, beat, _WIDE, _LASTS) * 3 + _lump(seed, 2400, x - drift, y, beat, _WIDE // 3, _LASTS // 2)) // 4
    sick = _lump(seed, 3500, x, y, beat, _SICK_WIDE, _SICK_LASTS) if beat > CALM else 0
    sick = min(max(sick - _SICK_FROM, 0) * 10, 256)
    needs = _from(clime & 255)
    cover, falls = min(max((high - needs + 52) * 6, 0), 256), min(max(high - needs, 0) * 9, 256)
    if sick:  # it gathers first, and falls once the sky has turned
        cover, falls = max(cover, sick), max(falls, max(sick - 140, 0))
    return Sky(cover, falls, sick)


def lightning(seed: int, beat: int) -> tuple[int, int] | None:
    """The last flash of a storm: at which beat, and how many times 300 m off. The same for everyone in it."""
    turn = beat // 72
    for back in (turn, turn - 1):
        luck = _luck(seed, 4600, back, 0, back)
        when = back * 72 + luck % 60
        if luck < 90 and when <= beat:
            return when, 1 + luck % 7
    return None


def shelter(ground: "Ground", x: int, y: int, z: int) -> int:
    """How much of what falls reaches somebody with their feet here, of 256. Rock and roofs stop it all, a tree more than half."""
    head = z + 9 * M // 5
    top = ground.height(x, y)
    if head < top - M // 4:
        if any(not ground.field.gone(x, y, at) for at in range(head, top - M // 4, M // 2)):
            return 0
    if ground.works.all and any(work.stands for work in ground.works.near(x, y, 6 * M)):
        if any(ground.works.at(x, y, at, solid=True) is not None for at in range(head, head + 24 * M, M // 4)):
            return 0
    if z > top + 100 * M:
        return 256  # no tree is so high, and whether one still stands may hang on caves where nobody has been
    if any(plant.is_tree and plant.z > z - 8 * M for plant in ground.plants_near(x, y, 5 * M // 2)):
        return 100
    return 256
