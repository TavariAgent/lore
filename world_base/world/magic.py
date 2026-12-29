"""Magic that leaves the hand. For now, one flame.

It need not fly straight. While it gathers, the way the mouse slides is kept, as a trail. Let go,
and the flame plays that trail back as it flies, always drawn in again toward what it was aimed
at, so it starts from the hand and ends on the mark whatever it did between. A flick bends it into
an arc, and a circle makes it loop.

A flame flies on the server, like a creature, among the creatures as they really are. The
player's own machine flies the same flame through what it can see, so nothing seems to wait;
only what the server's flame does counts.

Fire takes away as much of a slime as its force is worth, as a blade does, but it boils it
off instead of cutting it, so what is left stays in one piece.

An arrow is quicker than a flame, and falls on its way: a little from a full draw, four times that from a weak one.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from math import isqrt
from typing import Final, NamedTuple, Protocol

from .blade import LOOK, Way, cross, length
from .energy import COLD, FORCE, HEAT, joules
from .ground import Ground
from .life import POINT
from .planet import apart, home
from .ring import STEPS_PER_M

M: Final = STEPS_PER_M
GATHER: Final = 96  # ticks of holding it back that make the largest
LEAST_COST, MOST_COST = 5 * POINT, 20 * POINT
LEAST_HURT, MOST_HURT = 12 * POINT, 48 * POINT
LEAST_WIDE, MOST_WIDE = 2 * M, 5 * M
ARROW_KIND: Final = 3
COLD_KINDS: Final = (ARROW_KIND, 6, 7)  # an arrow, and what flies from the tide and the moss staff: everything else is fire
ENERGY: Final = {ARROW_KIND: FORCE, 6: COLD, 7: FORCE}  # and what hurts in it, if it is not heat
QUICK: Final = 2  # an arrow goes this many times as fast
FALLS: Final = 6  # metres a second, each second, that an arrow of a full draw falls faster
LIMP: Final = 4  # and one of hardly any draw so many times that
SPEED: Final = 28 * M // 64  # a tick
RANGE: Final = 160  # ticks: 70 m
GIRTH: Final = 3 * M // 10
BENDS: Final = 16  # places kept of a trail
SHARPEST: Final = 1 << 16  # how far from the aim one may be, as a direction
SWAY: Final = 3  # how much of it is flown, in halves

type Trail = tuple[tuple[int, int], ...]  # right and up of the aim, as directions, oldest first


class Cast(NamedTuple):
    """A flame as it leaves the hand."""

    x: int
    y: int
    z: int
    way: Way
    power: int  # of 256
    hurt: int  # to whatever is in the middle of it
    far: int  # to what it was aimed at
    trail: Trail
    kind: int = 1  # what it was let go from: see combat.IN_HAND
    broad: int = 100  # percent of the usual reach of its burst


class Target(Protocol):
    @property
    def x(self) -> int: ...
    @property
    def y(self) -> int: ...
    @property
    def z(self) -> int: ...
    @property
    def size(self) -> int: ...


@dataclass(slots=True)
class Flame:
    number: int
    by: int
    x: int
    y: int
    z: int
    way: Way
    power: int
    hurt: int
    far: int = RANGE * SPEED
    trail: Trail = ()
    kind: int = 1
    broad: int = 100
    keen: bool = False  # it does more than it should: see combat.Keen
    flown: int = 0  # ticks
    start: tuple[int, int, int] | None = None


def lit(cast: Cast, number: int, by: int) -> Flame:
    """The flame a cast sets flying."""
    return Flame(number, by, cast.x, cast.y, cast.z, cast.way, cast.power, cast.hurt, cast.far, cast.trail, cast.kind, cast.broad)


@dataclass(frozen=True, slots=True)
class Burst:
    """Where a flame went out, all at once."""

    x: int
    y: int
    z: int
    wide: int
    power: int
    by: int
    kind: int = 1
    joules: int = 0  # of what it lets go in the middle, if it can set anything alight


def cost(power: int) -> int:
    return LEAST_COST + (MOST_COST - LEAST_COST) * power // 256


def power_for(ticks: int, mana: int) -> int | None:
    """How strong a flame held back this long is, or as strong as there is mana for."""
    if mana < LEAST_COST:
        return None
    return min(ticks * 256 // GATHER, 256, (mana - LEAST_COST) * 256 // (MOST_COST - LEAST_COST))


def wide(power: int) -> int:
    return LEAST_WIDE + (MOST_WIDE - LEAST_WIDE) * power // 256


def bent(trail: Trail, far: int, along: int) -> tuple[int, int]:
    """How far right and up of the straight way a flame is, `along` the way to its mark."""
    if len(trail) < 2 or not 0 < along < far:
        return 0, 0
    last = len(trail) - 1
    at, rest = divmod(along * last * 256 // far, 256)
    (r0, u0), (r1, u1) = trail[at], trail[min(at + 1, last)]
    # From where the slide began, and less the nearer the mark: nothing at either end.
    right = r0 + (r1 - r0) * rest // 256 - trail[0][0]
    up = u0 + (u1 - u0) * rest // 256 - trail[0][1]
    scale = far * (far - along) // far * SWAY
    return right * scale // (2 * LOOK), up * scale // (2 * LOOK)


def fallen(power: int, halves: int) -> int:
    """How far an arrow has dropped below its aim after so many half ticks, in steps. The weaker the draw, the more."""
    return M * FALLS * (256 * LIMP - (LIMP - 1) * power) * halves * halves // (256 * 2 * 128 * 128)


def _at(flame: Flame, start: tuple[int, int, int], along: int) -> tuple[int, int, int]:
    way = flame.way
    flat = isqrt(way[0] * way[0] + way[1] * way[1])
    right = (way[1] * LOOK // flat, -way[0] * LOOK // flat, 0) if flat > LOOK // 64 else (LOOK, 0, 0)
    over = cross(right, way)
    long = max(length(over), 1)
    aside, above = bent(flame.trail, flame.far, along)
    x, y, z = (at + (part * along + r * aside) // LOOK + o * above // long
               for at, part, r, o in zip(start, way, right, over, strict=True))
    return x, y, z


def fly(flame: Flame, ground: Ground, near: Iterable[Target], ticks: int) -> Burst | None:
    """Move a flame on. Returns what became of it if it met something, or went as far as it goes."""
    around = list(near)
    if flame.start is None:
        flame.start = flame.x, flame.y, flame.z
    pace = SPEED * (QUICK if flame.kind == ARROW_KIND else 1)
    for _ in range(ticks):
        flame.flown += 1
        for half in (1, 2):  # a bend makes for long steps
            halves = flame.flown * 2 - 2 + half
            x, y, z = _at(flame, flame.start, halves * pace // 2)
            if flame.kind == ARROW_KIND:
                z -= fallen(flame.power, halves)
            water = ground.water(x, y)
            wet = z < water and ground.height(x, y) < water
            if wet or ground.solid(x, y, z) or flame.flown > RANGE:
                break  # it goes out where it still was, not inside the wall
            flame.x, flame.y, _ = home(x, y)
            flame.z = z
            if any(gap(flame, each) < GIRTH for each in around):
                break
        else:
            continue
        return Burst(flame.x, flame.y, flame.z, M // 2 if flame.kind == ARROW_KIND else wide(flame.power) * flame.broad // 100, flame.power, flame.by, flame.kind,
                     0 if flame.kind in COLD_KINDS else joules(HEAT, flame.hurt))
    return None


def gap(at: Flame | Burst, each: Target) -> int:
    """From here to the skin of something."""
    dx, dy = apart(at.x, at.y, each.x, each.y)
    dz = each.z + each.size // 2 - at.z
    return isqrt(dx * dx + dy * dy + dz * dz) - each.size * 5 // 8


def scorched(burst: Burst, hurt: int, ground: Ground, each: Target) -> int:
    """What a burst does to something: all of it in the middle, half at the rim, none behind a wall."""
    far = max(gap(burst, each), 0)
    if far > burst.wide:
        return 0
    dx, dy = apart(burst.x, burst.y, each.x, each.y)
    dz = each.z + each.size // 2 - burst.z
    for part in range(1, 8):
        if ground.solid(burst.x + dx * part // 8, burst.y + dy * part // 8, burst.z + dz * part // 8):
            return 0
    return hurt - hurt * far // (2 * burst.wide)
