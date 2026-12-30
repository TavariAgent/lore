"""A swing: two looks, and the time between them.

The first click holds the weapon where it is. The mouse is swiped, and the second click, or
letting go, throws the weapon from the first place through the second. A long way and a
short time make a strong blow, a dawdle makes a weak one. Two looks nearly the same are a
stab.

A blade moves in the flat sheet between the two looks, so whether it meets something is a
few whole-number products, the same on every machine. A server needs nothing else to judge
a swing, and two swings are all it will need to judge a parry.
"""

import math
from dataclasses import dataclass
from math import isqrt
from typing import Final

LOOK: Final = 1 << 16  # length of a direction to look in
FULL_SWIPE: Final = 84_000  # straight from tip to tip of an 80 degree swipe: longer adds nothing
FULL_PACE: Final = 4_500  # of that, a tick: 80 degrees in 0.3 s. Quicker adds nothing either
STAB: Final = 7_000  # under 6 degrees it is a stab
SWEEP: Final = 10  # ticks the blade is on its way, for the eye and for parries to come

type Way = tuple[int, int, int]  # east, north, up


@dataclass(frozen=True, slots=True)
class Arc:
    start: Way
    end: Way  # past where the second click was, by as much as the force carries it
    force: int  # of 256

    @property
    def stab(self) -> bool:
        return length(less(self.end, self.start)) < STAB

    @property
    def travel(self) -> Way:
        """The way the blade goes."""
        return self.end if self.stab else less(self.end, self.start)


def less(a: Way, b: Way) -> Way:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def dot(a: Way, b: Way) -> int:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Way, b: Way) -> Way:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def length(a: Way) -> int:
    return isqrt(dot(a, a))


def angles(way: Way) -> tuple[int, int]:
    """The way as two angles, clockwise from north and up, a full turn being 65536. Only for others to see: no rule may ask."""
    east, north, up = way
    return round(math.atan2(east, north) / math.tau * 65536) % 65536, round(math.atan2(up, math.hypot(east, north)) / math.tau * 65536)


def is_look(way: Way) -> bool:
    return abs(length(way) - LOOK) <= 2


def throw(start: Way, look: Way, ticks: int, heft: int = 0) -> Arc | None:
    """The swing two looks make, or nothing if they are too far apart to join by one arc. Something with `heft` is not quick:
    it gathers its force while it is held back, for so many ticks, and how fast the swipe is does not matter."""
    swipe = length(less(look, start))
    if dot(start, look) < -LOOK * LOOK * 9 // 10:
        return None
    ready = min(max(ticks, 0) * 256 // heft, 256) if heft else 256
    if swipe < STAB:
        return Arc(look, look, ready // 2)
    far = min(swipe, FULL_SWIPE) * 256 // FULL_SWIPE
    pace = min(swipe // max(ticks, 1), FULL_PACE) * 256 // FULL_PACE
    force = far * (ready if heft else pace) >> 8
    on = tuple(b * 4 * 256 + (b - a) * force for a, b in zip(start, look, strict=True))
    long = isqrt(sum(part * part for part in on))
    east, north, up = (part * LOOK // long for part in on)
    return Arc(start, (east, north, up), force)


def meets(arc: Arc, to: Way, round_: int) -> int | None:
    """How far along the arc (0 at the start) the blade meets a ball at `to`, if it does.

    `round_` is how wide the ball is. How far the blade reaches is for the caller to ask.
    """
    if arc.stab:
        along = dot(to, arc.end) // LOOK
        return 0 if along > 0 and dot(to, to) - along * along < round_ * round_ else None
    sheet = cross(arc.start, arc.end)
    flat = length(sheet)
    if abs(dot(to, sheet)) > round_ * flat or dot(to, (arc.start[0] + arc.end[0], arc.start[1] + arc.end[1],
                                                       arc.start[2] + arc.end[2])) <= 0:
        return None
    # How far it lies inside each end of the arc, measured in the sheet.
    after = dot(cross(arc.start, to), sheet) // (LOOK * flat)
    before = dot(cross(to, arc.end), sheet) // (LOOK * flat)
    if after < -round_ or before < -round_:
        return None
    return max(after, 0) * 1024 // max(max(after, 0) + max(before, 0), 1)
