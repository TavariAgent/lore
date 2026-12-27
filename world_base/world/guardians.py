"""Guardians: spirits that stay.

Every spirit touched adds to a sum for its kind, `Life.ember` and so on. The sum never fades. Only
three things change it: more of the same, touching what that kind cannot bear, and a guardian
that comes, which takes it back to nothing.

Legends come by another way, further down.

**When.** Nothing before 100. From there the chance is laid out so that being answered between 100 and
200 is as likely as between 10,000 and 20,000, and by 50,000 it is certain. **What** answers leans on
the sum as well: beasts early, myths late.

The server rolls, with dice no player has. If both sides could work it out, a player's machine could wait
for the tick that wins. So a guardian is announced ahead, as an `Oath`, and both sides take it in at once.

A guardian follows until its own death, and that is for ever. It takes a share of every blow on
itself, strikes at whatever is being fought, and has one gift by its kind. It heals while its
player meditates. Kinds that cannot bear each other never walk together, so there can be three.

**Legends** ask for clicks alone, counted for each kind in `Life.met_0` and on: no streak helps. For every player
and kind the server draws one number, once, and tells nobody. It is a place in a range that runs from 1 to
1,000,000, and the legend comes at that many clicks. Any place is as likely as any other.

What moves is where the range begins. Touching what the kind cannot bear raises it, most of all when that one wore
the wrong colour, which is how something that only looks at colours gives itself away. Leaving it alone lowers
it again. If the beginning ever reaches the end there is no range left: that legend will not
come, and the player is put down for review.

One that comes is bound. It cannot die, only be spent for ten minutes, and walks beside the three. Whoever has
several chooses which.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from random import Random
from typing import TYPE_CHECKING, Final, NamedTuple

from .kinds import KINDS, PULLS, opposite
from .life import POINT, Life

if TYPE_CHECKING:
    from .confirm import Person

EARLIEST, SURE = 100, 50_000  # of the sum: nothing before the one, and nobody waits past the other
_STARTS: Final = (0.50, 0.80)  # how far along that way, by how often it doubled, each rank after the first begins
LEGEND: Final = 3  # the last rank
TOP: Final = 1_000_000  # clicks: the end of the range
CROSSED, FOOLED = 1_500, 4_000  # what each wrong touch adds to where it begins, plain or in disguise
SPARED, SAW_THROUGH = 100, 2_300  # and what each one left alone takes away
AWAY: Final = 600  # seconds a spent legend is gone
_SPREAD: Final = 0.16  # how much luck there is in it
AXES: Final = len(KINDS) // 2  # places for those that can die, and after them the one for a legend

VIGOUR: Final = (40, 90, 180, 360)  # points, by rank
BITE: Final = (3, 6, 12, 24)
REST: Final = 128  # ticks between bites
_SHARE: Final = (32, 48, 64, 80)  # of 256 of a blow

EMBER, TIDE, MOSS, GALE, DAWN, DUSK = range(6)


@dataclass(frozen=True, slots=True)
class Oath:
    """A spirit stays. Told ahead, like everything only the server can know."""

    at: int
    kind: int
    rank: int


class Guardian(NamedTuple):
    axis: int  # which of the three places it has
    kind: int
    rank: int
    vigour: int

    @property
    def name(self) -> str:
        return KINDS[self.kind].beasts[self.rank]


def guardians(life: Life) -> list[Guardian]:
    """Those who walk with someone now."""
    found: list[Guardian] = []
    for axis in range(AXES):
        who: int = getattr(life, f"ally_{axis}")
        if who:
            found.append(Guardian(axis, (who - 1) // 4, (who - 1) % 4, getattr(life, f"hale_{axis}")))
    if life.walks and not life.back:
        found.append(Guardian(AXES, life.walks - 1, LEGEND, life.hale_3))
    return found


def most(life: Life, rank: int) -> int:
    """The health of a guardian, which grows with the one it follows."""
    return VIGOUR[rank] * POINT * (20 + life.level("meditation")) // 20


def gift(life: Life, kind: int) -> int:
    """0 without a guardian of that kind, else 1 to 4 by its rank."""
    return max((each.rank + 1 for each in guardians(life) if each.kind == kind), default=0)


# How they come.


def pull(life: Life, kind: int) -> int:
    summed: int = getattr(life, PULLS[kind])
    return summed


def add(life: Life, kind: int, amount: int) -> None:
    setattr(life, PULLS[kind], max(pull(life, kind) + amount, 0))


def chance(before: int, after: int) -> float:
    """That a sum growing from one number to the next is answered on the way."""
    if after < EARLIEST:
        return 0.0
    if after >= SURE:
        return 1.0
    return math.log(after / max(before, EARLIEST)) / math.log(SURE / max(before, EARLIEST))


def rank_for(summed: int, dice: Random) -> int:
    along = math.log(max(summed, EARLIEST) / EARLIEST) / math.log(SURE / EARLIEST) + dice.gauss(0, _SPREAD)
    return sum(along >= start for start in _STARTS)


def welcome(life: Life, kind: int, rank: int) -> bool:
    """Would it come? Not to someone who walks with what it cannot bear, and not to stand behind its better."""
    return all(each.kind != opposite(kind) and (each.kind != kind or each.rank < rank) for each in guardians(life) if each.axis < AXES)


def answer(who: Person, kind: int, gained: int, dice: Random) -> int | None:
    """The server's roll, after a touch that added `gained`. The rank of what comes, if anything does."""
    summed = pull(who.life, kind)
    if any(oath.kind // 2 == kind // 2 and oath.rank < LEGEND for oath in who.oaths.values()) or dice.random() >= chance(summed - gained, summed):
        return None
    rank = rank_for(summed, dice)
    return rank if welcome(who.life, kind, rank) else None


def low(life: Life, kind: int) -> int:
    begins: int = getattr(life, f"low_{kind}")
    return max(begins, 1)


def met(life: Life, kind: int) -> int:
    count: int = getattr(life, f"met_{kind}")
    return count


def shift(life: Life, kind: int, by: int) -> None:
    """Move where a legend's range begins. Once it has reached the end it stays there."""
    if low(life, kind) < TOP and not life.bound >> kind & 1:
        setattr(life, f"low_{kind}", min(max(low(life, kind) + by, 1), TOP))


def place(begins: int, draw: int) -> int:
    """How many clicks a draw, one of `TOP`, comes to in the range as it stands."""
    return begins + draw * (TOP - begins) // TOP


def legend(who: Person, kind: int, draw: int) -> bool:
    """The server's look, after a touch: has this player reached the place that was drawn for them?"""
    life = who.life
    return (not life.bound >> kind & 1 and low(life, kind) < TOP and met(life, kind) >= place(low(life, kind), draw)
            and not any(oath.kind == kind and oath.rank == LEGEND for oath in who.oaths.values()))


def settle(life: Life) -> None:
    """Legends from before they were bound are now."""
    for axis in range(AXES):
        who: int = getattr(life, f"ally_{axis}")
        if who and (who - 1) % 4 == LEGEND:
            setattr(life, f"ally_{axis}", 0)
            _bind(life, (who - 1) // 4)


def _bind(life: Life, kind: int) -> None:
    life.bound |= 1 << kind
    life.walks, life.hale_3, life.back = kind + 1, most(life, LEGEND), 0


def call_up(life: Life, kind: int) -> bool:
    """Have another legend walk, or none with -1. They share one strength, so changing them heals nothing, and
    while it is spent there is nobody to call."""
    if life.back or kind + 1 == life.walks or not (kind == -1 or (0 <= kind < len(KINDS) and life.bound >> kind & 1)):
        return False
    life.walks = kind + 1
    return True


def recover(life: Life) -> bool:
    """Once a second: is it time for a spent legend to be back?"""
    if not life.back or life.lived < life.back:
        return False
    life.back, life.hale_3 = 0, most(life, LEGEND)
    return True


def swear(life: Life, oath: Oath) -> None:
    if oath.rank == LEGEND:
        _bind(life, oath.kind)
        life.sworn += 1
        return
    setattr(life, f"ally_{oath.kind // 2}", 1 + oath.kind * 4 + oath.rank)
    setattr(life, f"hale_{oath.kind // 2}", most(life, oath.rank))
    setattr(life, PULLS[oath.kind], 0)
    life.sworn += 1


# What they do.


def stand_between(life: Life, damage: int, whole: bool = False) -> tuple[int, list[Guardian]]:
    """What is left of a blow for the player, and who died of the rest. While their player sleeps they take the `whole` of it, for as long as they can."""
    lost: list[Guardian] = []
    for each in guardians(life):
        share = _SHARE[each.rank] * (3 if each.kind == MOSS else 2) // 2
        taken = min(damage if whole else damage * share // 256, each.vigour)
        damage -= taken
        setattr(life, f"hale_{each.axis}", each.vigour - taken)
        if taken == each.vigour and each.rank == LEGEND:
            life.back = life.lived + AWAY
            lost.append(each)
        elif taken == each.vigour:
            setattr(life, f"ally_{each.axis}", 0)
            life.mourned += 1
            lost.append(each)
    return damage, lost


def bite(who: Person) -> int:
    """How hard they strike together at what is being fought, or 0 while they gather themselves."""
    life = who.life
    if who.tick - life.pounced < REST:
        return 0
    hurt = fangs(life)
    if hurt:
        life.pounced = who.tick
    return hurt


def fangs(life: Life) -> int:
    """How hard they strike together, whoever tells them to."""
    return sum(BITE[each.rank] * POINT * (3 if each.kind == DUSK else 2) // 2 for each in guardians(life))


def mend(life: Life, breaths: int = 480) -> None:
    """A breath of meditation: all of it back in about a minute. Or in so many `breaths`."""
    for each in guardians(life):
        full = most(life, each.rank)
        setattr(life, f"hale_{each.axis}", min(each.vigour + full // breaths + 1, max(full, each.vigour)))
