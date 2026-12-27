"""The meditation game, and what comes of it: focus, spirit, and now and then a guardian.

Someone who sits with nothing left to get back is noticed, and three spirits come, one of each pair of
kinds. Touch one, and that is the kind being followed: the world begins to blur, and a ring of
them comes round, that one among them. One has to be touched before everything is gone. Every one in a
row comes quicker, brings more company and gives more.

**The kinds.** The same kind again makes a streak, and a streak adds most to the sum that guardians
come from. Any other kind may be touched too, and is then the one being followed. But the one that
kind cannot bear takes focus, costs some of the sum, and leaves the player dizzy.

**They are not things.** They circle. They see a hand creeping up on them and jump aside, so be quick or be
elsewhere. And they play tricks: two change places, all turn round, one shrinks, or the
wrong one puts on the right colour, though never the right shape, and it cannot hold it.

**Rounds.** The server deals ten rings at a time, from a number of its own, so nobody knows a ring before its round.
When a round is up it looks at how long it took and deals the next one faster. The speed has two halves: `rate`, which
only goes up by a flat step, and only while the player is quicker than it; and the streak, which adds a
hundredth for each spirit and does not care. Neither has an end, so every chain does.

Where each one is follows from a number both sides know, so a touch is judged as exactly as a
swing: by the way the hand pointed, at that tick. What only changes how they look decides nothing.

Those who sit close by are drawn in, whether or not they are rested, and all recover faster.

**Focus** is what the game gives, and what monks work with. **Spirit** is what it stirs up in
anyone: it has no ceiling, but the more there is the less is added, and it is always on its way
out. A blow given or taken spends an eighth of it, and is the better for it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum
from hashlib import blake2b
from typing import TYPE_CHECKING, Final, NamedTuple

from . import bars, guardians, skills
from .blade import LOOK, Way, dot, length
from .kinds import KINDS, opposite
from .life import POINT, Life

if TYPE_CHECKING:
    from .confirm import Person

FIRST: Final = 640  # ticks the first ones wait to be noticed
BREATH: Final = 16  # ticks between one ring and the next, at first
ROUND: Final = 10  # rings
LONG: Final = 192  # ticks a ring lasts at the first speed
STEPS: Final = ((110, 64), (150, 32), (256, 12))  # used up to this much of the time there was, of 256: faster by this
ROOM: Final = 3  # halves of the time a player takes for each, that the rate alone will always leave them
AGAIN: Final = 3 * 64  # and after losing them
TOUCH: Final = LOOK // 8  # how near a hand has to point
NEAR: Final = 12  # metres within which others are drawn in
TOGETHER: Final = 10 * 64  # ticks that lasts
MOST: Final = 5  # spirits at once
MOST_PULL: Final = 4  # times as much from a long streak
DIZZY: Final = 6 * 64
HOPS: Final = 3  # times one will jump aside before it stands its ground
LEAP: Final = 8  # ticks a jump takes
FULL: Final = 1024  # parts of a circle
_SINE: Final = tuple(round(math.sin(math.tau * i / FULL) * LOOK) for i in range(FULL))


@dataclass(frozen=True, slots=True)
class Harmony:
    """Somebody near is in the game. Told ahead, as everything is that one player does to another."""

    at: int
    chain: int


@dataclass(frozen=True, slots=True)
class Deal:
    """A round. Told ahead."""

    at: int
    seed: int
    rate: int
    haste: int


class Trick(IntEnum):
    NONE = 0
    SWAP = 1  # two change places
    TURN = 2  # all of them turn round
    SHRINK = 3  # the one being followed makes itself small
    MASK = 4  # the one it cannot bear puts on its colour


PRANK: Final = 24  # ticks into a ring that a trick begins, while there is that much time


class Caught(NamedTuple):
    kind: int
    gained: int  # for its sum, or 0 if it could not bear the one being followed


def speed(life: Life) -> int:
    """How fast it all goes, of 256. There is no most."""
    return life.rate * life.haste // 256 * (100 + life.streak) // 100


def window(life: Life) -> int:
    """Ticks there are to touch the next one: three seconds to begin with."""
    return max(LONG * 256 // speed(life), 4) if life.chain else FIRST


def next_rate(life: Life) -> int:
    """How fast the next round is, after the one that is up: a flat step, larger for someone who had time to
    spare, but not past what they have shown they can do. The streak is what goes past that."""
    if not life.rings:
        return life.rate
    used = life.spent * 256 // max(life.allowed, 1)
    step = next((step for most, step in STEPS if used <= most), 0)
    most = LONG * 256 * 100 * life.rings * 2 // (ROOM * max(life.spent, 1) * (100 + life.streak))
    return max(min(life.rate + step, most), life.rate)


def begin(who: Person, deal: Deal) -> None:
    """A round is dealt. Someone who is not waiting for one any more does not get it."""
    life = who.life
    if not life.wants or not life.sitting:
        return
    life.wants, life.left, life.round = 0, ROUND, life.round + 1
    life.deal, life.rate, life.haste = deal.seed, deal.rate, deal.haste
    life.rings = life.spent = life.allowed = 0
    _come(life, who.tick)


def _come(life: Life, tick: int) -> None:
    life.spot, life.called = _luck(life.deal, life.left), tick
    life.hops = life.loom = life.watched = 0
    life.seen = tick


def _luck(*of: int) -> int:
    return int.from_bytes(blake2b(repr(of).encode(), digest_size=8).digest())


def ring(life: Life) -> tuple[int, ...]:
    """Which kinds are there. Nothing about this one is told apart by its place in the row."""
    seed = life.spot
    if not life.chain or not life.leaning:
        return tuple(pair * 2 + (seed >> pair & 1) for pair in range(len(KINDS) // 2))
    own, count = life.leaning - 1, min(2 + life.chain // 5, MOST)
    others = [kind for kind in range(len(KINDS)) if kind // 2 != own // 2]
    others.sort(key=lambda kind: _luck(seed, kind))
    return (own, *([opposite(own)] if life.chain >= 3 else []), *others)[:count]


def trick(life: Life) -> Trick:
    """What they are up to this time: nothing at first, later something every other time."""
    if life.chain < 5 or (life.spot >> 40) % 100 >= 15 + min(life.chain, 40):
        return Trick.NONE
    return Trick(1 + (life.spot >> 48) % 4)


def prank_at(life: Life) -> int:
    """How far into this ring its trick begins."""
    return min(PRANK, window(life) // 3)


def here(life: Life, tick: int) -> list[Way]:
    """Which way each spirit is, none of any set length. Empty if there are none."""
    if not life.called or tick < life.called:
        return []
    age, kinds, prank = tick - life.called, ring(life), trick(life)
    start, over = prank_at(life), min(2 * LEAP, max(window(life) // 4, 1))
    if prank == Trick.TURN and age > start:
        age = 2 * start - age
    spots = [_spot(life, i, len(kinds), age, tick) for i in range(len(kinds))]
    if prank == Trick.SWAP and age > start:
        part = min(age - start, over)
        (ax, ay), (bx, by) = spots[0], spots[1]
        spots[0] = ax + (bx - ax) * part // over, ay + (by - ay) * part // over
        spots[1] = bx + (ax - bx) * part // over, by + (ay - by) * part // over
    return [(life.sit_x + life.sit_y * aside // LOOK, life.sit_y - life.sit_x * aside // LOOK, above) for aside, above in spots]


def _spot(life: Life, which: int, count: int, age: int, tick: int) -> tuple[int, int]:
    """Round and round, with a little circle of its own on top."""
    seed = life.spot
    way = 1 if seed >> 32 & 1 else -1
    pace = min(48 * speed(life) // 256, 320) * (3 if tick < life.dizzy else 2) // 2  # sixteenths of a part, a tick
    own = _luck(seed, which)
    turn = (seed >> 8 & 1023) + FULL * which // count + way * pace * age // 16
    hops, side = life.hops >> 2 * which & 3, 1 if own & 1 else -1
    leap = 110  # sideways, in parts of a circle
    turn += side * leap * hops
    if hops and life.hopper == which and tick - life.hopped < LEAP:  # still on its way
        turn -= side * leap * (LEAP - tick + life.hopped) // LEAP
    far = LOOK * (20 + min(life.chain, 20)) * (88 + (own >> 8) % 24) // 10_000
    small = (own >> 16) % FULL - way * pace * age * 3 // 16
    aside = far * 27 // 20 * _SINE[turn % FULL] // LOOK + LOOK * _SINE[small % FULL] // LOOK // 24
    above = far * 15 // 20 * _SINE[(turn + FULL // 4) % FULL] // LOOK + LOOK * _SINE[(small + FULL // 4) % FULL] // LOOK // 24
    return aside, above + LOOK // 30


def guises(life: Life, tick: int) -> list[tuple[int, int, float]]:
    """How each looks: its shape, its colour, and its size. Only to look at: the rules never ask."""
    kinds, prank, age = ring(life), trick(life), tick - life.called
    looks = [(kind, kind, 1.0) for kind in kinds]
    if prank == Trick.SHRINK and age > prank_at(life):
        looks[0] = kinds[0], kinds[0], 0.45
    elif prank == Trick.MASK and age % 28 > 5:  # it slips, now and then
        looks[1] = kinds[1], kinds[0], 1.0
    return looks


def drift(who: Person, full: bool) -> bool:
    """A breath of sitting: lose spirits that were not touched, or ask for a round. True if it is to be asked for."""
    life, tick = who.life, who.tick
    if life.called:
        if tick > life.called + window(life):
            life.chain, life.called, life.calls = 0, 0, tick + AGAIN
            life.leaning = life.streak = life.hops = life.loom = life.left = life.round = life.rings = 0
            life.rate, life.haste = (life.rate + 256) // 2, 256  # they remember, half of it
        return False
    if life.wants or tick < life.calls or not (tick < life.joined or (full and skills.level(life, skills.WISDOM))):
        return False
    life.wants = 1
    return True


def leave(life: Life) -> None:
    """Got up, or was got up."""
    life.chain = life.called = life.calls = life.joined = life.harmony = 0
    life.leaning = life.streak = life.hops = life.loom = life.left = life.round = life.rings = life.wants = 0
    life.rate = life.haste = 256


def _nearest(life: Life, tick: int, hand: Way, within: int) -> int | None:
    """Which spirit a hand points at, if any is that near."""
    found: list[tuple[int, int]] = []
    for which, way in enumerate(here(life, tick)):
        long, along = length(way), dot(way, hand)
        # How far apart two directions are, from their lengths and product: sin^2 = 1 - cos^2.
        off = (long * LOOK) ** 2 - along * along
        if along > 0 and off <= (within * long) ** 2:
            found.append((off // long ** 2, which))
    return min(found)[1] if found else None


def crept(who: Person, hand: Way) -> bool | None:
    """The hand, told every four ticks while a ring is there. True if one jumped aside, None if there is no ring to
    tell it to, or it was told a moment ago.

    They only lose their nerve when it stays: a hand that comes and touches in one go is too quick."""
    life, tick = who.life, who.tick
    if not life.sitting or not life.chain or not life.called or tick < life.called or tick - life.seen < 4:
        return None
    life.seen, life.watched = tick, life.watched + 1
    which = _nearest(life, tick, hand, TOUCH * 5 // 4)
    if which is None:
        life.loom = 0
        return False
    life.looming = life.looming + tick - life.loomed if life.loom == which + 1 and tick - life.loomed <= 8 else 0
    life.loom, life.loomed = which + 1, tick
    hops = life.hops >> 2 * which & 3
    if life.looming < max(26 * 256 // speed(life), 10) or hops >= HOPS or tick - life.hopped < 2 * LEAP:
        return False
    life.hops += 1 << 2 * which
    life.hopper, life.hopped, life.loom = which, tick, 0
    return True


def touched(who: Person, hand: Way) -> Caught | None:
    """Does the hand point at a spirit? Then take what it gives, good or bad."""
    life = who.life
    which = _nearest(life, who.tick, hand, TOUCH) if life.sitting else None
    age = who.tick - life.called
    if which is None or (life.chain and life.watched * 8 + 8 < age):  # a hand that nobody saw coming touches nothing
        return None
    kinds, masked = ring(life), trick(life) == Trick.MASK
    kind, tempted = kinds[which], bool(life.leaning) and opposite(life.leaning - 1) in kinds
    crossed = tempted and kind == opposite(life.leaning - 1)
    gained = 0
    if life.chain:  # the first is waited for, not raced for
        life.rings, life.spent, life.allowed = life.rings + 1, life.spent + max(age, 1), life.allowed + window(life)
    if tempted:
        life.masks += masked
        life.fooled += masked and crossed
        guardians.shift(life, life.leaning - 1, (guardians.FOOLED if masked else guardians.CROSSED) if crossed else
                        -(guardians.SAW_THROUGH if masked else guardians.SPARED))
    life.chain += 1
    life.touches += 1
    if crossed:
        life.crossed += 1
        life.streak = 0
        life.focus = max(life.focus - 8 * POINT, 0)
        life.dizzy = who.tick + DIZZY
        guardians.add(life, life.leaning - 1, -guardians.pull(life, life.leaning - 1) // 10)
    else:
        life.streak = life.streak + 1 if life.leaning == kind + 1 else 1
        life.leaning = kind + 1
        gained = min(1 + life.streak // 10, MOST_PULL)
        guardians.add(life, kind, gained)
        setattr(life, f"met_{kind}", guardians.met(life, kind) + 1)
        life.best = max(life.best, life.chain)
        keen = min(life.chain, 20)
        bars.fill(life, bars.FOCUS, (6 + keen) * POINT // 2)
        life.learn("meditation", (4 + keen) * POINT // 4)
        stir(life, 2 * POINT + keen * POINT // 4)
        _together(who, life.chain)
    life.left -= 1
    if life.left > 0:
        _come(life, who.tick + max(BREATH * 256 // speed(life), 4))
    else:  # that was the round
        life.called, life.wants = 0, 1
    return Caught(kind, gained)


def join(who: Person, harmony: Harmony) -> None:
    """Somebody near touched one."""
    life = who.life
    if life.sitting:
        _together(who, harmony.chain)
        stir(life, POINT + min(harmony.chain, 20) * POINT // 8)


def _together(who: Person, chain: int) -> None:
    life = who.life
    life.harmony = max(chain, life.harmony if who.tick < life.joined else 0)
    life.joined = who.tick + TOGETHER


def stir(life: Life, amount: int) -> None:
    """Add spirit. Half as much once there is 60, a third at 120, and never quite nothing."""
    amount = amount * (10 + guardians.gift(life, guardians.DAWN)) // 10
    life.spirit += max(amount * 60 * POINT // (60 * POINT + life.spirit), 2)


def fade(who: Person) -> None:
    """Once a second: it is always on its way out, half of it in three minutes."""
    life = who.life
    if who.tick % 64 == 0 and life.spirit and not life.sitting:
        life.spirit = max(life.spirit - life.spirit // 256 - 4, 0)


def lend(life: Life, amount: int) -> int:
    """Something done, with spirit behind it."""
    given = life.spirit // 8
    life.spirit -= given
    return amount * (25 * POINT + given) // (25 * POINT)


def shelter(life: Life, amount: int) -> int:
    """Something suffered, with spirit in the way."""
    given = life.spirit // 8
    life.spirit -= given
    return amount * 25 * POINT // (25 * POINT + given)
