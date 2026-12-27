"""Pools: wide, shallow water that monsters walk out of, until it is their time.

A pool is dug when somebody first comes near the place, and its time starts then: anything from
five minutes to a week. Out of it come waves, each one larger than the last. When its time is
up everything left in it comes at once, and the pool is gone. What came out is not.

Its time is the world's, not the player's, so it runs whether or not anyone is near, or even
playing. Nothing has to tick for that. What was missed is worked out when someone comes back.
"""

import math
import random
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

import numpy as np

from .caves import LATTICE, PATCH
from .cells import Removal
from .ground import Ground
from .life import POINT
from .nests import Cell, Spot
from .planet import home
from .ring import QUAD_BITS, STEPS_PER_M

M: Final = STEPS_PER_M
SHORTEST, LONGEST = 5 * 60, 7 * 24 * 60 * 60  # seconds
CHANCE: Final = 0.3  # of the places where something gathers, how many are pools
WAITING: Final = 24  # as many as will be standing round one that nobody has been to for a while
CROWD: Final = 40  # out of one pool at once. With more than that, the next wait for room
BALL: Final = 2 * M  # a basin is dug with these, side by side
DEEP: Final = M

FED: Final = 120.0  # seconds a spirit fire takes to burn down by half
CLEAN: Final = 3.0  # seconds a cleansed pool is still there, for all to see

type PoolSeen = tuple[int, int, int, int, int, int, int]  # where, how wide, how near its time and how near clean, of 256, and whether it is magma
type Clock = Callable[[], float]
type Way = tuple[tuple[int, int, int], ...]


@dataclass(slots=True)
class Pool:
    cell: Cell
    x: int
    y: int
    z: int  # of the water's surface
    wide: int  # from the middle to the edge
    born: float
    ends: float
    waves: int
    done: int = 0  # waves that have come
    over: bool = False
    held: list[int] = field(default_factory=list[int])  # the sizes of those out of it, while nobody is near
    queue: list[int] = field(default_factory=list[int])  # and of those about to climb out
    awake: bool = False
    way: Way = ()  # out of the cave it lies in
    fire: float = 0.0  # mana given to the spirit fire over it
    lit: float = 0.0  # when that was so
    fed_by: set[int] = field(default_factory=set[int])
    clean: float = 0.0  # when it was cleansed
    stilled: int = 0  # waves that never came, because somebody took their time away
    level: int = 0  # of what comes out of it, by the volcano
    molten: bool = False  # it is one of magma

    def part(self, now: float) -> int:
        """How far along it is, of 256."""
        return min(max(int((now - self.born) * 256 / (self.ends - self.born)), 0), 256)

    def due(self, now: float) -> list[int]:
        """How many come in each wave that is due by now, and count those as come. One at first, then
        two, then three."""
        whole = min(int((now - self.born) * (self.waves + 1) / (self.ends - self.born)), self.waves)
        waves = list(range(self.done + 1, whole + 1))
        self.done = max(whole, self.done)
        return waves

    @property
    def price(self) -> int:
        """What it takes to cleanse it, twice as much for every metre: one monk can manage a small one."""
        return round(10 * POINT * 2 ** (self.wide / M))

    def burning(self, now: float) -> float:
        """What is left of the fire. It has to be fed faster than it dies."""
        return float(self.fire * 0.5 ** (max(now - self.lit, 0.0) / FED))

    def feed(self, amount: int, by: int, now: float) -> bool:
        """More mana on the fire. True if that was enough."""
        self.fire, self.lit = self.burning(now) + amount, now
        self.fed_by.add(by)
        if self.fire < self.price:
            return False
        self.over, self.clean, self.queue = True, now, []
        return True

    def hasten(self, now: float) -> None:
        """An eighth of the time it has left is gone, or a minute if that is more. A wave that would have
        come in it never does, and is missing from the horde as well."""
        left = max(self.ends - now, 0.0)
        less = min(max(left / 8, 60.0), max(left - 5.0, 0.0))
        whole = min(int((now + less - self.born) * (self.waves + 1) / (self.ends - self.born)), self.waves)
        self.stilled += max(whole - self.done, 0)
        self.done = max(self.done, whole)
        self.born, self.ends = self.born - less, self.ends - less

    @property
    def horde(self) -> int:
        """And how many when it overflows."""
        return 2 * (self.waves - self.stilled) + self.wide // M


def lasts(dice: random.Random) -> float:
    """As often minutes as hours, and as often hours as days."""
    return float(SHORTEST * (LONGEST / SHORTEST) ** dice.random())


def dig(ground: Ground, cell: Cell, spot: Spot, dice: random.Random, now: float) -> tuple[Pool, list[Removal]] | None:
    """A pool at this spot, and the basin to dig for it. Nothing if the ground is too steep to hold water."""
    under = ground.height(spot.x, spot.y) - spot.z > 2 * M
    wide = min(dice.randint(3 * M, 7 * M), spot.room if under else 7 * M)
    while wide >= 5 * M // 2:
        rim = [_floor(ground, spot, math.tau * i / 12, wide, under) for i in range(12)]
        if max(rim) - min(rim) < (2 * M if under else 3 * M // 2):
            break
        wide -= M
    else:
        return None
    level = min(rim) - M // 4
    holes: list[Removal] = []
    rings = max(1, round((wide - 3 * M // 2) / (17 * M / 10)))
    for ring in range(rings + 1):
        far = (wide - 3 * M // 2) * ring // rings
        count = max(1, round(math.tau * far / (17 * M / 10)))
        for i in range(count):
            turn = math.tau * (i + ring / 2) / count
            x, y, _ = home(spot.x + round(math.sin(turn) * far), spot.y + round(math.cos(turn) * far))
            deep = DEEP - DEEP * ring // (3 * rings)
            holes.append(Removal(x, y, level - deep + BALL, BALL))
    pool = Pool(cell, spot.x, spot.y, level, wide, now, now + lasts(dice), dice.randint(6, 10), awake=True)
    return pool, holes


def _floor(ground: Ground, spot: Spot, turn: float, far: int, under: bool) -> int:
    x, y = spot.x + round(math.sin(turn) * far), spot.y + round(math.cos(turn) * far)
    if not under:
        return ground.height(x, y)
    # Where a cave's wall is nearer than that, its foot will do.
    while far > M and ground.solid(x, y, spot.z + M):
        far -= M // 2
        x, y = spot.x + round(math.sin(turn) * far), spot.y + round(math.cos(turn) * far)
    return ground.footing(x, y, spot.z + M)


def way_out(ground: Ground, x: int, y: int, z: int) -> Way:
    """From somewhere in a cave to the nearest mouth, along the cave. Empty if there is no way.

    A cave is balls that overlap, so a way through it is a way from ball to ball.
    """
    caves = ground.field.caves
    wide = LATTICE * PATCH << QUAD_BITS
    px, py = x // wide, y // wide
    found = [patch for i in (-1, 0, 1) for j in (-1, 0, 1) if (patch := caves.patch(px + i, py + j)) is not None]
    if not found:
        return ()
    balls = np.concatenate([np.stack([p.x, p.y, p.z, p.radius], axis=-1) for p in found])
    mouths = np.concatenate([p.mouths for p in found])
    balls = balls[np.abs(balls[:, :2] - (x, y)).max(axis=1) < 300 * M]
    if not len(balls) or not len(mouths):
        return ()
    place, radius = balls[:, :3].astype(np.float64), balls[:, 3].astype(np.float64)
    start = int(np.argmin(((place - (x, y, z)) ** 2).sum(axis=1)))
    ends: set[int] = set()
    for mouth in mouths:
        gap = np.sqrt(((place - mouth) ** 2).sum(axis=1))
        if gap.min() < 4 * M:  # a mouth in reach, not one of some other cave
            ends.add(int(np.argmin(gap)))
    came: dict[int, int] = {start: start}
    ahead = deque([start])
    while ahead:
        at = ahead.popleft()
        if at in ends:
            way = [at]
            while way[-1] != start:
                way.append(came[way[-1]])
            way.reverse()
            steps = [way[0]]
            for each in way[1:]:  # no need to stop at every one
                if float(np.abs(place[each] - place[steps[-1]]).max()) > 3 * M or each == way[-1]:
                    steps.append(each)
            return tuple((int(balls[s, 0]), int(balls[s, 1]), int(balls[s, 2])) for s in steps)
        gap = np.sqrt(((place - place[at]) ** 2).sum(axis=1))
        for each in np.flatnonzero(gap < (radius + radius[at]) * 0.8).tolist():
            if each not in came:
                came[each] = at
                ahead.append(each)
    return ()
