"""Water that stands above the sea: great lakes, small ones, and pools in the ravines.

Each kind divides a face into squares, and a square holds one lake or none. The lake looks
for the lowest ground in its square, asks the land all round how low it gets, and lies just
under that. So it fills what was a hollow, and nothing has to hold it in.

A ravine is a gutter, and has no rim along its length. Its pools lie behind sills of rock,
one below another. No river joins them: a place cannot tell how steep the bed is beside it, so whatever stepped down it leaked.

The land is asked as it was before any lake. A smaller lake gives way to a greater one.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, Protocol

import numpy as np

from . import kernels
from .noise import ONE, clamp01, lattice, perlin, ramp, times
from .ring import FACE_QUADS, I64, QUAD_BITS, STEPS_PER_M

M: Final = STEPS_PER_M
LEAST: Final = 5 * M  # no lake lies lower: that is the sea's own ground
_BAY: Final = 9 * ONE // 10  # how strongly the shore runs in and out
_COVE: Final = 4 * ONE // 10  # and its smaller turns
_LEAN: Final = ONE * 3 // 10  # how far in it may run, in its own widths. How far out is up to its sort
_SHORE: Final = ONE * 3 // 2  # where the slope down to the water starts
_SILL: Final = ONE * 5 // 4
SHORES: Final = _LEAN, _BAY, _COVE, _SILL, _SHORE  # for the compiled way, in shaping.py


class Dry(Protocol):
    """The land as it is without lakes."""

    @property
    def height(self) -> I64: ...
    @property
    def humidity(self) -> I64: ...
    @property
    def mountain(self) -> I64: ...
    @property
    def ravine(self) -> I64: ...


type Natural = Callable[[I64, I64], Dry]


@dataclass(frozen=True, slots=True)
class Sort:
    salt: int
    square: int  # quads
    wide: tuple[int, int]  # from the middle to the shore, quads
    deep: tuple[int, int]  # metres
    uneven: int  # metres the ground round it may differ
    chance: tuple[int, int]  # of 256, where it is arid and where it is wet
    looks: int  # places looked at each way, for the lowest
    ravine: bool = False
    lean: int = ONE * 19 // 10  # how far out its shore may run, in its own widths
    out: int = 3  # and the last of its reach on the land around


SORTS: Final = (
    Sort(170, 5000, (180, 640), (16, 60), 170, (40, 210), 5),
    Sort(171, 720, (20, 100), (4, 18), 40, (24, 190), 5),
    Sort(172, 130, (14, 32), (7, 18), 0, (230, 230), 5, ravine=True, lean=ONE * 8 // 7, out=2),  # walls hold these, so they need little room
    Sort(173, 170, (7, 20), (2, 6), 12, (8, 120), 3),
)


@dataclass(frozen=True, slots=True)
class Lake:
    sort: int
    x: int  # quads from the corner of the face
    y: int
    wide: int
    deep: int  # metres
    level: int  # of its water, in steps

    @property
    def reach(self) -> int:
        return self.wide * SORTS[self.sort].out


type _Square = tuple[int, int, int, int]  # seed, sort, across, along

_KNOWN: Final[dict[_Square, Lake | None]] = {}
_UNKNOWN: Final = Lake(0, 0, 0, 0, 0, 0)
_ASIDE: Final = 1 << 17  # how many squares to remember
_ROUND: Final = ((16, 0), (15, 6), (11, 11), (6, 15), (0, 16), (-6, 15), (-11, 11), (-15, 6),
                 (-16, 0), (-15, -6), (-11, -11), (-6, -15), (0, -16), (6, -15), (11, -11), (15, -6))


def _inside(x: int, y: int, reach: int, clear: int, corner: int) -> bool:
    """All of it on one face, clear of the seams and of the level sea at the corners."""
    aside, below = (min(at, FACE_QUADS - at) - reach - clear for at in (x, y))
    return min(aside, below) >= 0 and aside * aside + below * below >= corner * corner


def _look(seed: int, squares: list[tuple[int, int]], number: int, natural: Natural, clear: int, corner: int) -> dict[tuple[int, int], Lake]:
    """What lies in these squares, all at once."""
    sort = SORTS[number]
    at = np.array(squares, dtype=np.int64)
    luck = lattice(seed, sort.salt, at[:, 0], at[:, 1]).view(np.int64)
    lucky = np.flatnonzero((luck >> 16 & 0xFF) < sort.chance[1])  # the rest have none in any weather
    if not len(lucky):
        return {}
    at, luck = at[lucky], luck[lucky]
    least, most = sort.wide
    small = (luck >> 8 & 0xFF) * ((luck >> 32 & 0xFF) + 256) >> 9  # great ones are rarer
    wide = least + (most - least) * small // 256
    # Somewhere in the square, with room for all of it.
    room = sort.square - 2 * wide * sort.out
    step = np.arange(sort.looks, dtype=np.int64)
    gx, gy = (g.ravel() for g in np.meshgrid(step, step, indexing="ij"))
    x = at[:, :1] * sort.square + (wide * sort.out)[:, None] + room[:, None] * (2 * gx + 1) // (2 * sort.looks)
    y = at[:, 1:] * sort.square + (wide * sort.out)[:, None] + room[:, None] * (2 * gy + 1) // (2 * sort.looks)
    land = natural(x, y)
    fits = (land.mountain == 0) & (land.height > LEAST)
    fits &= (land.ravine > ONE // 2) if sort.ravine else (land.ravine == 0)
    order = np.where(fits, land.height, 1 << 40)
    pick = order.argmin(axis=1)
    rows = np.arange(len(at))
    dry, wet = sort.chance
    chance = dry + (wet - dry) * ramp(land.humidity[rows, pick], ONE // 4, ONE * 6 // 10) // ONE
    good = fits[rows, pick] & ((luck >> 16 & 0xFF) < chance)
    left = np.flatnonzero(good)
    if not len(left):
        return {}
    cx, cy, wide = x[left, pick[left]], y[left, pick[left]], wide[left]
    middle = land.height[left, pick[left]]
    ways = np.array(_ROUND, dtype=np.int64)
    # Two rings: about where the shore may be, and about where it lets the land go.
    far = np.concatenate([np.full(16, 17), np.full(16, 32)])
    ways = np.concatenate([ways, ways])
    rim = natural(cx[:, None] + wide[:, None] * ways[:, 0] * far // 256, cy[:, None] + wide[:, None] * ways[:, 1] * far // 256)
    low, high = rim.height.min(axis=1), rim.height.max(axis=1)
    span = sort.deep[1] - sort.deep[0]
    deep = sort.deep[0] + span * (luck[left] >> 24 & 0xFF if sort.ravine else small[left]) // 256
    if not sort.ravine:
        level = np.minimum(low, middle + deep * M) - M // 2
        good = (rim.mountain.max(axis=1) == 0) & (high - level < sort.uneven * M)
    else:
        level = middle + deep * M
        good = (rim.height > level[:, None] + M).sum(axis=1) >= 15  # walls on both sides
    level &= -2  # where water stands still that is even, and odd where it runs: rivers.py
    good &= level > LEAST
    found: dict[tuple[int, int], Lake] = {}
    for fine, i, *rest in np.column_stack([good, left, cx, cy, wide, deep, level]).tolist():
        lake = Lake(number, *rest)
        if fine and _inside(lake.x, lake.y, lake.reach, clear, corner):
            found[squares[lucky[i]]] = lake
    free = _uncrowded(seed, list(found.values()), natural, clear, corner)
    return {at: lake for (at, lake), alone in zip(found.items(), free, strict=True) if alone}


def _in(seed: int, number: int, squares: set[tuple[int, int]], natural: Natural, clear: int, corner: int) -> list[Lake]:
    """The lakes of one sort in some squares."""
    found: list[Lake] = []
    new: list[tuple[int, int]] = []
    for at in sorted(squares):  # many threads read and write what is known, so each square is asked for once
        lake = _KNOWN.get((seed, number, *at), _UNKNOWN)
        if lake is _UNKNOWN:
            new.append(at)
        elif lake is not None:
            found.append(lake)
    if new:
        made = _look(seed, new, number, natural, clear, corner)
        if len(_KNOWN) > _ASIDE:
            _KNOWN.clear()
        for at in new:
            _KNOWN[(seed, number, *at)] = made.get(at)
        found += made.values()
    return found


def _uncrowded(seed: int, lakes: list[Lake], natural: Natural, clear: int, corner: int) -> list[bool]:
    """Which of these, all of one sort, no greater lake is in the way of."""
    free = [True] * len(lakes)
    for number in range(lakes[0].sort if lakes else 0):
        size = SORTS[number].square
        beside = [{((lake.x + i) // size, (lake.y + j) // size) for i in (-lake.reach, lake.reach) for j in (-lake.reach, lake.reach)}
                  for lake in lakes]
        wanted: set[tuple[int, int]] = set()
        wanted.update(*beside)
        great = {(each.x // size, each.y // size): each for each in _in(seed, number, wanted, natural, clear, corner)}
        for n, (lake, squares) in enumerate(zip(lakes, beside, strict=True)):
            for each in (great[at] for at in squares if at in great):
                room = each.reach + lake.reach
                free[n] &= (each.x - lake.x) ** 2 + (each.y - lake.y) ** 2 >= room * room
    return free


def near(seed: int, x: int, y: int, reach: int, natural: Natural, clear: int, corner: int) -> list[Lake]:
    """The lakes with their middles within reach of a place, the nearest first. The small are looked for only close by."""
    found: list[Lake] = []
    for number, sort in enumerate(SORTS):
        far = min(reach, (25 if sort.ravine else 6) * sort.square)  # pools have small squares, and stand only where ravines are
        across = range((x - far) // sort.square, (x + far) // sort.square + 1)
        along = range((y - far) // sort.square, (y + far) // sort.square + 1)
        found += _in(seed, number, {(a, b) for a in across for b in along}, natural, clear, corner)
    return sorted((each for each in found if (each.x - x) ** 2 + (each.y - y) ** 2 <= reach * reach),
                  key=lambda each: ((each.x - x) ** 2 + (each.y - y) ** 2, each.x))


def out(seed: int, lake: Lake, x: I64, y: I64) -> I64:
    """How far out places are, in 16.16: 0 in the middle, ONE at the shore. Places in quads of its face."""
    dx, dy = x - lake.x, y - lake.y
    # The root of a whole number is the same on every machine, and so is its floor.
    far = np.sqrt(((dx * dx + dy * dy) << 8).astype(np.float64)).astype(np.int64)
    sort = SORTS[lake.sort]
    at = x << QUAD_BITS, y << QUAD_BITS
    lean = ONE + times(perlin(seed, sort.salt + 10, *at, lake.wide * 5 // 4), _BAY)
    lean += times(perlin(seed, sort.salt + 20, *at, max(lake.wide // 3, 2)), _COVE)
    return (far << 28) // (lake.wide * np.clip(lean, _LEAN, sort.lean))


def squares_of(x: I64, y: I64, size: int) -> list[tuple[int, int]]:
    """The squares these places lie in. They come in rows, so most have the same one as the place before: no need to sort."""
    key = (x // size << 32) + (y // size + (1 << 31))
    if not len(key):
        return []
    new = key[np.flatnonzero(np.diff(key, prepend=key[0] - 1))]
    return [(at >> 32, (at & 0xFFFFFFFF) - (1 << 31)) for at in sorted(set(new.tolist()))]


def fill(seed: int, x: I64, y: I64, height: I64, stride: int, natural: Natural, clear: int, corner: int, gone: Callable[[Lake], bool]) -> I64:
    """Lay every lake that reaches these places. Changes `height`, and gives back how high water stands there:
    0, the sea's own level, away from any lake. `gone`: says of a lake that something greater has its place."""
    water = np.zeros_like(height)
    for number, sort in enumerate(SORTS):
        if sort.wide[1] < 2 * stride:
            continue  # too small to show on land this coarse
        for lake in _in(seed, number, set(squares_of(x, y, sort.square)), natural, clear, corner):
            if lake.wide < 2 * stride or gone(lake):
                continue
            if kernels.on[0]:
                from .shaping import lay  # which reads this file
                lay(seed, lake, sort, x, y, height, water)
                continue
            at = np.flatnonzero((np.abs(x - lake.x) < lake.reach) & (np.abs(y - lake.y) < lake.reach))
            if len(at):
                _lay(lake, sort, out(seed, lake, x[at], y[at]), at, height, water)
    return water


def _lay(lake: Lake, sort: Sort, far: I64, at: I64, height: I64, water: I64) -> None:
    here, level = height[at], lake.level
    if sort.ravine:
        # The bed is left as it is. Where the pool would run out, a sill of rock stands.
        sill = level + M // 2 - times(np.maximum(far - _SILL, 0), 40 * lake.deep * M // 10)
        held = (far > ONE - ONE // 16) & (far < _SHORE + ONE // 4)
        here = np.where(held, np.maximum(here, sill), here)
        wet = far < _SILL
    else:
        bowl = level - times(clamp01(ONE - times(far, far)), lake.deep * M) - M // 16
        rise = ramp(far, ONE, _SHORE)
        slope = level + M // 4 + times(rise, M) + times(np.maximum(here - level - 5 * M // 4, 0), rise)
        here = np.where(far < ONE, bowl, np.where(far < _SHORE, slope, here))
        wet = far < _SHORE
    height[at] = here
    water[at] = np.where(wet, level, water[at])
