"""Fluid in the world: where it stands, what holds it, what it does to what it touches.

Only the server moves it (flow.py has the rule). It keeps a few basins, each a block of cells round the place something
was poured, works only on the part that is wet, and lets a basin rest once nothing in it moves. Everyone near is told what
is in it, as one small packet of cells.

Water that loses enough of it is ice, blocks of it too, and ice that gets it back is water.

Magma lives on its heat, and spends it. Whatever lies open to the air loses some and shines on the water near by, which steams before it is
touched. Water that is touched takes far more, and boils. Wood takes what it needs to burn. What has too little left stops where it is and is volcanic rock, a piece like any other people build
(works.py). So how much a pour can burn is settled the moment it is poured. Sap runs slowly, and where it comes to rest it sets into
blocks of wood, which burn like any other.
"""

import zlib
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Final

import numpy as np
import numpy.typing as npt

from .air import BOILS, DEGREE, GRAIN, holds, warmth
from .clouds import ACROSS, EVERY, SKIN, Cloud
from .flow import FULL, HOT, MAGMA, NONE, SAP, WATER, Heat, Kinds, Mass, Stepper, Walls, step
from .ground import Ground
from .planet import apart, home
from .plants import KINDS as GROWS
from .ring import STEPS_PER_M
from .works import BY_NAME, Deed, Mark, Taken, Work, numbered, solid_boxes

CELL: Final = STEPS_PER_M // 2
WIDE, DEEP = 64, 32  # cells in a basin
EDGE: Final = 6  # pour nearer to the rim than this, and it is another basin
MOST_BASINS: Final = 24
MOST_SET: Final = 32  # blocks that set in one beat
LASTS: Final = {WATER: 8 * 240, SAP: 8 * 60}  # beats it lies still before the ground takes it
FILM: Final = 10  # what is thinner than this dries first
COOLS: Final = 4  # beats between one look at the heat and the next
SHINES: Final = 3  # cells away that magma still warms water
MILD: Final = 2 * DEGREE  # water is never poured colder
FROST: Final = 320  # quarters of a degree that a unit of water at nothing has to lose before it is ice
MELTS: Final = 40  # warmth, in quarters of a degree for each look at it, that ice stands before it is water
RADIANT: Final = 4  # metres from which magma still shines on a body
WARMS: Final = 56  # quarters of a degree that one unit of magma's heat gives a unit of water
LATENT: Final = 2157  # and that a unit of water at the boil takes to become steam
TAKES: Final = (LATENT + BOILS) // WARMS  # magma's heat that a unit of water can take before it is all gone
FUMES: Final = 2  # water that is only warm gives off one part in so many of what the air just over it could hold
AIR: Final = 10  # heat that one open side of a cell loses in a beat
QUENCH: Final = 2048  # and beside water
SETS: Final = HOT // 4  # heat in a unit below which magma is rock
FIRE: Final = 850  # heat that one burning thing draws in a beat, if there is that much
SPREADS: Final = 3  # one part in so many of the difference goes over to the colder of two
WOOD: Final = 160  # heat for one point of harm to a wooden piece: a wall has 400
TREE: Final = 4000  # and for each blow a bare hand would need to fell what grows
CRUST_MOST: Final = 500  # poured pieces within 24 m, before thin ones just crumble
_GREEN: Final = ("stone", "coal", "copper", "tin", "iron", "mithril", "sulfur")  # what grows and does not burn
type Cell = tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class Wet:
    """Everything in one basin, as it is sent: cells by number, with how much is in them, of what, and how hot. No cells: it is gone."""

    number: int
    x: int  # the middle of its first cell, in steps
    y: int
    z: int  # and its floor
    cells: bytes


def opened(cells: bytes) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int32], Kinds, npt.NDArray[np.uint8]]:
    """Cells as x, y and z in the basin, their mass, their kind, and how much of their heat is left, of 15."""
    raw = zlib.decompressobj().decompress(cells, WIDE * WIDE * DEEP * 7) if cells else b""
    many = len(raw) // 7
    at = np.cumsum(np.frombuffer(raw, "<u4", many)).astype(np.int64) % (WIDE * WIDE * DEEP)
    mass = np.frombuffer(raw, np.uint8, many, many * 4).astype(np.int32) + 1
    kind = np.frombuffer(raw, np.uint8, many, many * 5)
    return np.column_stack([at // (WIDE * DEEP), at // DEEP % WIDE, at % DEEP]), mass, kind, np.frombuffer(raw, np.uint8, many, many * 6)


@dataclass(slots=True)
class Basin:
    number: int
    corner: Cell  # of its first cell, in cells of the world
    owner: int = 0  # the mark of whoever poured last, whose blocks these become
    by: int = 0  # and their number
    mass: Mass = field(default_factory=lambda: np.zeros((WIDE, WIDE, DEEP), np.int32))
    heat: Heat = field(default_factory=lambda: np.zeros((WIDE, WIDE, DEEP), np.int32))
    kind: Kinds = field(default_factory=lambda: np.zeros((WIDE, WIDE, DEEP), np.uint8))
    wall: Walls = field(default_factory=lambda: np.zeros((WIDE, WIDE, DEEP), np.bool_))
    earth: Walls = field(default_factory=lambda: np.zeros((WIDE, WIDE, DEEP), np.bool_))  # the part of it that is ground
    known: npt.NDArray[np.bool_] = field(default_factory=lambda: np.zeros((WIDE, WIDE), np.bool_))  # columns whose ground is looked up
    owed: npt.NDArray[np.int32] = field(default_factory=lambda: np.zeros((WIDE, WIDE, DEEP), np.int32))  # grains of steam that came to no whole unit yet
    frost: npt.NDArray[np.int32] = field(default_factory=lambda: np.zeros((WIDE, WIDE, DEEP), np.int32))  # how far water is on its way to ice
    under: npt.NDArray[np.int64] = field(default_factory=lambda: np.zeros((WIDE, WIDE), np.int64))  # cells of open water in a column
    version: int = 1
    still: int = 0  # beats without a change
    seen: int = -1  # the version of what is built when the walls were put together

    def kept(self) -> bytes:
        """What is in it, to be written down. Its walls are looked up again."""
        at = np.flatnonzero(self.mass)
        rows = [at, *(each.ravel()[at] for each in (self.mass, self.heat, self.kind, self.owed, self.frost))]
        return zlib.compress(np.stack([row.astype("<i4") for row in rows]).tobytes(), 1)

    def filled(self, cells: bytes) -> None:
        """And back."""
        at, *rows = np.frombuffer(zlib.decompress(cells), "<i4").reshape(6, -1)
        self.mass.ravel()[at], self.heat.ravel()[at], self.kind.ravel()[at], self.owed.ravel()[at], self.frost.ravel()[at] = rows

    def spot(self, i: int, j: int, k: int) -> Cell:
        """The middle of a cell's floor, in steps."""
        x, y, z = self.corner
        return (x + i) * CELL, (y + j) * CELL, (z + k) * CELL

    def glow(self) -> npt.NDArray[np.uint8]:
        """How much of its heat each cell has left before it sets, of 15. For water, how near it is to boiling."""
        left, much = self.heat - self.mass * SETS, np.maximum(self.mass, 1)
        whole: npt.NDArray[np.uint8] = np.clip(np.where(self.kind == WATER, self.heat * 15 // (much * BOILS), left * 15 // (much * (HOT - SETS))), 0, 15).astype(np.uint8)
        return whole

    def sent(self) -> Wet:
        flat = self.mass.ravel()
        at = np.flatnonzero(flat)
        body = b""
        if len(at):
            steps = np.diff(at, prepend=0).astype("<u4")
            body = zlib.compress(steps.tobytes() + (flat[at] - 1).astype(np.uint8).tobytes() + self.kind.ravel()[at].tobytes()
                                 + self.glow().ravel()[at].tobytes(), 1)
        return Wet(self.number, *self.spot(0, 0, 0), body)


_HOLDS_AT: Final = np.array([holds(warm) for warm in range(BOILS + 1)], dtype=np.int32)  # over water this warm
type _Box = tuple[slice, ...]


def _beside() -> list[tuple[_Box, _Box]]:
    """Every cell and the one next to it, in each of six ways."""
    pairs: list[tuple[_Box, _Box]] = []
    for axis in range(3):
        for fore, aft in ((slice(1, None), slice(None, -1)), (slice(None, -1), slice(1, None))):
            here: list[slice] = [slice(None)] * 3
            there: list[slice] = [slice(None)] * 3
            here[axis], there[axis] = fore, aft
            pairs.append((tuple(here), tuple(there)))
    return pairs


def _spread(what: npt.NDArray[np.int64]) -> npt.NDArray[np.int64]:
    """Each cell's share of what shines within reach of it. All shares together are never more than there was."""
    wide = 2 * SHINES + 1
    for axis in range(3):
        padded = np.concatenate([np.zeros_like(np.take(what, [0], axis)), np.cumsum(what, axis=axis)], axis=axis)
        size = int(what.shape[axis])
        at = np.arange(size)
        what = np.take(padded, np.minimum(at + SHINES + 1, size), axis) - np.take(padded, np.maximum(at - SHINES, 0), axis)
    shares: npt.NDArray[np.int64] = what // wide ** 3
    return shares


class Fluids:
    def __init__(self, ground: Ground, stepper: Stepper = step) -> None:
        self._ground, self._step = ground, stepper
        self.basins: dict[int, Basin] = {}
        self._born = 0
        self.gone: list[int] = []  # basins that dried up, for whoever is told
        self.made: list[Work] = []  # what has set
        self.burnt: list[Deed] = []  # what burning did, for the server to do
        self.fires: list[tuple[int, int, int, int]] = []  # what is burning now: where, and how tall
        self.spares: Callable[[int, int, int, int], bool] = lambda _x, _y, _owner, _by: False  # what may not be burnt, by whom
        self.since = 0  # how old the world was when the beats began
        self.clouds: dict[int, Cloud] = {}  # by the basin they came from
        self.cleared: list[int] = []  # clouds that are gone, for whoever is told
        self.boiled = 0  # grains of steam, ever
        self._beat = 0
        self._ice: dict[int, None] | None = None  # every piece of ice there is, looked for once
        self._thawing: dict[int, int] = {}  # and how much warmth it has had
        self._free = 0  # clouds nobody poured anything for
        self._singed: dict[tuple[int, int, int], int] = {}  # heat that what grows has taken so far

    def pour(self, x: int, y: int, z: int, kind: int, amount: int, owner: int = 0, by: int = 0) -> int:
        """Put this much where it is asked for, or as near above and beside it as there is room. Gives back how much found one."""
        x, y, _ = home(x, y)
        at = (x + CELL // 2) // CELL, (y + CELL // 2) // CELL, z // CELL
        basin = self._basin(at)
        if basin is None:
            return 0
        at = at[0], at[1], min(at[2], basin.corner[2] + DEEP - 5)  # from higher up it falls in
        basin.owner, basin.by, basin.still = owner, by, 0
        i, j, k = (a - b for a, b in zip(at, basin.corner, strict=True))
        self._look(basin, slice(max(i - 2, 0), i + 3), slice(max(j - 2, 0), j + 3))
        left = amount
        warm = self.air(x, y, z, self.since + self._beat) if kind == WATER else 0
        for up in range(4):
            for a, b in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
                cell = i + a, j + b, k + up
                if left and cell[2] < DEEP and not basin.wall[cell] and basin.kind[cell] in (NONE, kind):
                    much = min(left, FULL - int(basin.mass[cell]))
                    if much > 0:
                        basin.mass[cell] += much
                        basin.kind[cell] = kind
                        basin.heat[cell] += much * (HOT if kind == MAGMA else max(warm, MILD) if kind == WATER else 0)
                        left -= much
        basin.version += left < amount
        return amount - left

    def restore(self, number: int, corner: Cell, owner: int, still: int, cells: bytes) -> None:
        """One that was written down when the server last stopped."""
        basin = self.basins[number] = Basin(number, corner, owner, still=still)
        basin.filled(cells)
        self._born = max(self._born, number)

    def _basin(self, at: Cell) -> Basin | None:
        """The one this cell lies well inside of, or a new one round it."""
        for basin in self.basins.values():
            i, j, k = (a - b for a, b in zip(at, basin.corner, strict=True))
            if EDGE <= i < WIDE - EDGE and EDGE <= j < WIDE - EDGE and (1 <= k < DEEP - 4 or DEEP - 4 <= k < 2 * DEEP and self._open(basin, at)):
                return basin
        if len(self.basins) >= MOST_BASINS:
            return None
        self._born += 1
        made = self.basins[self._born] = Basin(self._born, (at[0] - WIDE // 2, at[1] - WIDE // 2, at[2] - DEEP * 5 // 8))
        return made

    def _open(self, basin: Basin, at: Cell) -> bool:
        """Is there nothing but air from here down to the top of a basin?"""
        x, y = at[0] * CELL, at[1] * CELL
        top = basin.corner[2] + DEEP - 5
        if self._ground.height(x, y) >= top * CELL:
            return False
        for work in self._ground.works.near(x, y, 8 * STEPS_PER_M):
            if work.stands and not work.open and any(work.x + a <= x <= work.x + d and work.y + b <= y <= work.y + e and work.z + f > top * CELL
                                                     and work.z + c < at[2] * CELL for a, b, c, d, e, f in solid_boxes(work.kind, work.turn, False)):
                return False
        return True

    def _look(self, basin: Basin, across: slice, along: slice) -> None:
        """See to it that the walls of these columns are known: ground is looked up once, and what is built whenever that changes."""
        ground = self._ground
        fresh = np.argwhere(~basin.known[across, along])
        for i, j in fresh.tolist():
            i, j = i + across.start, j + along.start
            x, y, low = basin.spot(i, j, 0)
            top = ground.height(x, y)
            if ground.frozen(x, y):
                top = max(top, ground.water(x, y))
            middles = low + CELL // 2 + np.arange(DEEP, dtype=np.int64) * CELL
            column = middles < top
            if ground.broken(x, y) and column.any():
                column = np.array([bool(under) and ground.earth(x, y, int(z)) for under, z in zip(column, middles, strict=True)])
            basin.earth[i, j] = column
            water = ground.water(x, y)
            basin.under[i, j] = min(max((water - low) // CELL, 0), DEEP) if top < water else 0
        basin.known[across, along] = True
        if basin.seen != ground.works.version or len(fresh):
            basin.seen = ground.works.version
            self._walls(basin)

    def _walls(self, basin: Basin) -> None:
        """Ground, and every cell whose middle lies inside something built."""
        np.copyto(basin.wall, basin.earth)
        x, y, z = basin.spot(0, 0, 0)
        half = WIDE // 2 * CELL
        for work in self._ground.works.near(x + half, y + half, half):
            if not work.stands or work.open:
                continue
            for a, b, c, d, e, f in solid_boxes(work.kind, work.turn, False):
                low = work.x + a - x, work.y + b - y, work.z + c - z - CELL // 2
                high = work.x + d - x, work.y + e - y, work.z + f - z - CELL // 2
                if min(high) >= 0:
                    basin.wall[tuple(slice(max(-(-p // CELL), 0), q // CELL + 1) for p, q in zip(low, high, strict=True))] = True

    def dug(self, x: int, y: int, wide: int) -> None:
        """The ground changed here: look at it again before the next beat."""
        for basin in self.basins.values():
            i, j = (x + CELL // 2) // CELL - basin.corner[0], (y + CELL // 2) // CELL - basin.corner[1]
            reach = wide // CELL + 2
            if -reach < i < WIDE + reach and -reach < j < WIDE + reach:
                basin.known[max(i - reach, 0) : max(i + reach + 1, 0), max(j - reach, 0) : max(j + reach + 1, 0)] = False
                basin.still = 0

    def run(self, beat: int) -> None:
        """One beat of everything that is wet, and of what hangs over it."""
        self._beat = beat
        if beat % EVERY == 0:
            for number, cloud in list(self.clouds.items()):
                if not cloud.step():
                    del self.clouds[number]
                    self.cleared.append(number)
        if beat % (8 * COOLS) == 0:
            self._thaw(beat)
        if beat % COOLS == 0:
            self.fires.clear()
            for basin in self.basins.values():
                self._cool(basin, beat)
        for basin in list(self.basins.values()):
            if basin.still > 16 and beat % 16 and basin.seen == self._ground.works.version:
                basin.still += 1  # it lies still, and nothing round it has changed
                self._settle(basin)
                continue
            self._move(basin, beat)
            self._settle(basin)

    def _move(self, basin: Basin, beat: int) -> None:
        wet = np.argwhere(basin.mass > 0)
        if not len(wet):
            self._end(basin)
            return
        low, high = np.maximum(wet.min(axis=0) - 2, 0), np.minimum(wet.max(axis=0) + 3, basin.mass.shape)
        across, along = slice(int(low[0]), int(high[0])), slice(int(low[1]), int(high[1]))
        up = slice(int(max(low[2] - 6, 0)), int(high[2]))
        self._look(basin, across, along)
        box = across, along, up
        mass, kind, wall = basin.mass[box], basin.kind[box], basin.wall[box]
        mass[wall] = 0  # somebody built there
        kind[wall] = NONE
        before = mass.copy()
        self._step(mass, basin.heat[box], kind, wall, beat)
        basin.mass[[0, -1]] = 0  # it runs off over the rim
        basin.mass[:, [0, -1]] = 0
        basin.mass[:, :, 0] = 0
        if basin.under.any():  # and into the sea, or a lake
            basin.mass[(np.arange(DEEP) < basin.under[:, :, None]) & (basin.kind != MAGMA)] = 0
        if beat % 64 == 0:
            basin.mass[(basin.mass < FILM)] = 0
        basin.kind[basin.mass == 0] = NONE
        basin.heat[basin.mass == 0] = 0
        if np.array_equal(before, mass):
            basin.still += 1
        else:
            basin.version += 1
            basin.still = 0 if int(np.abs(before - mass).sum()) > 2 * CREEPING else basin.still + 1

    def _cool(self, basin: Basin, beat: int) -> None:
        """Let heat go where it goes: from magma into air, water and wood, by touch and by shining, and from water into steam. What has too
        little left to be magma is rock. All of it is counted: what leaves one is what arrives in the other, or in the air."""
        warm = self.air(*basin.spot(WIDE // 2, WIDE // 2, DEEP // 2), self.since + beat)
        wet = basin.kind == WATER
        hot = np.argwhere((basin.kind == MAGMA) | (wet & ((np.abs(basin.heat - basin.mass * max(warm, 0)) > basin.mass * 6) | (warm < 0))))
        if not len(hot):
            return
        low, high = np.maximum(hot.min(axis=0) - SHINES - 1, 0), np.minimum(hot.max(axis=0) + SHINES + 2, basin.mass.shape)
        box = tuple(slice(int(a), int(b)) for a, b in zip(low, high, strict=True))
        mass, heat, kind, wall = basin.mass[box], basin.heat[box], basin.kind[box], basin.wall[box]
        glow = basin.glow()[box] if beat % 8 == 0 else None
        magma, water = kind == MAGMA, kind == WATER
        # Open water that was always there, a lake or the sea: it takes whatever it is given.
        lake = (np.arange(DEEP) < basin.under[:, :, None])[box] & (kind == NONE) & ~wall
        steam = np.zeros(mass.shape, dtype=np.int64)  # in grains, see air.py
        shone = np.zeros(mass.shape, dtype=np.int64)
        for a, b in _beside():
            goes = np.minimum(np.where(magma[a] & (kind[b] == NONE) & ~wall[b] & ~lake[b], AIR * COOLS, 0), heat[a])
            heat[a] -= goes
            shone[a] += goes
            goes = np.minimum(np.where(magma[a] & water[b], np.minimum(QUENCH * COOLS, mass[b] * TAKES), 0), heat[a])
            heat[a] -= goes
            heat[b] += goes * WARMS
            goes = np.minimum(np.where(magma[a] & lake[b], QUENCH * COOLS, 0), heat[a])
            heat[a] -= goes
            steam[b] += goes.astype(np.int64) * WARMS * GRAIN // LATENT // 2  # the other half only warms the lake
        if shone.any() and (water.any() or lake.any()):
            # What shines on water near by. Its skin takes it, and half of that is steam before the rest is even warm.
            near = _spread(shone * WARMS)
            falls = near * water
            heat += (falls // 2).astype(np.int32)
            steam += falls // 2 * GRAIN // LATENT
            steam += near * lake * GRAIN // LATENT
        self._mix(mass, heat, kind)
        if water.any():
            above = np.ones_like(water)
            above[:, :, :-1] = (kind[:, :, 1:] == NONE) & ~wall[:, :, 1:]
            over = np.maximum(heat - mass * BOILS, 0) * water  # nothing gets hotter than boiling: what is over goes off as steam
            heat -= over
            steam += over.astype(np.int64) * GRAIN // LATENT
            degree = heat // np.maximum(mass, 1)
            fumes = np.where(water & above, np.maximum(_HOLDS_AT[np.clip(degree, 0, BOILS)] - holds(warm), 0) // FUMES, 0)
            heat -= np.minimum(fumes * LATENT // GRAIN, heat)
            steam += fumes
            heat += np.where(water, (mass * max(warm, 0) - heat) // 256, 0).astype(np.int32)
            frost = basin.frost[box]
            if warm < 0:  # from the top down: ice keeps the cold off what is under it
                frost += np.where(water & above & (heat < mass * 2 * DEGREE), mass * -warm // 16 + 1, 0).astype(np.int32)
                for i, j, k in np.argwhere(water & (frost >= mass * FROST) & (mass > 0))[:MOST_SET].tolist():
                    if mass[i, j, k] >= FULL * 3 // 8:
                        self._set(basin, "ice", (i + int(low[0]), j + int(low[1]), k + int(low[2])))
                    mass[i, j, k] = 0
            elif frost.any():
                frost -= frost // 8 + (frost > 0)
            frost[mass == 0] = 0
            # A unit of water is a thousand grains of steam, so what is owed is kept until it comes to a whole one.
            owed = basin.owed[box]
            owed += np.where(water, steam, 0).astype(np.int32)
            gone = np.minimum(owed // GRAIN, mass) * water
            heat -= np.where(gone > 0, heat.astype(np.int64) * gone // np.maximum(mass, 1), 0).astype(np.int32)
            mass -= gone.astype(np.int32)
            owed -= (gone * GRAIN).astype(np.int32)
            owed[mass == 0] = 0
        self._burn(basin, low, high)
        self._rise(basin, low, steam, warm, np.where(water, heat // np.maximum(mass, 1), BOILS))
        cold = np.argwhere(magma & (heat < mass * SETS))[:MOST_SET].tolist()
        x, y, _ = basin.spot(int(low[0]), int(low[1]), 0)
        room = CRUST_MOST - sum(work.poured for work in self._ground.works.near(x, y, 24 * STEPS_PER_M)) if cold else 0
        for i, j, k in cold:
            self._rock(basin, (i + int(low[0]), j + int(low[1]), k + int(low[2])), int(mass[i, j, k]), room)
            mass[i, j, k] = 0
        kind[mass == 0] = NONE
        heat[mass == 0] = 0
        if glow is not None and not np.array_equal(glow, basin.glow()[box]) or steam.any() and beat % 8 == 0:
            basin.version += 1  # others see it darken, or boil

    def _mix(self, mass: Mass, heat: Heat, kind: Kinds) -> None:
        """Heat goes from hot to cold within one fluid, so what burns is fed from behind, and a pot boils all through."""
        for axis in range(3):
            for odd in (0, 1):
                many = (heat.shape[axis] - odd) // 2 * 2
                one: list[slice] = [slice(None)] * 3
                two: list[slice] = [slice(None)] * 3
                one[axis], two[axis] = slice(odd, odd + many, 2), slice(odd + 1, odd + many + 1, 2)
                p, q = tuple(one), tuple(two)
                same = (kind[p] == kind[q]) & ((kind[p] == MAGMA) | (kind[p] == WATER))
                differ = heat[p].astype(np.int64) * mass[q] - heat[q].astype(np.int64) * mass[p]
                goes = np.sign(differ) * (np.abs(differ) // np.maximum(mass[p] + mass[q], 1) // SPREADS) * same
                heat[p] -= goes.astype(np.int32)
                heat[q] += goes.astype(np.int32)

    def _rise(self, basin: Basin, low: npt.NDArray[np.int64], steam: npt.NDArray[np.int64], warm: int, hot: npt.NDArray[np.int64]) -> None:
        """What went off as steam goes into the cloud over the basin."""
        at = np.argwhere(steam > 0)
        if not len(at):
            return
        much = steam[tuple(at.T)]
        self.boiled += int(much.sum())
        cloud = self.clouds.get(basin.number)
        if cloud is None:
            x, y, z = basin.spot(0, 0, 0)
            cloud = self.clouds[basin.number] = Cloud(basin.number, x - CELL // 2, y - CELL // 2, z)
        walls = basin.wall.reshape(ACROSS, 2, ACROSS, 2, DEEP // 2, 2).sum(axis=(1, 3, 5)) >= 6
        cloud.solid[:, :, : DEEP // 2] = walls
        cloud.warm = warm
        cells = (at + low + (0, 0, 1)) // 2
        inside = cloud.solid[tuple(np.minimum(cells, np.array(cloud.solid.shape) - 1).T)]
        cells[inside, 2] += 1  # out of the pool it stands in
        cloud.give(cells, much, np.maximum(hot[tuple(at.T)] - SKIN, 0))

    def release(self, x: int, y: int, z: int, gas: int, much: int, strength: int) -> None:
        """Let something out into the air that no fluid gives off."""
        x, y, _ = home(x, y)
        for cloud in self.clouds.values():
            spot = [(a - b) // STEPS_PER_M for a, b in zip((x, y, z), (cloud.x, cloud.y, cloud.z), strict=True)]
            if cloud.gas == gas and cloud.number < 0 and all(4 <= at < ACROSS - 4 for at in spot):
                break
        else:
            if sum(number < 0 for number in self.clouds) >= MOST_BASINS:
                return
            self._free += 1
            spot = [ACROSS // 2, ACROSS // 2, ACROSS // 4]
            corner = [a - at * STEPS_PER_M for a, at in zip((x, y, z), spot, strict=True)]
            cloud = self.clouds[-self._free] = Cloud(-self._free, corner[0], corner[1], corner[2], gas, self.air(x, y, z, self.since + self._beat))
            self._shut(cloud, spot)
        cloud.give(np.array([spot]), np.array([much]), strength)

    def hang(self, x: int, y: int, z: int, gas: int) -> Cloud | None:
        """An empty cloud with its corner here, that stays as it is until it is dropped or let go."""
        if sum(number < 0 for number in self.clouds) >= 2 * MOST_BASINS:
            return None
        self._free += 1
        cloud = self.clouds[-self._free] = Cloud(-self._free, x, y, z, gas, self.air(x, y, z, self.since + self._beat), still=True)
        return cloud

    def drop(self, number: int) -> None:
        """Take a cloud away."""
        if self.clouds.pop(number, None) is not None:
            self.cleared.append(number)

    def _shut(self, cloud: Cloud, spot: list[int]) -> None:
        """Where a cloud cannot go: into the ground, and near its middle into anything built or left of a cave."""
        ground, half = self._ground, STEPS_PER_M // 2
        levels = cloud.z + half + np.arange(ACROSS, dtype=np.int64) * STEPS_PER_M
        for i in range(ACROSS):
            for j in range(ACROSS):
                x, y = cloud.x + i * STEPS_PER_M + half, cloud.y + j * STEPS_PER_M + half
                column = levels < ground.height(x, y)
                if max(abs(i - spot[0]), abs(j - spot[1])) <= 7 and (ground.rough(x, y)):
                    near = slice(max(spot[2] - 6, 0), spot[2] + 7)
                    column[near] = [ground.solid(x, y, int(z)) for z in levels[near]]
                cloud.solid[i, j] = column
        cloud.solid[tuple(spot)] = False

    def shines(self, x: int, y: int, z: int) -> int:
        """How dense the glow of magma is on a body here, of 256: by how much of it there is, and by the square of how near. A wall keeps it off."""
        total = 0.0
        for basin in self.basins.values():
            at = [(x + CELL // 2) // CELL - basin.corner[0], (y + CELL // 2) // CELL - basin.corner[1], z // CELL + 2 - basin.corner[2]]
            reach = RADIANT * STEPS_PER_M // CELL
            box = tuple(slice(max(a - reach, 0), max(a + reach + 1, 0)) for a in at)
            mass = np.where(basin.kind[box] == MAGMA, basin.mass[box], 0)
            if not mass.any():
                continue
            cells = np.argwhere(mass > 0) + [part.start for part in box]
            much = mass[mass > 0] / FULL
            off = ((cells - at) ** 2).sum(axis=1) * 0.25 + 0.6  # square metres
            each = much / off
            i, j, k = cells[int(each.argmax())].tolist()
            sx, sy, sz = basin.spot(i, j, k + 1)
            dx, dy = apart(x, y, sx, sy)
            shut = any(self._ground.solid(x + dx * part // 6, y + dy * part // 6, z + STEPS_PER_M + (sz - z - STEPS_PER_M) * part // 6) for part in range(1, 5))
            total += float(each.sum()) * (0.1 if shut else 1.0)
        return min(round(total * 3), 256)

    def _thaw(self, beat: int) -> None:
        """Ice that has had warm air round it for long enough is water again."""
        every = self._ground.works.all
        if self._ice is None:
            self._ice = dict.fromkeys(number for number, work in every.items() if work.kind == BY_NAME["ice"])
        for number in list(self._ice)[:64]:
            del self._ice[number]
            work = every.get(number)
            if work is None:
                self._thawing.pop(number, None)
                continue
            warm = self.air(work.x, work.y, work.z, self.since + beat)
            had = self._thawing.get(number, 0) + max(warm, 0) // DEGREE if warm > 0 else 0
            if had >= MELTS:
                self._thawing.pop(number, None)
                self.burnt.append(Mark(number, None, work))
                self.pour(work.x, work.y, work.z, WATER, FULL * 3 // 4)
                continue
            self._thawing[number] = had
            self._ice[number] = None  # and to the back of the row
    def air(self, x: int, y: int, z: int, age: int) -> int:
        """How warm the air is at a place, in quarters of a degree."""
        x, y, _ = home(x, y)
        return warmth(self._ground.seed, self._ground.clime(x, y), x, y, z, age) + self._ground.stoked(x, y)

    def _rock(self, basin: Basin, cell: Cell, much: int, room: int) -> None:
        if much >= FULL * 3 // 8:
            self._set(basin, "volcanic rock", cell)
        elif much >= FILM and len(self.made) < room:
            self._set(basin, "volcanic crust", cell, poured=True)

    def _burn(self, basin: Basin, low: npt.NDArray[np.int64], high: npt.NDArray[np.int64]) -> None:
        """Whatever wood the magma touches takes its fire from the magma's own heat."""
        x0, y0, _ = basin.spot(*(int(part) for part in low))
        x1, y1, _ = basin.spot(*(int(part) for part in high))
        x, y, reach = (x0 + x1) // 2, (y0 + y1) // 2, max(x1 - x0, y1 - y0) // 2 + 2 * STEPS_PER_M
        for work in self._ground.works.near(x, y, reach):
            if work.stands and (work.piece.burns or work.kind == BY_NAME["ice"]) and not self.spares(work.x, work.y, work.owner, basin.owner):
                drawn, at = 0, (work.x, work.y, work.z)
                for a, b, c, d, e, f in solid_boxes(work.kind, work.turn, False):
                    if drawn < FIRE * COOLS:
                        got, spot = self._draw(basin, (at[0] + a, at[1] + b, at[2] + c), (at[0] + d, at[1] + e, at[2] + f), FIRE * COOLS - drawn)
                        drawn, at = drawn + got, spot if got else at
                if drawn:
                    self.fires.append((*at, 2 * STEPS_PER_M))
                    hurt = work.hurt + self._ground.withstood(work, drawn // WOOD)
                    now: Work | None = replace(work, hurt=hurt)
                    if hurt >= work.piece.hale * 10:  # its outline is left, and in it whatever was kept there
                        now = None if work.poured or work.kind == BY_NAME["ice"] else replace(work, stands=False, open=False, hurt=0)
                    self.burnt.append(Mark(work.number, now, work))
        for plant in self._ground.plants_near(x, y, reach):
            kind = GROWS[plant.kind]
            if kind.name in _GREEN or self.spares(plant.x, plant.y, 0, basin.owner):
                continue
            wide = max((half for *_, half, _ in plant.stems), default=0)
            got, spot = self._draw(basin, (plant.x - wide, plant.y - wide, plant.z), (plant.x + wide, plant.y + wide, plant.z + STEPS_PER_M), FIRE * COOLS)
            if got:
                self.fires.append((*spot, (4 if plant.is_tree else 1) * STEPS_PER_M))
                self._singed[plant.name] = self._singed.get(plant.name, 0) + got
                if self._singed[plant.name] >= TREE * kind.work:
                    del self._singed[plant.name]
                    self.burnt.append(Taken(*plant.name))

    def _draw(self, basin: Basin, low: Cell, high: Cell, most: int) -> tuple[int, Cell]:
        """Take up to so much heat from the magma that touches a block of space. How much it was, and where it came from."""
        corner = basin.spot(0, 0, 0)
        first = [max((a - 2 - b + (CELL // 2 if n < 2 else 0)) // CELL, 0) for n, (a, b) in enumerate(zip(low, corner, strict=True))]
        last = [(a + 2 - b + (CELL // 2 if n < 2 else 0)) // CELL + 1 for n, (a, b) in enumerate(zip(high, corner, strict=True))]
        if any(b <= 0 or a >= size for a, b, size in zip(first, last, basin.mass.shape, strict=True)):
            return 0, low
        box = tuple(slice(max(a - 1, 0), b + 1) for a, b in zip(first, last, strict=True))  # and whatever lies right against it
        heat, spare = basin.heat[box], basin.heat[box] - basin.mass[box] * SETS // 2
        spare = np.where(basin.kind[box] == MAGMA, np.maximum(spare, 0), 0)
        there = int(spare.sum())
        if not there:
            return 0, low
        much = min(most, there)
        took = spare.astype(np.int64) * much // there
        heat -= took.astype(np.int32)
        i, j, k = (int(part) for part in np.unravel_index(int(spare.argmax()), spare.shape))
        return int(took.sum()), basin.spot(i + box[0].start, j + box[1].start, k + box[2].start)

    def _set(self, basin: Basin, name: str, cell: Cell, poured: bool = False) -> None:
        kind = BY_NAME[name]
        x, y, z = basin.spot(*cell)
        number = numbered(kind, x, y, z, 0)
        if name == "ice" and self._ice is not None:
            self._ice[number] = None
        if number not in self._ground.works.all:
            self.made.append(Work(number, kind, x, y, z, 0, basin.owner, (), True, poured=poured))

    def freeze(self, x: int, y: int, z: int, reach: int) -> None:
        """All the cold of a frost bomb: water this near is ice at once, and magma is rock."""
        for basin in self.basins.values():
            left = sum(work.poured for work in self._ground.works.near(x, y, 24 * STEPS_PER_M))
            for at in np.argwhere(basin.mass >= FULL // 8).tolist():
                cell = at[0], at[1], at[2]
                sx, sy, sz = basin.spot(*cell)
                if max(*map(abs, apart(x, y, sx, sy)), abs(sz - z)) > reach or left > CRUST_MOST:
                    continue
                if basin.kind[cell] in (WATER, MAGMA):
                    self._set(basin, "ice" if basin.kind[cell] == WATER else "volcanic rock", cell, poured=True)
                    basin.mass[cell] = basin.heat[cell] = basin.kind[cell] = 0
                    basin.still, left = 0, left + 1
                    basin.version += 1

    def scoop(self, x: int, y: int, z: int) -> bool:
        """Take one cell's fill of magma from round here, or none if there is not that much."""
        for basin in self.basins.values():
            i, j, k = (x + CELL // 2) // CELL - basin.corner[0], (y + CELL // 2) // CELL - basin.corner[1], z // CELL - basin.corner[2]
            if not (0 <= i < WIDE and 0 <= j < WIDE and 0 <= k < DEEP):
                continue
            box = slice(max(i - 2, 0), i + 3), slice(max(j - 2, 0), j + 3), slice(max(k - 1, 0), k + 2)
            mass, heat = basin.mass[box], basin.heat[box]
            there = np.where(basin.kind[box] == MAGMA, mass, 0)
            if there.sum() < FULL:
                continue
            left = FULL
            for flat in np.argsort(-there, axis=None).tolist():
                at = tuple(int(part) for part in np.unravel_index(flat, there.shape))
                much = min(left, int(there[at]))
                if much <= 0:
                    break
                heat[at] -= int(heat[at]) * much // int(mass[at])
                mass[at] -= much
                left -= much
            basin.kind[basin.mass == 0] = NONE
            basin.version, basin.still = basin.version + 1, 0
            return True
        return False

    def _settle(self, basin: Basin) -> None:
        """What has lain still long enough sets, or is gone."""
        if basin.still < 24:
            return
        sap = basin.kind == SAP
        if sap.any():
            for cell in np.argwhere(sap & (basin.mass >= FULL // 2))[:MOST_SET].tolist():
                self._set(basin, "block", (cell[0], cell[1], cell[2]), poured=True)
                basin.mass[tuple(cell)] = 0
            sap &= basin.mass < FULL // 2
            basin.mass[sap] = 0
            basin.kind[basin.mass == 0] = NONE
            basin.version += 1
        for kind, lasts in LASTS.items():
            if basin.still == lasts:
                basin.mass[basin.kind == kind] = 0
                basin.kind[basin.kind == kind] = NONE
                basin.version += 1
        if not basin.mass.any():
            self._end(basin)

    def _end(self, basin: Basin) -> None:
        if self.basins.pop(basin.number, None):
            self.gone.append(basin.number)

    def at(self, x: int, y: int, z: int) -> tuple[int, int, int]:
        """What a body standing here stands in: the kind, how much of a cell, and who poured it."""
        for basin in self.basins.values():
            i, j = (x + CELL // 2) // CELL - basin.corner[0], (y + CELL // 2) // CELL - basin.corner[1]
            k = z // CELL - basin.corner[2]
            if 0 <= i < WIDE and 0 <= j < WIDE and 0 <= k < DEEP - 1:
                for up in (k, k + 1):
                    if basin.mass[i, j, up] > FULL // 8:
                        return int(basin.kind[i, j, up]), int(basin.mass[i, j, up]), basin.by
        return NONE, 0, 0


CREEPING: Final = 24  # so little moving in a whole basin is as good as still


def quickest(warp: bool) -> Stepper:
    """The step in NumPy, or if it is asked for and there, in Warp."""
    if warp:
        try:
            from . import flow_warp
            made: Stepper = flow_warp.step
            return made
        except ImportError:
            print("[lore] Warp is not installed (pip install warp-lang). Fluids run on NumPy.")
    return step


