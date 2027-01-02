"""A home for everybody: a square kilometre near a start that nobody else can change, with a house, a warehouse and a fenced field on it.

Round each start the land is a board of squares. The nine in the middle are everyone's, and between any two there is a road that is nobody's. A lot is
half a kilometre high and deep as well. Whoever owns it, and whoever they let in, do there what they like. Everybody else may only walk through.
Nobody builds on what is kept for those who are still to come, though they may dig there and take what grows.

What stands on a lot at first follows from where it is, so it is never sent and never saved: both sides work it out, and only hear of what became of it.
"""

from collections.abc import Iterator
from functools import cache
from typing import TYPE_CHECKING, Final

import numpy as np

from . import ruins, terrain
from .planet import apart, home
from .ring import QUAD_BITS, STEPS_PER_M
from .works import BY_NAME, Lot, Work, numbered, settled

if TYPE_CHECKING:
    from .ground import Ground

M: Final = STEPS_PER_M
SIDE: Final = 1024 * M  # of a square
ROAD: Final = 16 * M  # on each side of it, so between two there is twice that
DEEP: Final = 512 * M  # how far up and down from the house a lot goes
RINGS: Final = 8  # of squares that are kept for homes, round each start. A world with a single one has more of them: see valleys.py
OPEN: Final = 1  # and how many of those are everyone's
YARD: Final = 32 * M  # each way from its middle. Nothing grows there by itself
CLEARING: Final = 200 * M  # each way from a start that is the only one. No tree stands there, so that whoever comes in sees the lake and the mountains
LEVEL: Final = 4 * M  # no yard is less even than this
AWAY: Final = 30 * 86400.0  # seconds until a home that nobody ever touched goes to somebody else
VISIT: Final = 600  # whoever has played for fewer seconds than this only looked in
AFTER_VISIT: Final = 86400.0  # and their home waits no longer than this. Otherwise names that nobody plays could take all the land there is
SEEN: Final = 3000 * M  # homes nearer than this are put up on a player's own machine
_AT_ONCE: Final = 1200 * M  # and nearer than this at once, however many there are
_CELL: Final = 16  # yards are looked up by squares of 64 m


@cache
def squares(rings: int) -> tuple[tuple[int, int], ...]:
    """Those for homes round a start, the nearest first."""
    return tuple(sorted(((i, j) for i in range(-rings, rings + 1) for j in range(-rings, rings + 1) if max(abs(i), abs(j)) > OPEN),
                        key=lambda each: (max(map(abs, each)), each[0] ** 2 + each[1] ** 2, each)))


SQUARES: Final = squares(RINGS)


class Lots:
    """Every lot of one world."""

    def __init__(self) -> None:
        self.starts: tuple[tuple[int, int], ...] = ()  # none, and there are no lots in this world
        self.rings = RINGS
        self.cleared: tuple[tuple[int, int], ...] = ()  # starts with a clearing
        self.all: dict[tuple[int, int, int], Lot] = {}
        self.gone: set[int] = set()  # pieces that a home began with, and that somebody took away
        self.put_up: dict[tuple[int, int, int], dict[int, Work]] = {}  # what each home began with, where that is worked out
        self.barren: set[tuple[int, int, int]] = set()  # squares with no room for a home by nature: the sea, or a mountain. Found out as they are asked about
        self._yards: dict[tuple[int, int], list[Lot]] = {}

    def put(self, now: Lot | None, was: Lot | None) -> None:
        if was is not None:
            self.all.pop(was.key, None)
        if now is not None:
            self.all[now.key] = now
        self._yards = {}
        for lot in self.all.values():
            for cell in {(lot.x + dx >> _CELL, lot.y + dy >> _CELL) for dx in (-YARD, YARD) for dy in (-YARD, YARD)}:
                self._yards.setdefault(cell, []).append(lot)

    def square(self, x: int, y: int) -> tuple[int, int, int, int] | None:
        """Which square this is in, and how far it is from there to its edge. Nothing if it is far from every start."""
        for start, at in enumerate(self.starts):
            east, north = apart(*at, x, y)
            across, along = (east + SIDE // 2) // SIDE, (north + SIDE // 2) // SIDE
            if max(abs(across), abs(along)) <= self.rings:
                return start, across, along, SIDE // 2 - max(abs(east - across * SIDE), abs(north - along * SIDE))
        return None

    def kept(self, x: int, y: int) -> bool:
        """Is this land for homes, so that nobody else builds there?"""
        return self.square(x, y) is not None

    def at(self, x: int, y: int, z: int | None = None) -> Lot | None:
        """Whose land this is, if it is anybody's."""
        found = self.square(x, y) if self.all else None
        lot = self.all.get(found[:3]) if found and found[3] > ROAD else None
        return lot if lot is not None and (z is None or abs(z - lot.z) <= DEEP) else None

    def bars(self, mark: int, x: int, y: int, z: int | None = None) -> Lot | None:
        """The lot that keeps this player from changing anything here."""
        lot = self.at(x, y, z)
        return None if lot is None or lot.lets(mark) else lot

    def of(self, mark: int) -> Lot | None:
        return next((lot for lot in self.all.values() if lot.owner == mark), None)

    def glade(self, x: int, y: int) -> bool:
        """Is this in the clearing at a start, where no tree grows?"""
        return any(max(abs(x - at[0]), abs(y - at[1])) < CLEARING for at in self.cleared)

    def yard(self, x: int, y: int) -> bool:
        """Is this beside a house, where nothing grows by itself?"""
        return any(max(abs(x - lot.x), abs(y - lot.y)) < YARD for lot in self._yards.get((x >> _CELL, y >> _CELL), ()))


def free(ground: "Ground", x: int, y: int) -> Iterator[tuple[int, int, int]]:
    """Squares that nobody has, the nearest to this place first: all of those round one start, and then round the next."""
    lots = ground.lots
    for start in sorted(range(len(lots.starts)), key=lambda n: max(map(abs, apart(*lots.starts[n], x, y)))):
        for across, along in squares(lots.rings):
            if (start, across, along) not in lots.all and (start, across, along) not in lots.barren:
                yield start, across, along


def spot(ground: "Ground", start: int, across: int, along: int) -> tuple[int, int] | None:
    """Where on a square a home goes: dry, even, untouched, and rather in the middle. Nothing if there is no such place."""
    at = ground.lots.starts[start]
    middle = at[0] + across * SIDE >> QUAD_BITS, at[1] + along * SIDE >> QUAD_BITS
    step = 2  # quads, so 8 m
    reach = (SIDE // 2 - ROAD >> QUAD_BITS) // step
    row = np.arange(-reach, reach + 1, dtype=np.int64) * step
    qx, qy = np.meshgrid(middle[0] + row, middle[1] + row)
    height = terrain.grow(ground.seed, qx, qy, step, wet=terrain.CUT).height
    wide = 2 * (YARD >> QUAD_BITS) // step + 1
    seen = np.lib.stride_tricks.sliding_window_view(height, (wide, wide))
    low, uneven = seen.min((2, 3)), np.ptp(seen, axis=(2, 3))
    n = np.arange(len(low)) - len(low) // 2
    far = np.maximum(np.abs(n[:, None]), np.abs(n[None, :])) * step * (1 << QUAD_BITS)
    cost = np.where((low > 2 * M) & (uneven <= LEVEL), uneven + far // 400, np.iinfo(np.int64).max)
    in_use = False  # by somebody. That may change, and the land does not
    for _ in range(12):
        j, i = map(int, np.unravel_index(np.argmin(cost), cost.shape))
        if cost[j, i] == np.iinfo(np.int64).max:
            break
        x, y, _ = settled(int(qx[0, i + wide // 2]) << QUAD_BITS, int(qy[j + wide // 2, 0]) << QUAD_BITS, 0)
        used = _used(ground, x, y)
        if not used and _free(ground, x, y):
            return x, y
        in_use |= used
        cost[max(j - 4, 0) : j + 5, max(i - 4, 0) : i + 5] = np.iinfo(np.int64).max
    if not in_use:
        ground.lots.barren.add((start, across, along))
    return None


_YARDS: Final = tuple((dx, dy) for dx in (-YARD, -YARD // 2, 0, YARD // 2, YARD) for dy in (-YARD, -YARD // 2, 0, YARD // 2, YARD))


def _used(ground: "Ground", x: int, y: int) -> bool:
    """Has anybody built or dug there?"""
    return bool(ground.works.near(x, y, YARD)) or any(ground.broken(x + dx, y + dy) for dx, dy in _YARDS)


def _free(ground: "Ground", x: int, y: int) -> bool:
    """Is it dry, and clear of old walls and of the edge of a face?"""
    return not any(home(x + dx, y + dy)[:2] != (x + dx, y + dy) or ruins.site(ground.seed, x + dx, y + dy)
                   or ground.water(x + dx, y + dy) > ground.height(x + dx, y + dy) - M for dx, dy in _YARDS)


# ---- what stands there at first. Metres from the middle of the yard, east and north

_HOUSE: Final = (-14.0, 14.0, 3)  # its middle, and how many times 3 m it is long. Both are 6 m deep, with the door to the south
_STORE: Final = (14.0, 14.0, 4)
_FIELD: Final = (0.0, -12.0, 8)  # as many times 3 m along each side of the fence
_FIRE: Final = (0.0, 9.0)


def begun(ground: "Ground", lot: Lot) -> dict[int, Work]:
    """Every piece that a home begins with."""
    made: dict[int, Work] = {}

    def put(name: str, x: float, y: float, z: int, turn: int = 0) -> None:
        kind, at = BY_NAME[name], settled(lot.x + round(x * M), lot.y + round(y * M), z)
        number = numbered(kind, *at, turn)
        made[number] = Work(number, kind, *at, turn, lot.owner, stands=True)

    def ground_at(x: float, y: float) -> int:
        return ground.height(lot.x + round(x * M), lot.y + round(y * M))

    def hall(at: tuple[float, float, int], skin: str, window: str, door: str) -> int:
        """Four walls, a floor and a roof on a stone foot, with steps up to the door. Gives back how high the floor lies."""
        cx, cy, long = at
        half = 1.5 * long
        round_about = [ground_at(cx + half * a / 4, cy + 3 * b / 2) for a in range(-4, 5) for b in range(-2, 3)]
        floor = -(-(max(round_about) + M // 4) // (M // 4)) * (M // 4)
        courses = -(-(floor - M // 4 - min(round_about)) // M)
        rows = [cx - half + 1.5 + 3 * n for n in range(long)]
        way_in = rows[(long - 1) // 2]
        edge = [(x, y, 0) for x in rows for y in (cy - 3, cy + 3)] + [(x, y, 1) for x in (cx - half, cx + half) for y in (cy - 1.5, cy + 1.5)]
        for x, y, turn in edge:
            for n in range(courses):
                put("stone half wall", x, y, floor - M // 4 - (n + 1) * M, turn)
            opens = x == way_in and y == cy - 3
            put(f"{skin}doorway" if opens else window if not turn and x != way_in else f"{skin}wall", x, y, floor, turn)
        put(door, way_in, cy - 3, floor)
        for x in rows:
            for side in (-1.5, 1.5):
                put(f"{skin}floor", x, cy + side, floor)
                put("roof", x, cy + side, floor + 3 * M, 0 if side < 0 else 2)
        for side in (-1, 1):  # under the ends of the roof
            put(f"{skin}gable", cx + side * half, cy - 1.5, floor + 3 * M, 1)
            put(f"{skin}gable", cx + side * half, cy + 1.5, floor + 3 * M, 3)
        n = 1
        while (top := floor - n * M // 2) > ground_at(way_in, cy - 2.5 - n) + M // 8 and n < 12:
            put("stone cube", way_in, cy - 2.5 - n, top - M)
            n += 1
        for side in (-1.5, 1.5):
            put("torch", way_in + side, cy - 4, ground_at(way_in + side, cy - 4))
        return floor

    x, y, _ = _HOUSE
    floor = hall(_HOUSE, "", "window", "door")
    put("bed", x - 3.5, y + 1.5, floor)
    put("chest", x + 3.5, y + 2, floor)
    put("bench", x + 3, y - 2, floor)
    put("wall torch", x, y + 2.5, floor + 3 * M // 2)
    x, y, _ = _STORE
    floor = hall(_STORE, "stone ", "stone wall", "gate")
    for n in range(4):
        put("chest", x - 4.5 + 3 * n, y + 2, floor)
    for side in (-1, 1):
        put("chest", x + side * 5, y - 0.5, floor, 1)
    put("wall torch", x - 3, y + 2.5, floor + 3 * M // 2)
    put("wall torch", x + 3, y + 2.5, floor + 3 * M // 2)
    x, y, long = _FIELD
    half = 1.5 * long
    for n in range(long):
        at = n * 3 - half + 1.5
        for east, north, turn in ((x + at, y - half, 0), (x + at, y + half, 0), (x - half, y + at, 1), (x + half, y + at, 1)):
            if (n, north) != (long // 2, y + half):  # the way in
                put("fence", east, north, ground_at(east, north), turn)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            east, north = x + i * (half - 0.5), y + j * (half - 0.5)
            put("torch" if i or j else "farm sign", east, north, ground_at(east, north))
    put("campfire", *_FIRE, ground_at(*_FIRE))
    return made


def bed(pieces: dict[int, Work]) -> Work:
    return next(work for work in pieces.values() if work.piece.name == "bed")


def doorstep(ground: "Ground", lot: Lot) -> tuple[int, int, int]:
    """Where somebody stands who comes home: before the fire, with the house in sight."""
    x, y = lot.x + round(_FIRE[0] * M), lot.y + round((_FIRE[1] - 6) * M)
    return x, y, ground.height(x, y)


def near(ground: "Ground", x: int, y: int) -> list[Lot]:
    """Homes that are not put up yet and ought to be: all that are close, or else the closest one in sight."""
    lots = ground.lots
    waiting = sorted((max(map(abs, apart(x, y, lot.x, lot.y))), key) for key, lot in lots.all.items() if key not in lots.put_up)
    return [lots.all[key] for n, (far, key) in enumerate(waiting) if far < _AT_ONCE or n == 0 and far < SEEN]
