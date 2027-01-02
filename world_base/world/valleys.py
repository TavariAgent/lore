"""One place for everybody to begin: on the shore of a great lake, in a valley that high mountains close in on every side.

It is an offer beside the six starts (starts.py), and changes nothing about them. Such valleys are there by themselves: no river cuts deeper than 1,200 m through what
closes one, but ends in it and makes its lake (rivers.py). So every great lake of the land round the middle of the first face is looked at:

    walls     how high the mountains stand over the lake, all round it
    shore     where beside it there is level green land, with room for homes round that
    closed    how high the lowest way out lies above the water. There is none through a canyon either: it is measured on the land as the rivers left it
    door      the very spot: even ground a few steps from the water, and grass, where the rabbits are, no hard climb away

The best of them is kept. That takes half a minute and more, so the one of our own seed comes with the game.
"""

import math
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path
from typing import Final, NamedTuple

import numpy as np
import numpy.typing as npt

from . import bluffs, rivers, ruins
from .planet import FACES
from .ring import FACE_QUADS, I64, QUAD_BITS, STEPS_PER_M
from .seasons import WINTER, shares
from .starts import KINDS, Start, called, keep, kept, kinds, rings, starts
from .terrain import CUT, DRY, WHOLE, Land, grow

M: Final = STEPS_PER_M
RULE: Final = 1  # goes up when it is chosen in another way
RINGS: Final = 16  # of squares for homes, as in lots.py. Everybody lives round this one start, so it is twice as many as round one of the six
KIND: Final = "valley"
NAMED: Final = FACES + 1  # so many names `find_starts` may have given before, one of them to a place that nobody begins at
WIDEST: Final = 6  # countries, each way from the middle of the face
HANDS: Final = 8

WAYS: Final = 64  # round a lake, in which its mountains are looked for
FAR: Final = (2_000, 40_000)  # quads from its middle: 8 to 160 km
LOW: Final = 1_500  # metres that nine tenths of the wall stand over the lake, at least
HIGH: Final = 6_000  # and more than this makes no valley better
CLOSED: Final = 1_000  # metres from the water up to the lowest way out, at least

STEP: Final = 240  # quads, about a kilometre. The coarsest land that has rivers
ROUND: Final = 2 * RINGS + 1  # of those: as far as homes go
SHORE: Final = 1  # and this near the water
ROOM: Final = (0.2, 0.5)  # the part of the land round a door that is level, dry and not too bare: at least, and what nobody can ask for more than, as half of it is the lake
TRIES: Final = 6  # places beside one lake, and so far from each other
APART: Final = 5
ACROSS: Final = 800  # of those, each way, in which the way out is looked for
ENOUGH: Final = 1_500  # with one as good as this, nobody looks any farther

NEAR: Final = 4  # quads, for the door
DOORS: Final = 1200  # quads each way from the spot that was found
CALM: Final = (150, 80, 40)  # quads, 600 m, each way: nothing wild there. Less if there is no such place, as with SEES
EVEN: Final = 50  # quads, 200 m: and this much is as good as flat
STEPS: Final = 16  # quads from the door to the water, at least
SEES: Final = (48, 120, 300)  # and at most: 190 m, so that the clearing round it reaches the shore (lots.py). Or else half a kilometre, or a walk: a lake no higher than the sea has a swamp all round it
GRASS: Final = 480  # quads: as far as one would go for a rabbit
CLIMB: Final = 15  # metres up to the lowest grass count as much as one that the ground before the door is uneven

OVER: Final = (20, 40, 80)  # metres that a door lies over the lake at most, likewise
FEW: Final = 10  # of those spots, for what need not be known so closely

type Yes = npt.NDArray[np.bool_]


class Lake(NamedTuple):
    """In quads from the corner of the face, and how high it stands, in metres."""

    x: int
    y: int
    wide: int
    level: int


class Shore(NamedTuple):
    worth: float
    x: int
    y: int
    lake: Lake


def _lakes(seed: int, names: list[rivers.Name]) -> list[Lake]:
    """All great lakes of these countries."""
    with ThreadPoolExecutor(HANDS, "valleys") as hands:
        found = [each.result() for each in [hands.submit(rivers.country, *name) for name in names]]
    return [Lake(int(x), int(y), int(wide), int(level) // M) for each in found for x, y, wide, level in each.rows[each.rows[:, 14] == 1][:, [0, 1, 4, 6]].tolist()]


def _wall(seed: int, lake: Lake) -> int:
    """What nine tenths of the mountains round it reach at least, in metres over the water."""
    way, far = np.linspace(0, math.tau, WAYS, endpoint=False)[:, None], np.geomspace(*FAR, 60)
    x, y = (np.clip(at, 0, FACE_QUADS).astype(np.int64) for at in (lake.x + np.cos(way) * far, lake.y + np.sin(way) * far))
    tops = np.sort(grow(seed, x, y, 48, wet=False).height.max(axis=1))
    return int(tops[WAYS // 10]) // M - lake.level


def _share(those: Yes, wide: int) -> npt.NDArray[np.float64]:
    """How much of the square so wide round each spot they make up. Those at the edge have no such square."""
    some = np.pad(those.astype(np.float64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    out: npt.NDArray[np.float64] = (some[wide:, wide:] - some[:-wide, wide:] - some[wide:, :-wide] + some[:-wide, :-wide]) / wide / wide
    return out


def _shores(seed: int, lake: Lake) -> list[Shore]:
    """Where beside this lake homes would stand best, and what each place is worth: room for them, times the walls."""
    wall = _wall(seed, lake)
    if wall < LOW:
        return []
    many = (lake.wide * 3 // 2) // STEP + ROUND
    at = np.arange(-many, many + 1, dtype=np.int64) * STEP
    x, y = np.meshgrid(lake.x + at, lake.y + at)
    land = grow(seed, x, y, STEP, wet=WHOLE)
    wet = land.water > land.height
    good = ~wet & (land.mountain == 0) & (land.ravine == 0) & (land.height > land.water + 4 * M) & (land.humidity > DRY)
    green, half, near = good & _green(land), ROUND // 2, 2 * SHORE + 1
    inner = slice(half, -half)
    beside = np.pad(_share(_of(lake, land), near), SHORE)[inner, inner] > 0
    room = np.where(green[inner, inner] & beside, _share(good, ROUND), 0.0)
    out: list[Shore] = []
    while len(out) < TRIES:
        j, i = divmod(int(room.argmax()), room.shape[1])
        if room[j, i] < ROOM[0]:
            break
        out.append(Shore(min(float(room[j, i]), ROOM[1]) * min(wall, HIGH), int(x[inner, inner][j, i]), int(y[inner, inner][j, i]), lake))
        room[max(j - APART, 0) : j + APART + 1, max(i - APART, 0) : i + APART + 1] = 0.0
    return out


def _green(land: Land) -> Yes:
    """Grass, or a forest. Beside a river or its lake it is mostly that: the water makes it so."""
    return np.array(np.isin(kinds(land), (KINDS["Grassland"], KINDS["Forest"])), dtype=np.bool_)


def _of(lake: Lake, land: Land) -> Yes:
    """Where its water stands, and no other."""
    return np.array((land.water > land.height) & (abs(land.water // M - lake.level) <= 1) & (land.water & 1 == 0), dtype=np.bool_)


def way_out(seed: int, lake: Lake) -> int:
    """How far above the water the lowest way out of here lies, in metres."""
    at = np.arange(ACROSS, dtype=np.int64) - ACROSS // 2
    x, y = np.meshgrid(lake.x + at * STEP, lake.y + at * STEP, indexing="ij")
    with ThreadPoolExecutor(HANDS, "valleys") as hands:
        lands = [each.result() for each in [hands.submit(grow, seed, x[row : row + 25], y[row : row + 25], STEP, CUT) for row in range(0, ACROSS, 25)]]
    height = np.maximum(np.concatenate([np.maximum(each.height, each.water) for each in lands]), 0)
    middle = np.array([ACROSS // 2 * ACROSS + ACROSS // 2], dtype=np.int64)
    _, level, _ = rivers.drained(height, np.zeros(height.shape, dtype=np.bool_), ACROSS * ACROSS, middle)
    edge = np.ones(height.shape, dtype=np.bool_)
    edge[1:-1, 1:-1] = False
    return int(level[edge.ravel()].min()) // M - lake.level


def _door(seed: int, x: int, y: int, lake: Lake, go: int = 0) -> tuple[int, int] | None:
    """The best spot near there to come into the world. `go`: which of SEES it may be."""
    at = np.arange(-DOORS, DOORS + 1, NEAR, dtype=np.int64)
    qx, qy = np.meshgrid(x + at, y + at)
    land = grow(seed, qx, qy, NEAR, wet=WHOLE)
    wet = land.water > land.height
    wild = (land.mountain > 0) | (land.ravine > 0)
    most = GRASS // NEAR  # no spot nearer to the edge than this is asked about
    inner = slice(most, -most)

    def within(those: Yes, far: int) -> Yes:
        """Is any of those as near as that, in quads?"""
        reach = far // NEAR
        return np.asarray(np.pad(_share(those, 2 * reach + 1), reach)[inner, inner] > 1e-9, dtype=np.bool_)

    fine = (_green(land) & (land.height < (lake.level + OVER[go]) * M))[inner, inner] & within(_of(lake, land), SEES[go]) & ~within(wet, STEPS) & ~within(wild, CALM[go])
    fine &= shares(seed, qx, qy, land.humidity)[inner, inner, WINTER] == 0  # nobody begins in the snow
    if not fine.any():
        return None
    some, far = slice(None, None, FEW), most // FEW
    grass = np.where((kinds(land) == KINDS["Grassland"]) & ~wet, land.height - land.height[inner, inner][fine].min(), 1000 * M)[some, some]
    climb = np.lib.stride_tricks.sliding_window_view(grass, (2 * far + 1, 2 * far + 1)).min(axis=(2, 3)).repeat(FEW, 0).repeat(FEW, 1)[: fine.shape[0], : fine.shape[1]]
    wide = EVEN // NEAR | 1
    seen = np.lib.stride_tricks.sliding_window_view(land.height[most - wide // 2 : wide // 2 - most, most - wide // 2 : wide // 2 - most], (wide, wide))
    cost: I64 = np.where(fine, np.ptp(seen, axis=(2, 3)) + climb // CLIMB, np.iinfo(np.int64).max)
    order: list[int] = np.argsort(cost, axis=None, kind="stable")[: min(int(fine.sum()), 400) : 20].tolist()
    for best in order:
        j, i = divmod(best, cost.shape[1])
        door = int(qx[0, most + i]) << QUAD_BITS, int(qy[most + j, 0]) << QUAD_BITS
        if ruins.site(seed, *door) is None:
            return door
    return None


def find(seed: int) -> Start | None:
    """The best valley to begin in near the middle of the first face, if there is one. Takes half a minute and more: see `valley`."""
    if compiles := bluffs.ready():
        compiles.join()
    middle, best, outs = FACE_QUADS // rivers.COUNTRY // 2, list[Shore](), dict[Lake, int]()
    for out in range(0, WIDEST, 2):
        names = [(seed, 0, i, j) for i in range(middle - out - 2, middle + out + 2) for j in range(middle - out - 2, middle + out + 2)
                 if out == 0 or max(abs(2 * (i - middle) + 1), abs(2 * (j - middle) + 1)) > 2 * out]
        with ThreadPoolExecutor(HANDS, "valleys") as hands:
            best += [each for some in [hands.submit(_shores, seed, lake) for lake in _lakes(seed, names)] for each in some.result()]
        best.sort(key=lambda each: (-each.worth, each.x, each.y))
        last = out + 2 >= WIDEST
        for go in range(len(SEES) if last else 1):
            for one in best:
                if not last and one.worth < ENOUGH:
                    break
                if one.lake not in outs:
                    outs[one.lake] = way_out(seed, one.lake)
                if outs[one.lake] >= CLOSED and (door := _door(seed, one.x, one.y, one.lake, go)):
                    return Start(called(seed, NAMED), *door, rings(seed, *door))
    return None


def valley(seed: int, folder: Path | None = None) -> Start:
    """The same, looked up if it came with the game or was found on this machine before. Where the land has none, it is the first of the six."""
    had = kept(seed, folder, 1, KIND, RULE)
    if had is None:
        had = (find(seed) or starts(seed, folder)[0],)
        if folder:
            keep(seed, had, folder, KIND, RULE)
    return had[0]


@cache
def places(seed: int, folder: Path | None = None) -> tuple[Start, ...]:
    """Everywhere that one may begin: the six, and then the valley."""
    return *starts(seed, folder), valley(seed, folder)


def told(seed: int, folder: Path | None, commons: tuple[tuple[int, int], ...]) -> tuple[Start, ...]:
    """Where people begin in a world that has these. In one of our own that is anywhere."""
    every = places(seed, folder)
    return tuple(each for at in commons for each in every if (each.x, each.y) == at) or every
