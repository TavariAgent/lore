"""What a blow does beside the harm: it shoves, it opens wounds, it breaks bones.

Every blow is so many joules (energy.py), and what deals it decides how they are spent. One row for each thing that hits, in percent:

- **cuts** is plain harm, and what metal stops best.
- **gouges** goes in deep: the wound bleeds on, and one gouge adds to the last.
- **breaks** goes through metal into the bones. Enough of it at once breaks an arm or a leg, or lands on the head: see injuries.py.
- **pushes** does no harm. It moves whoever is hit, by the square root of it over what they weigh, and neither a shield nor armour takes any of it.

A weapon's damage is the part that harms, so the push comes on top, at the share the row gives. Heat, cold and lightning weigh nothing: a flame has joules by the thousand and hardly moves
anyone, so for those only the small, fixed `shove` counts. What gear adds raises one column (`mods.py`: "gouges", "breaks", "pushes").

**A shove moves people, it does not hold them.** It takes no swing away and slows no hand. Only what is broken does that.

To add something that hits, add a row, and give its number to whatever deals the blow.
"""

from math import isqrt
from typing import Final, NamedTuple

from . import mods
from .body import TICKS
from .energy import BLAST, FORCE, joules
from .life import Life
from .ring import STEPS_PER_M as M
from .things import WAR_HAMMER


class Hit(NamedTuple):
    """How one kind of blow spends its joules, in percent of all of them."""

    cuts: int
    gouges: int
    breaks: int
    pushes: int
    shove: int = 0  # and joules of push that are always the same, whatever the blow


class Marks(NamedTuple):
    """What one blow brings along: joules of push, and in percent of its harm what gouges and what breaks."""

    push: int = 0
    gouges: int = 0
    breaks: int = 0


SHOT, CLAWS, FANGS, HORN, SLAM, CRUSH, BOLT, BLOWN, POINT = range(10, 19)  # the first ten are what is in a hand, and so is the last row: by the numbers of combat.IN_HAND
_MAGIC: Final = Hit(100, 0, 0, 0, 84)
HITS: Final[dict[int, Hit]] = dict(zip((*range(19), WAR_HAMMER), (
    Hit(75, 10, 5, 10), _MAGIC, Hit(40, 0, 20, 40), Hit(15, 75, 0, 10), Hit(30, 65, 0, 5), _MAGIC, _MAGIC, _MAGIC, Hit(60, 5, 15, 20), Hit(40, 0, 30, 30),
    Hit(15, 75, 0, 10),  # an arrow
    Hit(65, 25, 0, 10), Hit(30, 60, 0, 10),  # claws and bones, and teeth
    Hit(15, 65, 5, 15),  # the horn of a rabbit
    Hit(30, 0, 30, 40),  # a slime, with all of its weight
    Hit(10, 0, 50, 40),  # a guardian
    _MAGIC, Hit(35, 20, 40, 5),  # a bolt, and a blast: of those joules most goes past
    Hit(25, 65, 5, 5),  # the end of a blade that somebody runs onto: see points.py
    Hit(0, 0, 55, 45)), strict=True))  # a war hammer: nothing of it cuts

WEIGHT: Final = 75  # kilograms of a player, without what they carry
GRIP: Final = 4 * M  # speed lost in each second of sliding, on foot. In the air it is a quarter
FASTEST: Final = 6 * M  # a second: no shove, and no row of them, is quicker than that, which is four and a half metres
BONUSES: Final = ("gouges", "breaks", "pushes")


def marks(hit: int, harm: int, kind: int = FORCE, life: Life | None = None) -> Marks:
    """What so much harm of one kind brings along, in 64ths of a point, with what gear adds if somebody strikes."""
    row = HITS[hit]
    gouges, breaks, pushes = (100 if life is None else mods.total(life, word).of(100) for word in BONUSES)
    if kind not in (FORCE, BLAST):
        return Marks(row.shove * pushes // 100)
    harms = 100 - row.pushes
    return Marks((joules(kind, harm) * row.pushes // harms + row.shove) * pushes // 100, min(row.gouges * gouges // harms, 100), min(row.breaks * breaks // harms, 100))


def told(hit: int) -> str:
    """In words, how a weapon spends its force."""
    row = HITS[hit]
    return ", ".join(f"{word} {much} %" for word, much in (("Cuts", row.cuts), ("gouges", row.gouges), ("breaks bones", row.breaks), ("shoves", row.pushes)) if much)


def speed(push: int, weight: int) -> int:
    """How fast so many joules make so many kilograms, in steps a second."""
    return min(isqrt(2 * max(push, 0) * M * M // max(weight, 1)), FASTEST)


def slides(speed_: int) -> int:
    """How far somebody goes who starts as fast as that."""
    return speed_ * speed_ // (2 * GRIP)


def scaled(part: int, whole: int, to: int) -> int:
    """One side of a way of length `whole`, made as long as `to`, and rounded alike in every direction."""
    return part * to // whole if part >= 0 else -(-part * to // whole)


def on(life: Life, grounded: bool) -> tuple[int, int]:
    """A tick of sliding: how far east and north, and what is left of it."""
    east, north = life.shoved_x, life.shoved_y
    long = isqrt(east * east + north * north)
    left = max(long - (GRIP if grounded else GRIP // 4) // TICKS, 0) if long else 0
    life.shoved_x, life.shoved_y = (scaled(east, long, left), scaled(north, long, left)) if left else (0, 0)
    return scaled(east, TICKS, 1), scaled(north, TICKS, 1)
