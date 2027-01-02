"""Of all that grows round somebody, what is to be drawn: where each is, at which of its three shapes, and sorted by shape for the card.

It is asked anew for every few metres one walks, on the thread that draws, with tens of thousands of plants to look through. So there is a compiled way,
plot by plot into arrays that stay, and for a browser or without Numba one with NumPy. Both say the very same.
"""

# mypy: disable-error-code="untyped-decorator,no-any-return"
# pyright: basic

from collections.abc import Collection, Sequence
from typing import Any, Final, NamedTuple

import math

import numpy as np
import numpy.typing as npt

from ..world import kernels
from ..world.kernels import _compiled
from ..world.plants import BY_NAME, CLIFFS, KINDS, PLOT_BITS, TREES
from ..world.plots import LEVELS, STANDS, What
from ..world.ring import I64, STEPS_PER_M
from ..world.segments import WIDTH_M
from ..world.shapes import SHAPES
from ..world.stream import Key

type F64 = npt.NDArray[np.float64]
type F32 = npt.NDArray[np.float32]

NEAR_M: Final = 32.0  # broken edges
MIDDLE_M: Final = 150.0
FAR_M: Final = 620.0  # and none beyond this
SMALL_M: Final = 90.0  # flowers and stones
REACHES: Final = np.array((SMALL_M, FAR_M, FAR_M, 260.0))  # by what it says in the rows: see `seen` in plots.py
_LANTERN: Final = BY_NAME["lantern"]
_SKIPPED: Final = np.isin(np.arange(len(KINDS)), [BY_NAME[name] for name in CLIFFS])  # bluffs.py has those
_WIDE: Final = np.array([WIDTH_M[each] * STEPS_PER_M for each in range(LEVELS)], dtype=np.int64)
PARTS: Final = len(KINDS) * SHAPES * 3


class Gathered(NamedTuple):
    spots: F32  # east, north and up in metres, from the one who looks and from `base`, and how it is turned. Sorted by `part`
    part: I64  # three to a shape: near, middle, far
    plot: I64  # which of the plots each stands on
    base: int  # steps
    low: F64  # the box round all of a plot, and how far from its foot the largest thing on it reaches. All nothing for a plot with nothing on it
    high: F64
    reach: F64
    shading: I64  # rows of what stands near enough to throw a shade that shows
    hangs: I64  # and of the lanterns


def _keys(live: Collection[Key]) -> tuple[I64, I64]:
    """The land that stands at the levels that things grow on, one level after the other and each sorted, and where each begins."""
    each: list[list[int]] = [[] for _ in range(LEVELS)]
    for level, x, y in live:
        if level < LEVELS:
            each[level].append((x << 32) + y)
    return np.array([key for keys in each for key in sorted(keys)], dtype=np.int64), np.cumsum([0, *map(len, each)], dtype=np.int64)


@_compiled()
def _of_plot(rows: Any, number: int, off: float, x: int, y: int, keys: Any, begins: Any, wide: Any, reaches: Any, skipped: Any, step: int, near: float, middle: float,
             places: Any, wholes: Any, count: int) -> Any:
    """Put what is seen of one plot behind the `count` that are there already."""
    levels = len(wide)
    last, stands = np.full(levels, np.int64(-1 << 63)), np.zeros(levels, np.bool_)  # neighbours mostly stand on the same piece of land
    for n in range(len(rows)):
        tree = rows[n, 5]
        if rows[n, 6] <= 0 or reaches[tree] <= off or skipped[rows[n, 3] // SHAPES]:
            continue
        dx, dy = (rows[n, 0] - x) / step, (rows[n, 1] - y) / step
        far = np.hypot(dx, dy)
        if far >= reaches[tree]:
            continue
        found = levels
        for level in range(levels if tree > 0 else 1):
            key = (rows[n, 0] // wide[level] << 32) + rows[n, 1] // wide[level]
            if key != last[level]:
                a, b = begins[level], begins[level + 1]
                while a < b:
                    half = (a + b) // 2
                    if keys[half] < key:
                        a = half + 1
                    else:
                        b = half
                last[level], stands[level] = key, a < begins[level + 1] and keys[a] == key
            if stands[level]:
                found = level
                break
        if found == levels:
            continue
        places[count, 0], places[count, 1], places[count, 2] = dx, dy, far
        wholes[count, 0] = rows[n, 2] if found == 0 else rows[n, STANDS + found]
        wholes[count, 1] = rows[n, 3] * 3 + (far > near) + (far > middle and tree != 2)  # large rocks are as plain in the middle as far off
        wholes[count, 2], wholes[count, 3], wholes[count, 4] = rows[n, 4], number, n
        count += 1
    return count


@_compiled()
def _sorted(places: Any, wholes: Any, count: int, plots: int, parts: int, sizes: Any, step: int) -> Any:
    """By part, and of each part in the order they came in."""
    begin = np.zeros(parts + 1, np.int64)
    for n in range(count):
        begin[wholes[n, 1] + 1] += 1
    for part in range(parts):
        begin[part + 1] += begin[part]
    spots, part_, plot = np.empty((count, 4), np.float32), np.empty(count, np.int64), np.empty(count, np.int64)
    low, high, reach = np.zeros((plots, 3)), np.zeros((plots, 3)), np.zeros(plots)
    some = np.zeros(plots, np.bool_)
    base = wholes[0, 0] if count else 0  # the height is kept in whole steps from a round number, so that a float can hold it
    for n in range(count):
        part, here = wholes[n, 1], wholes[n, 3]
        up = (wholes[n, 0] - base) / step
        at = begin[part]
        begin[part] += 1
        spots[at, 0], spots[at, 1], spots[at, 2], spots[at, 3] = places[n, 0], places[n, 1], up, wholes[n, 2]
        part_[at], plot[at] = part, here
        for axis in range(3):
            value = up if axis == 2 else places[n, axis]
            low[here, axis] = min(low[here, axis], value) if some[here] else value
            high[here, axis] = max(high[here, axis], value) if some[here] else value
        reach[here] = max(reach[here], sizes[part])
        some[here] = True
    return spots, part_, plot, base, low, high, reach


def ready() -> None:
    """Have it compiled: see bluffs.py."""
    row = np.zeros((1, STANDS + LEVELS), dtype=np.int64)
    Gatherer(np.zeros(PARTS)).gather({(False, 0, 0): row}, 0, 0, {(0, 0, 0)}, 9)


class Gatherer:
    """`sizes`: how far from its foot each part reaches, in metres."""

    def __init__(self, sizes: F64) -> None:
        self._sizes = sizes
        self._places, self._wholes = np.empty((0, 3), dtype=np.float64), np.empty((0, 5), dtype=np.int64)

    def gather(self, plots: dict[What, I64], x: int, y: int, live: Collection[Key], shade_m: float) -> Gathered:
        keys, begins = _keys(live)
        half = 1 << PLOT_BITS - 1
        offs = [math.hypot(*(max(abs((at << PLOT_BITS) + half - here) - half, 0) / STEPS_PER_M for at, here in zip(what[1:], (x, y), strict=True))) for what in plots]
        offs = [off if off >= SMALL_M else 0.0 for off in offs]  # nearly all there is on a plot is small, and most plots are too far off for that
        every = list(plots.values())
        return (self._compiled if kernels.on[0] else self._plain)(every, offs, x, y, keys, begins, shade_m)

    def _compiled(self, every: Sequence[I64], offs: Sequence[float], x: int, y: int, keys: I64, begins: I64, shade_m: float) -> Gathered:
        most = sum(map(len, every))
        if len(self._places) < most:
            self._places, self._wholes = np.empty((most * 3 // 2, 3), dtype=np.float64), np.empty((most * 3 // 2, 5), dtype=np.int64)
        count, places, wholes = 0, self._places, self._wholes
        for number, (rows, off) in enumerate(zip(every, offs, strict=True)):
            count = _of_plot(rows, number, off, x, y, keys, begins, _WIDE, REACHES, _SKIPPED, STEPS_PER_M, NEAR_M, MIDDLE_M, places, wholes, count)
        spots, part, plot, base, low, high, reach = _sorted(places, wholes, count, len(every), PARTS, self._sizes, STEPS_PER_M)
        return Gathered(spots, part, plot, int(base), low, high, reach, *self._named(every, wholes[:count, 1], wholes[:count, 3], wholes[:count, 4], places[:count, 2] < shade_m))

    def _plain(self, every: Sequence[I64], offs: Sequence[float], x: int, y: int, keys: I64, begins: I64, shade_m: float) -> Gathered:
        none = np.zeros((0, STANDS + LEVELS), dtype=np.int64)
        all_of, plot = np.concatenate([none, *every]), np.repeat(np.arange(len(every), dtype=np.int64), [len(rows) for rows in every])
        number = np.concatenate([np.arange(len(rows), dtype=np.int64) for rows in (none, *every)])
        first = np.flatnonzero((all_of[:, STANDS] > 0) & (REACHES[all_of[:, 5]] > np.array(offs)[plot]) & ~_SKIPPED[all_of[:, 3] // SHAPES])
        all_of, plot, number = all_of[first], plot[first], number[first]
        dx, dy = (all_of[:, 0] - x) / STEPS_PER_M, (all_of[:, 1] - y) / STEPS_PER_M
        far, level = np.hypot(dx, dy), np.full(len(all_of), LEVELS, dtype=np.int64)
        for each in range(LEVELS - 1, -1, -1):
            level[np.isin((all_of[:, 0] // _WIDE[each] << 32) + all_of[:, 1] // _WIDE[each], keys[begins[each] : begins[each + 1]])] = each
        seen = (far < REACHES[all_of[:, 5]]) & (level < np.where(all_of[:, 5] > 0, LEVELS, 1))
        all_of, plot, number, level = all_of[seen], plot[seen], number[seen], level[seen]
        dx, dy, far = dx[seen], dy[seen], far[seen]
        foot = np.choose(level, [all_of[:, 2], *(all_of[:, STANDS + each] for each in range(1, LEVELS))])
        part = all_of[:, 3] * 3 + (far > NEAR_M) + ((far > MIDDLE_M) & (all_of[:, 5] != 2))
        order, base = np.argsort(part, kind="stable"), int(foot[0]) if len(foot) else 0
        place = np.column_stack([dx, dy, (foot - base) / STEPS_PER_M])
        low, high, reach = np.zeros((len(every), 3)), np.zeros((len(every), 3)), np.zeros(len(every))
        begin = np.flatnonzero(np.diff(plot, prepend=-1)).astype(np.intp)  # they still stand plot by plot
        if len(begin):
            at = plot[begin]
            low[at], high[at], reach[at] = np.minimum.reduceat(place, begin), np.maximum.reduceat(place, begin), np.maximum.reduceat(self._sizes[part], begin)
        spots = np.column_stack([place, all_of[:, 4]])[order].astype(np.float32)
        return Gathered(spots, part[order], plot[order], base, low, high, reach, *self._named(every, part, plot, number, far < shade_m))

    @staticmethod
    def _named(every: Sequence[I64], part: I64, plot: I64, number: I64, near: npt.NDArray[np.bool_]) -> tuple[I64, I64]:
        """The rows themselves, of what throws a shade and of what hangs and burns."""
        def rows(which: npt.NDArray[np.bool_]) -> I64:
            at = np.flatnonzero(which)
            return np.array([every[i][j] for i, j in zip(plot[at].tolist(), number[at].tolist(), strict=True)], dtype=np.int64).reshape(-1, STANDS + LEVELS)
        return rows(near & (_TREE[part // (3 * SHAPES)])), rows(part // (3 * SHAPES) == _LANTERN)


_TREE: Final = np.array([n in TREES and kind.name != "cactus" for n, kind in enumerate(KINDS)])  # a cactus has no crown to throw any
_NONE: Final = np.zeros((0, STANDS + LEVELS), dtype=np.int64)
NOTHING: Final = Gathered(np.zeros((0, 4), dtype=np.float32), _NONE[:, 0], _NONE[:, 0], 0, np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0), _NONE, _NONE)
