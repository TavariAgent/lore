"""What stays with somebody after a blow, a fall or a night in the snow, and all that makes anyone slow.

- **Bleeding** comes of a heavy blow that gets through. It takes a little health every second and stops by itself after a while. A bandage stops it at once.
- **A sprain** comes of a long fall onto something hard. Nobody runs on one, and walking is slower. It heals by itself, slowly, and a splint sets it at once.
- **Gouges** bleed as well, a little each, and one adds to the last: see blows.py.
- **A broken arm** makes every swing and every draw slower, and swings weaker. **A broken leg** is worse than a sprain. Both take a heavy blow that goes for the bones, or for the leg a
  very long fall. A splint sets either at once.
- **A concussion** is the same blow to the head. Dazed, the view sways. Concussed, hands are slower too. Heavily concussed, so are the feet, and that does not go by itself: it takes a
  rest, a healer or a red draught. Another one on top raises the level.
- **Cold** gets into the legs of whoever stands in it without warm clothes. That takes minutes, and a fire, a roof or clothes undo it much faster.

**Nothing else slows hands** (the owner's rule): no shove and no common wound does. And after a bone or a head was hit there are a few seconds in which no other is.

Everything that slows is multiplied here, and one floor holds for all of it together, or somebody with a full bag would stand still in the snow.
All of it is in the sealed `Life`, in whole numbers, and is counted once a second by `needs.live` on both sides.
"""

from typing import TYPE_CHECKING, Final

from .energy import BLAST, FORCE
from .life import POINT, Life
from .ring import STEPS_PER_M
from .things import BANDAGE, SPLINT

if TYPE_CHECKING:
    from .body import Body
    from .ground import Ground

LEAST: Final = 25  # percent of their pace that anybody keeps, whatever comes together

HEAVY: Final = 25  # percent of all their health that a blow has to take for them to bleed
OPENS: Final = (FORCE, BLAST)  # and of these kinds: a burn does not bleed
BLEEDS: Final = 90  # seconds, if nobody sees to it
DRIPS: Final = 400  # one part in so many of all their health is lost in each

HARD: Final = 12 * STEPS_PER_M  # a second: coming down as fast as this, from some seven metres up, sprains an ankle
SPRAINED: Final = 300  # seconds until it is healed by itself
LIMPS: Final = 70  # percent of their pace that is left meanwhile

FREEZES: Final = 30 * POINT  # when the air pulls `chill` this far down, the cold gets into the legs: 2 degrees without clothes, so wherever snow falls
SLOWS_AFTER: Final = 5 * 60  # seconds of that until it first slows them
SLOWEST_AFTER: Final = 15 * 60  # and until it is at its worst
FIRST_SLOW, MOST_SLOW = 10, 40  # percent off their pace, at the one and at the other
THAWS: Final = 10  # seconds of cold that go in each second out of it

GOUGED: Final = 180  # seconds of bleeding for a gouge that takes all of their health, and less in proportion
CRACKS: Final = 10  # percent of all their health that has to go into the bones, of a blow that is heavy besides
STEADY: Final = 4 * 64  # ticks after one of these in which there is no other
BROKEN: Final = 600  # seconds until a bone has healed by itself
HOBBLES: Final = 50  # percent of their pace on a broken leg
SHATTERS: Final = 18 * STEPS_PER_M  # a second: coming down as fast as this, from some sixteen metres, breaks it
WEAK: Final = 75  # percent of the usual force in a swing with a broken arm
DAZED, CONCUSSED, HEAVILY = 1, 2, 3
REELS: Final = (0, 60, 240, 480)  # seconds of each level, before it is one less. The last one passes only at rest
RESTS: Final = 4  # and at rest they go so many times as fast
MENDS: Final = 10  # seconds of it that one second in healing air takes away
STAGGERS: Final = 80  # percent of their pace that the worst leaves

CURES: Final = {BANDAGE: ("bleeding",), SPLINT: ("leg", "arm", "sprain")}  # the worst first: one splint sets one of them


def chilled(life: Life) -> int:
    """Percent of their pace that the cold has taken."""
    if life.numb < SLOWS_AFTER:
        return 0
    return FIRST_SLOW + (MOST_SLOW - FIRST_SLOW) * (min(life.numb, SLOWEST_AFTER) - SLOWS_AFTER) // (SLOWEST_AFTER - SLOWS_AFTER)


def pace(life: Life, *others: int) -> int:
    """What is left of somebody's pace, of 10,000, with `others` in percent on top: what they pull, and what they carry."""
    left = 10_000 * (100 - chilled(life)) // 100 * (HOBBLES if life.leg else LIMPS if life.sprain else 100) // 100
    left = left * (STAGGERS if life.concussed >= HEAVILY else 100) // 100
    for each in others:
        left = left * each // 100
    return max(left, 100 * LEAST)


def hands(life: Life) -> int:
    """Percent of the usual time that a swing or a draw takes them."""
    return 100 + (50 if life.arm else 0) + (35 if life.concussed >= CONCUSSED else 0)


def gathered(life: Life, ticks: int) -> int:
    """How far slow hands got in so many ticks."""
    return ticks * 100 // hands(life)


def daze(life: Life, tick: int) -> int:
    """Something hit their head, or did the same to it: any skill may ask for this. One level worse, unless they are still steady from the last. Returns how badly it is now, or 0."""
    if tick < life.steadied:
        return 0
    life.concussed = min(life.concussed + 1, HEAVILY)
    life.reels, life.steadied = REELS[life.concussed], tick + STEADY
    return life.concussed


def mend(life: Life, seconds: int) -> None:
    """So much of a concussion has passed."""
    if life.concussed:
        life.reels -= seconds
        if life.reels <= 0:
            life.concussed -= 1
            life.reels = REELS[life.concussed]


def gouge(life: Life, damage: int, gouges: int) -> bool:
    """A wound goes deep. True if they did not bleed before."""
    more = damage * gouges * GOUGED // (100 * max(life.most_vigour, 1))
    began = more > 0 and not life.bleeding
    life.bleeding = max(min(life.bleeding + more, BLEEDS), life.bleeding)
    return began


def broken(life: Life, damage: int, breaks: int, tick: int, by: int) -> str:
    """What a blow breaks, if it is hard enough: "arm", "leg", "head", or nothing. Which one follows from when it lands and who dealt it, so both sides know."""
    whole = max(life.most_vigour, 1)
    if tick < life.steadied or damage * 100 < whole * HEAVY or damage * breaks < whole * CRACKS:
        return ""
    where = ((tick * 2654435761 ^ by * 40503) >> 7) % 10
    if where >= 7:
        daze(life, tick)
        return "head"
    life.steadied = tick + STEADY
    if where < 4:
        life.arm = BROKEN
        return "arm"
    life.leg = BROKEN
    return "leg"


def heavy(life: Life, damage: int, kind: int) -> bool:
    """Does a blow that takes so much leave them bleeding?"""
    return kind in OPENS and damage * 100 >= life.most_vigour * HEAVY


def lands_hard(body: "Body", ground: "Ground", rise: int) -> bool:
    """Did they just come down too fast, who a tick ago went up or down like this? Water breaks a fall, and ice does not."""
    if not body.grounded or rise > -HARD:
        return False
    x, y = body.x, body.y
    level = ground.water(x, y)
    return not (ground.height(x, y) < level and body.z <= level and not ground.frozen(x, y))


def second(life: Life, freezing: bool) -> int:
    """A second of all of it. Returns the health it takes."""
    life.numb = min(life.numb + 1, SLOWEST_AFTER) if freezing else max(life.numb - THAWS, 0)
    life.sprain, life.arm, life.leg = max(life.sprain - 1, 0), max(life.arm - 1, 0), max(life.leg - 1, 0)
    mend(life, RESTS if life.sitting else 0 if life.concussed >= HEAVILY else 1)
    if not life.bleeding:
        return 0
    life.bleeding -= 1
    lost = max(life.most_vigour // DRIPS, 1)
    return lost if life.survival else min(lost, max(life.vigour - POINT, 0))  # in the tutorial nobody bleeds to the end


def healed(life: Life) -> None:
    """Nothing is left of any of it."""
    life.bleeding = life.sprain = life.numb = life.arm = life.leg = life.concussed = life.reels = 0
