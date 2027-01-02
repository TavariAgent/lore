"""The mesh layer: how high is the ground, exactly, under any point?

It answers from the same corner heights and the same two triangles per quad that
the GPU draws, in integers. What you see is what you stand on, and a server
without a GPU gets the same answer.
"""

from functools import lru_cache, partial
from threading import Lock
from typing import TYPE_CHECKING, Final

import numpy as np

from . import grass, lots, terrain, veins
from .air import LAKES_KEEP_ICE, mean
from .biomes import COLD_BITS, in_season, name_at, pack
from .bluffs import AROUND, STANDS, TAKEN, Hewn, Shell, Told, hew, shell, tell
from .cells import CELL_BITS
from .caves import Caves, those_of
from .changes import Changes
from .field import Field, Job
from .plants import girth, CELL_BITS as PLANT_BITS, CLIFFS, KINDS, ORES, PLACES, PLOT_BITS, Name, Plant, Plot, plot
from .kept import Kept
from .planet import apart, home
from .ring import LOCAL_BITS, QUAD_BITS, QUADS_PER_TILE, STEPS_PER_M
from .runner import Runner, job
from .seasons import CHILL, WINTER, season
from .terrain import FROZEN, SEA_LEVEL
from .works import Deed, Grant, Lot, Mark, Rest, Taken, Work, Works, looks_the_same

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

_LOCAL: Final = (1 << QUAD_BITS) - 1

_SIDE: Final = QUADS_PER_TILE + 1

COMMONS: Final = 40 * STEPS_PER_M  # round each place where newcomers arrive
HAVEN: Final = 100 * STEPS_PER_M  # and this near them nobody is hurt by another, nothing new comes for anyone, and whoever falls keeps their things
BASE: Final = 40 * STEPS_PER_M  # how far round a sleeper what they built counts as their home
STEP_UP: Final = 6 * STEPS_PER_M // 10  # a walker climbs a broken cell this tall
TALL: Final = 18 * STEPS_PER_M // 10
_GIRTH: Final = 4 * STEPS_PER_M // 10
_STOUT: Final = 6 * STEPS_PER_M  # no trunk or rock reaches farther than this from its foot

_WARM_BELOW: Final = 300 * STEPS_PER_M  # no water this low is ever cold enough to freeze
# From how high up water is frozen, by how humid the land is. The screen goes by this too.
FROZEN_FROM: Final = np.array([next(z for z in range(_WARM_BELOW, 1 << 30, 8 * STEPS_PER_M) if mean(humid, z) < LAKES_KEEP_ICE) for humid in range(256)], dtype=np.int64)
_FROM: Final[list[int]] = FROZEN_FROM.tolist()

_WIDELY: Final = 19  # 512 m
_ORES: Final = {name for name, *_ in ORES}
_SHELLS: Final = 1024  # patches of a cliff whose rock is kept. Each takes some 16 KB
_AHEAD: Final = 2  # of them are asked for at once. Saying what one is made of takes most of a millisecond, often on the thread that draws
_AIRY: Final = 60 * STEPS_PER_M  # and for nobody this far over the land
_ROUND: Final = sorted(((a, b) for a in range(-2, 3) for b in range(-2, 3)), key=lambda at: at[0] ** 2 + at[1] ** 2)
_FELT: Final = AROUND + 2  # so many patches off something that changes may still matter to one
_HIGH: Final = 1500 * STEPS_PER_M  # more than any slope climbs over that

type Corners = tuple[int, int, int, int]  # (0,0) (1,0) (0,1) (1,1)


def on_triangles(corners: Corners, u: int, v: int) -> int:
    """Height inside a quad. The fold runs from corner (0,0) to corner (1,1)."""
    h00, h10, h01, h11 = corners
    if u >= v:
        rise = (h10 - h00) * u + (h11 - h10) * v
    else:
        rise = (h01 - h00) * v + (h11 - h01) * u
    return h00 + (rise >> QUAD_BITS)


def _corner(x: int, y: int) -> int:
    """Where a position's quad starts in its tile's list of corners."""
    qx, qy = x >> QUAD_BITS & QUADS_PER_TILE - 1, y >> QUAD_BITS & QUADS_PER_TILE - 1
    return qy * _SIDE + qx


@lru_cache(maxsize=2)
def _nature(seed: int) -> "Ground":
    return Ground(seed, caves=those_of(seed))


class Ground:
    """Heights for one seed. Works out a whole tile at a time and remembers it.

    Places may be named from a neighbouring face; every question finds their home first.
    `walls` builds what can be seen of the holes; leave it out where nobody looks.
    """

    def __init__(self, seed: int, walls: Runner[Job] | None = None, caves: Caves | None = None, hewers: Runner[Hewn] | None = None) -> None:
        self.seed = seed
        self.field = Field(seed, walls, caves)
        self._tile = lru_cache(maxsize=1024)(self._read)
        self._current = lru_cache(maxsize=4096)(partial(terrain.current, seed))
        self._glance = lru_cache(maxsize=4096)(self._look_down)
        self._plot: Kept[tuple[int, int], Plot] = Kept(lambda at: plot(seed, *at), 1024)
        self._veins: Kept[tuple[int, int], Plot] = Kept(lambda at: veins.plot(seed, self.field, self.height, *at), 512)
        self._lush = lru_cache(maxsize=32768)(partial(grass.lush, self))
        self._stems = lru_cache(maxsize=16384)(self._stout)
        self._cliff = lru_cache(maxsize=65536)(self._find_cliff)
        self._cliffy = lru_cache(maxsize=32768)(self._is_cliff)
        self._shells: dict[tuple[int, int], tuple[bytes, bool, Shell | None]] = {}  # by patch: of what it was made, whether that still holds, and the rock
        self._looked = 0, 0
        self._hewers, self._hewn = hewers, set[tuple[int, int]]()  # who works rock out aside, and which patches they are at
        self.works = Works()
        self.taken: set[Name] = set()  # what grew here and does not any more
        self.log = Changes()  # deeds done and where, for whoever draws them
        self._writing = Lock()  # one at a time
        self.resting: dict[int, Rest] = {}  # whose walls are tougher just now, by mark
        self.commons: tuple[tuple[int, int], ...] = ()  # where newcomers arrive, on a server for others. Nobody digs or builds there
        self.lots = lots.Lots()  # and who has which land round those

    @property
    def changes(self) -> int:
        """How many deeds have changed how the land looks."""
        return self.log.count

    def twin(self, hewers: Runner[Hewn] | None = None) -> "Ground":
        """The same land and caves with its own digging. Nature is worked out once for both."""
        other = Ground(self.seed, caves=self.field.caves, hewers=hewers)
        other._tile, other._plot, other._veins, other._lush, other._stems = self._tile, self._plot, self._veins, self._lush, self._stems
        other._cliff, other._cliffy = self._cliff, self._cliffy
        return other

    def __reduce__(self) -> "tuple[Callable[[int], Ground], tuple[int]]":
        """Sent to somebody who works elsewhere, it is the land as nature made it, and they have that already."""
        return _nature, (self.seed,)

    def _read(self, tile_x: int, tile_y: int) -> tuple[list[int], list[int], list[int] | None]:
        along = np.arange(_SIDE, dtype=np.int64)
        x, y = np.meshgrid(tile_x * QUADS_PER_TILE + along, tile_y * QUADS_PER_TILE + along)
        land = terrain.grow(self.seed, x, y)
        heights: list[int] = land.height.ravel().tolist()
        climate: list[int] = pack(land).ravel().tolist()
        water: list[int] | None = land.water.ravel().tolist() if land.water.any() else None
        return heights, climate, water

    def shared(self, x: int, y: int) -> bool:
        """Is this everyone's, so that nobody may wall it in or dig it away?"""
        return any(max(map(abs, apart(*each, x, y))) < COMMONS for each in self.commons)

    def haven(self, x: int, y: int) -> bool:
        """Is this near enough to a start to be safe? Both sides know the starts, so they agree on it."""
        return any(max(map(abs, apart(*each, x, y))) < HAVEN for each in self.commons)

    def furnish(self, lot: Lot) -> None:
        """Put up what a home begins with, but for what somebody changed or took away."""
        pieces = self.lots.put_up[lot.key] = lots.begun(self, lot)
        for number, work in pieces.items():
            if number not in self.lots.gone and number not in self.works.all:
                self.works.put(number, work)
        self.log.note()

    def furnish_near(self, x: int, y: int) -> None:
        """The same for every home round here where that was not done yet. A server knows them all, and a player only what they can get to."""
        if len(self.lots.put_up) < len(self.lots.all):
            for lot in lots.near(self, x, y):
                self.furnish(lot)

    def _grant(self, now: Lot | None, was: Lot | None) -> None:
        """Land changes hands. A home that nobody has any more goes, as far as it is as it was."""
        if was is not None and (now is None or now.key != was.key):
            for number, work in self.lots.put_up.pop(was.key, {}).items():
                if self.works.all.get(number) == work:
                    self.works.put(number, None)
        self.lots.put(now, was)

    def height(self, x: int, y: int) -> int:
        """Ground height in steps, at a position in steps. The seabed counts as ground."""
        x, y, _ = home(x, y)
        heights, _, _ = self._tile(x >> LOCAL_BITS, y >> LOCAL_BITS)
        at = _corner(x, y)
        corners = heights[at], heights[at + 1], heights[at + _SIDE], heights[at + _SIDE + 1]
        return on_triangles(corners, x & _LOCAL, y & _LOCAL)

    def top(self, x: int, y: int) -> int:
        """The first thing met on the way down: ground, or water."""
        return max(self.height(x, y), self.water(x, y))

    def water(self, x: int, y: int) -> int:
        """How high water stands here: a lake's own level, or the sea's. It shows only where the ground is lower."""
        x, y, _ = home(x, y)
        _, _, water = self._tile(x >> LOCAL_BITS, y >> LOCAL_BITS)
        if water is None:
            return SEA_LEVEL
        at = _corner(x, y)
        corners = water[at], water[at + 1], water[at + _SIDE], water[at + _SIDE + 1]
        return max(corners) if corners[0] == corners[3] or not all(corners) else on_triangles(corners, x & _LOCAL, y & _LOCAL)  # a river slopes

    def runs(self, x: int, y: int) -> bool:
        """Is that water of a river?"""
        x, y, _ = home(x, y)
        _, _, water = self._tile(x >> LOCAL_BITS, y >> LOCAL_BITS)
        if water is None:
            return False
        at = _corner(x, y)
        return max(water[at], water[at + 1], water[at + _SIDE], water[at + _SIDE + 1]) % 2 == 1

    def current(self, x: int, y: int) -> tuple[int, int]:
        """Where the water here carries one, in steps a second."""
        if not self.runs(x, y):
            return 0, 0
        x, y, _ = home(x, y)
        return self._current(x >> QUAD_BITS, y >> QUAD_BITS)

    def frozen(self, x: int, y: int) -> bool:
        """Is this water ice? Lakes go by how warm their place usually is, so everyone agrees on it and nobody has to be told."""
        level = self.water(x, y)
        if level > SEA_LEVEL and self.runs(x, y):
            return False
        climate = self._climate(x, y)
        if climate >> COLD_BITS and self.ashen(x, y):
            return False
        return climate >> COLD_BITS >= FROZEN or level > _WARM_BELOW and level >= _FROM[climate & 0xFF] or level > SEA_LEVEL and self.winter(x, y) >= 128

    def solid(self, x: int, y: int, z: int) -> bool:
        """Ground, the rock of a cliff, or something built."""
        return self.earth(x, y, z) or self.rock(x, y, z) or self.works.at(x, y, z, solid=True) is not None

    def earth(self, x: int, y: int, z: int) -> bool:
        return z < self.height(x, y) and not self.field.gone(x, y, z)

    def broken(self, x: int, y: int) -> bool:
        """Near a hole, where the simple surface is no longer the whole answer."""
        return self.field.woken(x, y)

    def known(self, x: int, y: int, reach: int = 0) -> bool:
        """Can all that hangs on caves be asked here, and up to `reach` to every side, without waiting for it? Whoever only draws asks this first, and if not,
        draws it a little later: from then on it is being worked out. Bodies, tools and servers just ask. `reach` is half a kilometre at most."""
        return self.field.known(x, y, reach)

    def seems(self, x: int, y: int, z: int) -> int:
        """`footing` for whoever only draws: the simple surface, as long as nothing else is known."""
        return self.footing(x, y, z, waits=False) if self.known(x, y, STEPS_PER_M) else self.height(x, y)

    def footing(self, x: int, y: int, z: int, waits: bool = True) -> int:
        """What feet at height z stand on: the first floor below, or the top of the wall they
        are in. Untouched ground answers with its surface at once. Who does not wait goes without the blocks of a cliff, as long as nobody knows them."""
        built = self.works.floor(x, y, z, STEP_UP, _GIRTH) if self.works.all else None
        under = self._under(x, y, z)
        block = self._block(x, y, z, waits)
        return max(under, *(each for each in (built, block) if each is not None)) if built is not None or block is not None else under

    def stand(self, x: int, y: int, z: int) -> int | None:
        """What something that does not swim walks on here: a floor, or ice. Nothing where there is only water."""
        floor, water = self.footing(x, y, z), self.water(x, y)
        return floor if floor > water else water if z >= water - STEP_UP and self.frozen(x, y) else None

    def soil(self, x: int, y: int, z: int, dug: bool) -> int:
        """The top of the ground alone at this spot: the simple surface, or if somebody dug here, the floor below z. For whoever draws."""
        return self._floor(x, y, z) if dug else self.height(x, y)

    def _under(self, x: int, y: int, z: int) -> int:
        """The same, of ground alone."""
        if not self.broken(x, y):
            return self.height(x, y)
        here = self._floor(x, y, z)
        if here == self.height(x, y):  # whole ground underfoot is as it always was, whatever has been dug beside it
            return here
        return max(here, *(self._floor(x + dx, y + dy, z) for dx, dy in ((_GIRTH, 0), (-_GIRTH, 0), (0, _GIRTH), (0, -_GIRTH))))

    def _floor(self, x: int, y: int, z: int) -> int:
        surface = self.height(x, y)
        most = surface - 1 >> CELL_BITS  # the highest cell with any ground in it
        cell = min(z + STEP_UP >> CELL_BITS, most)
        edge, gone = self.field.rim(x, y, cell, most)
        return min((edge if gone else edge + 1) << CELL_BITS, surface)

    def fits(self, x: int, y: int, z: int) -> bool:
        """Is there room for a head here?"""
        # The sky is asked about far more often than caves are, and caves are slow to answer.
        if self.rock(x, y, z + TALL):
            return False
        return z + TALL >= self.height(x, y) or not self.broken(x, y) or not self.earth(x, y, z + TALL)

    # The rock of cliffs. It stands on the land and is no part of it, so `height` and `earth` know nothing of it.

    def told(self, across: int, along: int, many: int) -> Told:
        """What makes the rock of so many patches of 8 m each way: see bluffs.py."""
        out, ores, rocks = np.zeros((many, many), dtype=np.int64), list[tuple[int, int]](), list[tuple[int, ...]]()
        for i in range(across - 1, across + many + 1):
            for j in range(along - 1, along + many + 1):
                for plant in self._cliff((i, j)):
                    name, there = KINDS[plant.kind].name, self.stands(plant)
                    if name == CLIFFS[0]:
                        if 0 <= i - across < many and 0 <= j - along < many:
                            out[i - across, j - along] = STANDS if there else TAKEN
                    elif there and name in CLIFFS:
                        rocks.append((plant.x, plant.y, plant.z, plant.kind, plant.shape, plant.turn))
                    elif there:
                        ores.append((plant.x, plant.y))
        return tell(out, np.array(ores, dtype=np.int64).reshape(-1, 2), np.array(rocks, dtype=np.int64).reshape(-1, 6), (across, along), self.covered)

    def covered(self, x: int, y: int) -> bool:
        """Is this a place that no rock may run over from beside it?"""
        return self.broken(x, y) or bool(self.lots.all) and self.lots.yard(x, y)

    def _find_cliff(self, patch: tuple[int, int]) -> tuple[Plant, ...]:
        """What nature put there of a cliff, and the ore on it."""
        i, j = patch
        x, y = i << PLANT_BITS, j << PLANT_BITS
        if home(x, y)[:2] != (x, y):
            return ()  # on the next face: it is there once we are
        here = self.grown(i >> PLOT_BITS - PLANT_BITS, j >> PLOT_BITS - PLANT_BITS)
        found = (here.get((i, j, place)) for place in range(3))
        return tuple(plant for plant in found if plant and (KINDS[plant.kind].name in CLIFFS or KINDS[plant.kind].name in _ORES))

    def _is_cliff(self, patch: tuple[int, int]) -> bool:
        """Could any of its rock reach here?"""
        i, j = patch
        return any(KINDS[plant.kind].name in CLIFFS for a in range(-AROUND, AROUND + 1) for b in range(-AROUND, AROUND + 1) for plant in self._cliff((i + a, j + b)))

    def shell(self, i: int, j: int, waits: bool = True) -> Shell | None:
        """The rock on this patch as it is now, if there is any. Where it has changed, and somebody else can work it out, the old one holds until they have."""
        if not self._cliffy((i, j)):
            return None
        self._look_again()
        had = self._shells.get((i, j))
        if had and (had[1] or (i, j) in self._hewn):
            return had[2]
        if had is None and not waits and (i, j) in self._hewn:
            return None
        begun = self.log.count, self.field.log.count
        told = self.told(i - AROUND, j - AROUND, 1 + 2 * AROUND)
        key = b"|".join(each.tobytes() for each in told)
        if had and had[0] == key:
            return self.learn_rock((i, j), key, had[2], begun == (self.log.count, self.field.log.count))
        if self._hewers is not None and (had or not waits):
            self._hewn.add((i, j))
            self._hewers.submit(partial(hew, self.seed, (i, j), key, told))
            return had[2] if had else None
        return self.learn_rock((i, j), key, shell(self.seed, i, j, told), begun == (self.log.count, self.field.log.count))

    def learn_rock(self, patch: tuple[int, int], key: bytes, made: Shell | None, sure: bool = False) -> Shell | None:
        """Somebody has worked it out, from that. Unless they are `sure`, whoever asks first looks whether it still is so."""
        self._shells.pop(patch, None)
        self._shells[patch] = key, sure, made
        while len(self._shells) > _SHELLS:
            del self._shells[next(iter(self._shells))]
        return made

    def rock_ahead(self, x: int, y: int, z: int) -> None:
        """Have the rock round somebody worked out before they get there, the nearest first and a few at a time."""
        if self._hewers is None or abs(z - self.height(x, y)) > _AIRY:
            return
        x, y, _ = home(x, y)
        asked = 0
        for a, b in _ROUND:
            patch = (x >> PLANT_BITS) + a, (y >> PLANT_BITS) + b
            if patch not in self._shells and patch not in self._hewn and self._cliffy(patch):
                self.shell(*patch, waits=False)
                asked += 1
                if asked == _AHEAD:
                    return

    def _look_again(self) -> None:
        """Take in what was worked out. And where something was taken, dug or settled, the rock may be another."""
        if self._hewn and self._hewers is not None:
            for patch, key, made in self._hewers.drain():
                self._hewn.discard(patch)
                self.learn_rock(patch, key, made)
        now = self.log.count, self.field.log.count
        if now == self._looked:
            return
        places = self.log.since(self._looked[0]), self.field.log.since(self._looked[1])
        if places[0] is None or places[1] is None:
            self._shells = {patch: (key, False, made) for patch, (key, _, made) in self._shells.items()}
        else:
            for x, y in places[0] + places[1]:
                x, y, _ = home(x, y)
                for i in range((x >> PLANT_BITS) - _FELT, (x >> PLANT_BITS) + _FELT + 1):
                    for j in range((y >> PLANT_BITS) - _FELT, (y >> PLANT_BITS) + _FELT + 1):
                        if (had := self._shells.get((i, j))):
                            self._shells[i, j] = had[0], False, had[2]
        self._looked = now

    def _rocks(self, x: int, y: int, girth: int, waits: bool = True) -> Iterator[tuple[int, int, Shell]]:
        """The rock under a body, and where it is in that."""
        x, y, _ = home(x, y)
        for i in range(x - girth >> PLANT_BITS, (x + girth >> PLANT_BITS) + 1):
            for j in range(y - girth >> PLANT_BITS, (y + girth >> PLANT_BITS) + 1):
                if (made := self.shell(i, j, waits)):
                    yield x, y, made

    def rock(self, x: int, y: int, z: int, girth: int = 0, tall: int = 0) -> bool:
        """Is there rock of a cliff here, over the land?"""
        if z + tall < self.height(x, y):
            return False  # and nobody down in a mine has it worked out
        return any(made.any((at_x - girth, at_x + girth), (at_y - girth, at_y + girth), (z, z + tall)) for at_x, at_y, made in self._rocks(x, y, girth))

    def within(self, x: int, y: int, z: int) -> bool:
        """Is the middle of a body with its feet at z in the rock of a cliff?"""
        return self.rock(x, y, z + STEP_UP, 0, TALL - STEP_UP)

    def _block(self, x: int, y: int, z: int, waits: bool) -> int | None:
        """The top of the block that holds feet at z, if one does."""
        x, y, _ = home(x, y)
        if not self._cliffy((x >> PLANT_BITS, y >> PLANT_BITS)) or z + STEP_UP < (land := self.height(x, y)):
            return None
        best = None
        for dx, dy in ((0, 0), (_GIRTH, 0), (-_GIRTH, 0), (0, _GIRTH), (0, -_GIRTH)):
            made = self.shell(x + dx >> PLANT_BITS, y + dy >> PLANT_BITS, waits)
            top = made.floor(x + dx, y + dy, z + STEP_UP, not dx and not dy) if made else None
            if top is not None and top > max(land, best or land) and (not (dx or dy) or top > self.height(x + dx, y + dy)):
                best = top
        return best

    def patch_of(self, x: int, y: int, z: int) -> Plant | None:
        """Whose rock this is: of one that juts out, or else of the nearest patch that stands."""
        x, y, _ = home(x, y)
        i, j = x >> PLANT_BITS, y >> PLANT_BITS
        near = [plant for a in range(-1, 2) for b in range(-1, 2) for plant in self._cliff((i + a, j + b)) if KINDS[plant.kind].name in CLIFFS and self.stands(plant)]

        def off(plant: Plant) -> tuple[int, int]:
            half = girth(plant)
            away = max(abs(plant.x - x) - half, abs(plant.y - y) - half, 0)
            if plant.stems and z > plant.z + max(tall for *_, tall in plant.stems) + STEPS_PER_M // 2:
                away = max(away, STEPS_PER_M)
            return away, 0 if plant.stems else 1
        return min(near, key=off, default=None)

    def grown(self, across: int, along: int) -> Plot:
        """What nature put on a plot, whatever became of it since."""
        return self._plot((across, along))

    def stands(self, plant: Plant) -> bool:
        """Is it still there? It may be taken, or have had the ground dug from under it."""
        if plant.root is not None:
            return plant.name not in self.taken and not self.field.gone(*plant.root)
        if self._cleared(plant):
            return False
        if plant.name in self.taken or self.broken(plant.x, plant.y) and self.field.gone(plant.x, plant.y, plant.z - STEPS_PER_M // 4):
            return False
        return KINDS[plant.kind].name not in CLIFFS or not self._mouth(plant)

    def _cleared(self, plant: Plant) -> bool:
        """Does it give way to somebody's yard, or a tree to the clearing at a start?"""
        lots = self.lots
        return bool(lots.all) and lots.yard(plant.x, plant.y) or bool(lots.cleared) and plant.is_tree and lots.glade(plant.x, plant.y)

    def _mouth(self, plant: Plant) -> bool:
        """Would this rock hang over a hole, like the way into a cave or a mine? It is not to close one."""
        half = girth(plant)
        corners = ((home(plant.x + i, plant.y + j)[:2]) for i in (-half, 0, half) for j in (-half, 0, half))
        return any(self.broken(x, y) and self.field.gone(x, y, self.height(x, y) - STEPS_PER_M // 4) for x, y in corners)

    def plants_near(self, x: int, y: int, reach: int) -> list[Plant]:
        """Everything that stands with its foot this near."""
        x, y, _ = home(x, y)
        found: list[Plant] = []
        for i in range(x - reach >> PLANT_BITS, (x + reach >> PLANT_BITS) + 1):
            for j in range(y - reach >> PLANT_BITS, (y + reach >> PLANT_BITS) + 1):
                here = self.grown(i >> PLOT_BITS - PLANT_BITS, j >> PLOT_BITS - PLANT_BITS)
                for place in range(3):
                    plant = here.get((i, j, place))
                    if plant and max(abs(plant.x - x), abs(plant.y - y)) <= reach and self.stands(plant):
                        found.append(plant)
        return found

    def veins(self, across: int, along: int) -> Plot:
        """What shows in the walls of the caves and mines under a plot."""
        return self._veins((across, along))

    def learn(self, across: int, along: int, grown: Plot | None = None, veins: Plot | None = None) -> None:
        """Take in what somebody else has found on a plot, or under it."""
        for kept, found in ((self._plot, grown), (self._veins, veins)):
            if found is not None:
                kept.put((across, along), found)

    def mapped(self, x: int, y: int, reach: int) -> bool:
        """Is it known what lies in the walls round here? Where somebody draws, a job sees to that (view/woods.py), and one waits for it. Everywhere else it always counts as
        known, and whoever asks works it out. Only what lies on this face is waited for: there are no caves near its edges."""
        if not self.field.caves.drawn:
            return True
        x, y, _ = home(x, y)
        near = {(x + dx, y + dy) for dx in (-reach, reach) for dy in (-reach, reach)}
        return not self._veins.lacking({(at_x >> PLOT_BITS, at_y >> PLOT_BITS) for at_x, at_y in near if home(at_x, at_y)[:2] == (at_x, at_y)})

    def meddled(self, plant: Plant) -> bool:
        """Was it taken, or was anything dug in its column? If not, it stands or hangs as it always did."""
        return plant.name in self.taken or self._cleared(plant) or self.field.dug(*(plant.root or (plant.x, plant.y))[:2])

    def veins_near(self, x: int, y: int, z: int, reach: int) -> list[Plant]:
        """Those within reach of somebody underground."""
        if z > self.height(x, y) - STEPS_PER_M or not self.field.woken(x, y):
            return []
        x, y, _ = home(x, y)
        plots = {(at_x >> PLOT_BITS, at_y >> PLOT_BITS) for at_x in (x - reach, x + reach) for at_y in (y - reach, y + reach)}
        return [plant for plot in sorted(plots) for plant in self.veins(*plot).values()
                if max(abs(plant.x - x), abs(plant.y - y), abs(plant.z - z)) <= reach + STEPS_PER_M and self.stands(plant)]

    def plant(self, across: int, along: int, place: int) -> Plant | None:
        """The one by this name, whether or not it still stands."""
        if place < 0:  # mown grass: taken like a plant, but no plant has this name
            return None
        if place >= PLACES:
            return veins.vein(self.seed, self.field, self.height, across, along, place - PLACES)
        return self.grown(across >> PLOT_BITS - PLANT_BITS, along >> PLOT_BITS - PLANT_BITS).get((across, along, place))

    def apply(self, deed: Deed) -> None:
        with self._writing:
            self._apply(deed)

    def _note(self, deed: Deed, was: Work | None) -> None:
        """Say where something looks different now. What is pulled about is drawn by itself and changes nothing round it, nor does what somebody puts into a chest,
        and how tough a wall is can't be seen."""
        if isinstance(deed, Taken):
            bits = grass.BITS if deed.place == grass.PLACE else PLANT_BITS
            self.log.note(((deed.x << bits) + (1 << bits - 1), (deed.y << bits) + (1 << bits - 1)))
        elif isinstance(deed, Mark):
            now = self.works.all.get(deed.number)
            if was == now or was and now and looks_the_same(was, now):
                return
            self.log.note(*((each.x, each.y) for each in (was, now) if each is not None))
        elif isinstance(deed, Grant):
            self.log.note()

    def _apply(self, deed: Deed) -> None:
        was = self.works.all.get(deed.number) if isinstance(deed, Mark) else None
        if isinstance(deed, Mark):
            self.works.put(deed.number, deed.now)
            if deed.now is None and len(self.lots.put_up) < len(self.lots.all):  # it may be of a home that is not put up here
                self.lots.gone.add(deed.number)
        elif isinstance(deed, Grant):
            self._grant(deed.now, deed.was)
        elif isinstance(deed, Rest):
            self.resting.pop(deed.owner, None)
            if deed.percent:
                self.resting[deed.owner] = deed
        elif deed.back:
            self.taken.discard((deed.x, deed.y, deed.place))
        else:
            self.taken.add((deed.x, deed.y, deed.place))
        self._note(deed, was)

    def withstood(self, work: Work, harm: int) -> int:
        """How much harm a piece takes of some: less while its builder is at rest beside it. See sleepers.py."""
        rest = self.resting.get(work.owner)
        if rest is None or max(map(abs, apart(rest.x, rest.y, work.x, work.y))) > BASE:
            return harm
        return max(harm * 100 // (100 + rest.percent), 1)

    def undo(self, deed: Deed) -> None:
        """Take a deed back, unless something else has happened there since."""
        with self._writing:
            self._undo(deed)

    def _undo(self, deed: Deed) -> None:
        was = self.works.all.get(deed.number) if isinstance(deed, Mark) else None
        if isinstance(deed, Mark):
            if self.works.all.get(deed.number) == deed.now:
                self.works.put(deed.number, deed.was)
                if deed.was is not None:
                    self.lots.gone.discard(deed.number)
        elif isinstance(deed, Grant):
            if deed.now is None or self.lots.all.get(deed.now.key) == deed.now:
                self._grant(deed.was, deed.now)
        elif isinstance(deed, Taken) and not deed.back:
            self.taken.discard((deed.x, deed.y, deed.place))
        self._note(deed, was)

    def grass(self, i: int, j: int) -> int:
        """How much grass stands on a patch of 2 m, of 255. See grass.py."""
        much = self._lush(i, j)
        if not much or (i, j, grass.PLACE) in self.taken:
            return 0
        x, y = (i << grass.BITS) + STEPS_PER_M, (j << grass.BITS) + STEPS_PER_M
        if self.works.all and self.works.near(x, y, STEPS_PER_M):
            return 0
        return much if self.turf(i, j).bit_count() > 5 else 0

    def turf(self, i: int, j: int) -> int:
        """Which of the sixteen half metres of such a patch still have ground on top: a bit each, eastward and then northward."""
        x, y = i << grass.BITS, j << grass.BITS
        if not self.broken(x + STEPS_PER_M, y + STEPS_PER_M):
            return 0xFFFF
        half, whole = STEPS_PER_M // 2, 0
        for n in range(16):
            at = x + n % 4 * half + half // 2, y + n // 4 * half + half // 2
            whole |= (not self.field.gone(*at, self.height(*at) - 1)) << n
        return whole

    def under(self, x: int, y: int, z: int) -> bool:
        """Is this in the water of a lake or a sea?"""
        return z < (water := self.water(x, y)) and self.height(x, y) < water

    def ledge(self, x: int, y: int, z: int) -> bool:
        """Do feet at z stand on a block of a cliff here, and not on the slope?"""
        x, y, _ = home(x, y)
        return self._cliffy((x >> PLANT_BITS, y >> PLANT_BITS)) and z > max(self.height(x, y), self.water(x, y))

    def rough(self, x: int, y: int) -> bool:
        """Somewhere a walker has to climb steps and not slopes."""
        return self.broken(x, y) or bool(self.works.near(x, y))

    def barred(self, x: int, y: int, z: int, girth: int = 3 * STEPS_PER_M // 10) -> Plant | Work | None:
        """The trunk, rock or wall that a body at z would be inside of."""
        wall = self.works.bars(x, y, z, STEP_UP, TALL, girth) if self.works.all else None
        if wall is not None:
            return wall
        at_x, at_y, _ = home(x, y)
        for plant in self._stems(at_x - _STOUT >> PLANT_BITS, at_x + _STOUT >> PLANT_BITS, at_y - _STOUT >> PLANT_BITS, at_y + _STOUT >> PLANT_BITS):
            for east, north, half, tall in plant.stems:
                if (max(abs(plant.x + east - x), abs(plant.y + north - y)) < half + girth and plant.z - TALL < z < plant.z + tall
                        and max(abs(plant.x - at_x), abs(plant.y - at_y)) <= _STOUT and self.stands(plant)):
                    return plant
        if self._cliffy((at_x >> PLANT_BITS, at_y >> PLANT_BITS)) and self.rock(x, y, z + STEP_UP, girth, TALL - STEP_UP):
            return self.patch_of(x, y, z + TALL // 2)
        return None

    def _stout(self, west: int, east: int, south: int, north: int) -> tuple[Plant, ...]:
        """What nature put into these cells that one can walk into, whatever became of it since."""
        cells = ((i, j) for i in range(west, east + 1) for j in range(south, north + 1))
        found = (self.grown(i >> PLOT_BITS - PLANT_BITS, j >> PLOT_BITS - PLANT_BITS).get((i, j, place)) for i, j in cells for place in range(3))
        return tuple(plant for plant in found if plant and plant.stems and KINDS[plant.kind].name not in CLIFFS)  # those are in `rock`

    def lid(self, x: int, y: int) -> int:
        """Higher than anything that stands here, in steps, without working out what does."""
        return terrain.lid(self.seed, x >> QUAD_BITS, y >> QUAD_BITS) * STEPS_PER_M

    def aloft(self, x: int, y: int, z: int) -> int | None:
        """How far over the land, or the sea, somebody very high up is. Roughly, and so cheaply that one can cross a country
        a second. Nothing if they are low enough for it to matter what exactly is there."""
        if z > self.lid(x, y):
            return z
        if z < _HIGH:
            return None
        over = z - self._glance(x >> _WIDELY, y >> _WIDELY)
        return over if over > _HIGH else None

    @job()
    def scout(self, x: int, y: int, east: int, north: int) -> None:
        """Work out what somebody will be over in a few seconds who goes so far in one. It is remembered, so whoever does it on another thread spares
        everyone a wait: a tile is quick, but the lakes of a new region are not."""
        far = max(abs(east), abs(north), 1)
        if far > 4000 * STEPS_PER_M:
            return  # nobody travels like that: an admin sent them somewhere
        for ahead in range(3 * far, 10 * far, max(48 * STEPS_PER_M, far // 16)):
            self.top(x + east * ahead // far, y + north * ahead // far)

    def _look_down(self, across: int, along: int) -> int:
        """About how high the land is on half a kilometre of it."""
        x, y = (np.array(at, dtype=np.int64) << _WIDELY - QUAD_BITS for at in ((across, across + 1) * 2, (along, along, along + 1, along + 1)))
        return max(int(terrain.grow(self.seed, x, y, wet=terrain.CUT).height.max()), SEA_LEVEL)

    def biome(self, x: int, y: int) -> str:
        """What this place is called."""
        if self.ashen(x, y):
            return "Lava Lake" if self.molten(x, y) else "Volcano" if self.height(x, y) >= self.water(x, y) else "Volcano Lake"
        return in_season(name_at(self.height(x, y), self._climate(x, y), self.water(x, y)), *self.season(x, y))

    def season(self, x: int, y: int) -> tuple[int, int]:
        """Which season it always is here, and how much of 256: see seasons.py."""
        x, y, _ = home(x, y)
        return season(self.seed, x, y, self._climate(x, y))

    def winter(self, x: int, y: int) -> int:
        """How much of a winter it is here, of 256."""
        which, much = self.season(x, y)
        return much if which == WINTER else 0

    def climate(self, x: int, y: int) -> tuple[int, int, int]:
        """How humid it is here, how much of a mountain and how much of a ravine, each of 255."""
        packed = self._climate(x, y)
        return packed & 0xFF, packed >> 8 & 0xFF, packed >> 16 & 0xFF

    def ashen(self, x: int, y: int) -> bool:
        """On the slopes of the volcano, where no snow lies and nothing freezes?"""
        x, y, _ = home(x, y)
        return terrain.from_the_volcano(self.seed, x >> QUAD_BITS, y >> QUAD_BITS) < terrain.FOOT

    def molten(self, x: int, y: int) -> bool:
        """Is what stands here the magma of the crater?"""
        x, y, _ = home(x, y)
        return terrain.from_the_volcano(self.seed, x >> QUAD_BITS, y >> QUAD_BITS) < terrain.RIM and self.height(x, y) < self.water(x, y)

    def cold(self, x: int, y: int) -> int:
        """How much of a pole this is, of 31. From FROZEN on it is one."""
        return self._climate(x, y) >> COLD_BITS

    def clime(self, x: int, y: int) -> int:
        """What air.py wants to know about a place: how humid it is, and above that how cold."""
        packed = self._climate(x, y)
        return packed & 0xFF | (0 if packed >> COLD_BITS and self.ashen(x, y) else max(packed >> COLD_BITS, self.winter(x, y) * CHILL >> 8)) << 8

    def stoked(self, x: int, y: int) -> int:
        """How much warmer the volcano makes a place than its height would have it, in quarters of a degree."""
        if not self._climate(x, y) >> COLD_BITS or not self.ashen(x, y):
            return 0
        x, y, _ = home(x, y)
        far = terrain.from_the_volcano(self.seed, x >> QUAD_BITS, y >> QUAD_BITS)
        return max(self.height(x, y), 0) * 18 * 4 // (1000 * STEPS_PER_M) + 4 * 40 * max(2 * terrain.RIM - far, 0) // (2 * terrain.RIM)  # it takes back what the height cost

    def _climate(self, x: int, y: int) -> int:
        x, y, _ = home(x, y)
        return self._tile(x >> LOCAL_BITS, y >> LOCAL_BITS)[1][_corner(x, y)]
