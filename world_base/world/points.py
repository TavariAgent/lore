"""The end of a blade that is held out, and whoever runs onto it.

A body on the move carries joules, half of what it weighs times its speed twice over: 75 kg at a sprint of 9 m/s are about 3,000 J, and a sword's blow is 320 J. Whoever holds a blade
back has its end between them and what comes, so both of them bring theirs: one who runs at somebody with a blade out strikes with what they run with, and one who runs onto it does it
to themselves. That is what a joust is, and why nobody should rush at a blade that waits for them.

So that it stays something one does on purpose:

- It has to be out for a moment (`SETS`), and point at them (`CONE`). It costs a little breath, and nobody holds one without.
- The two have to close at more than `STARTS`: nobody is hurt by walking into a friend.
- Only a part of the joules counts (`COUNTS`), nobody's speed for more than `MOST_SPEED`, and never more harm than `MOST`.
- Once for each time it is held back.
- A hammer has no point, and neither do bare hands.

What leaps does so on its own machine's word and on the server's alike, so there the rule is part of the landing (combat.py). Where two bodies run, only the server knows both: it looks
every beat, and tells it ahead like any other blow (`Server._run_points`).
"""

from __future__ import annotations

from math import isqrt
from typing import TYPE_CHECKING, Final

from . import blows
from .body import TICKS
from .combat import MELEE
from .energy import FORCE, harm
from .life import POINT, Life
from .planet import apart
from .ring import STEPS_PER_M as M
from .things import DAGGERS, GREATSWORD, SWORD, worth

if TYPE_CHECKING:
    from .confirm import Person

POINTED: Final = (SWORD, GREATSWORD, DAGGERS)
SETS: Final = 20  # ticks a blade has to be out before its end is steady. A quick swing is over by then
HOLDS: Final = POINT  # stamina a second, from then on
CONE: Final = 85  # percent: how much of the way to them lies along the blade, at least. That is some 30 degrees to any side
STARTS: Final = 6 * M  # a second
MOST_SPEED: Final = 12 * M
COUNTS: Final = 4  # one part in so many of the joules goes into the wound
MOST: Final = 40 * POINT
STEP: Final = 8  # ticks between two places in `Life.trod`

type Way = tuple[int, int]  # east and north


def out(life: Life, tick: int) -> bool:
    """Is there a point to run onto?"""
    return life.held in POINTED and life.cocked >= 0 and tick - life.cocked >= SETS and not (life.winded or life.down)


def faces(look: tuple[int, int, int], to: tuple[int, int, int]) -> bool:
    """Is what lies that way in front of a blade that points like this?"""
    along = sum(a * b for a, b in zip(look, to, strict=True))
    return along > 0 and along * 100 >= CONE * isqrt(sum(a * a for a in look) * sum(b * b for b in to))


def ran(who: Person) -> Way:
    """How fast they go, in steps a second, by where they were in the last quarter of a second."""
    trod = who.life.trod
    if len(trod) < 4 or who.life.down:
        return 0, 0
    east, north = apart(*trod[:2], *trod[-2:])
    over = (len(trod) // 2 - 1) * STEP
    return (0, 0) if max(abs(east), abs(north)) * TICKS > 2 * MOST_SPEED * over else (east * TICKS // over, north * TICKS // over)  # nobody ran that


def closing(at: Way, mine: Way, theirs: Way) -> tuple[int, int]:
    """How fast each of two comes nearer to the other, who is `at` from the first. One who backs away takes that off the other's."""
    long = max(isqrt(at[0] * at[0] + at[1] * at[1]), 1)
    a, b = (mine[0] * at[0] + mine[1] * at[1]) // long, -(theirs[0] * at[0] + theirs[1] * at[1]) // long
    return max(a + min(b, 0), 0), max(b + min(a, 0), 0)


def meets(at: tuple[int, int, int], look: tuple[int, int, int], reach: int, ticks: int, mine: tuple[int, Way], theirs: tuple[int, Way]) -> int:
    """The harm if, in so many ticks, somebody who is `at` from a blade that points like this will be on its end. Both by their weight and how fast they go."""
    near, far = closing(at[:2], mine[1], theirs[1])
    if near + far < STARTS or isqrt(at[0] * at[0] + at[1] * at[1]) - (near + far) * ticks // TICKS > reach or abs(at[2]) > 2 * M or not faces((*look[:2], 0), (*at[:2], 0)):
        return 0
    return runs_through((mine[0], near), (theirs[0], far))


def runs_through(*bodies: tuple[int, int]) -> int:
    """The harm of it, in 64ths of a point, of everybody's weight in kilograms and speed in steps a second."""
    if sum(speed for _, speed in bodies) < STARTS:
        return 0
    joules = sum(weight * min(speed, MOST_SPEED) ** 2 for weight, speed in bodies) // (2 * M * M)
    return min(harm(FORCE, joules // COUNTS), MOST)


def reach(held: int) -> int:
    return MELEE[held].reach + M // 3  # to their skin, not their middle


def weight(who: Person) -> int:
    from . import wagons  # whose rules need `confirm`, and that needs this
    return blows.WEIGHT + wagons.weight(who.life.bag) // 10


def sharpened(life: Life, hurt: int) -> int:
    """And with what is in their hands."""
    return hurt * worth(life, life.held) // 100


def brings(life: Life, hurt: int) -> blows.Marks:
    return blows.marks(blows.POINT, hurt, FORCE, life)
