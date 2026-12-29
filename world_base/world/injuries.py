"""What stays with somebody after a blow, a fall or a night in the snow, and all that makes anyone slow.

- **Bleeding** comes of a heavy blow that gets through. It takes a little health every second and stops by itself after a while. A bandage stops it at once.
- **A sprain** comes of a long fall onto something hard. Nobody runs on one, and walking is slower. It heals by itself, slowly, and a splint sets it at once.
- **Cold** gets into the legs of whoever stands in it without warm clothes. That takes minutes, and a fire, a roof or clothes undo it much faster.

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

CURES: Final = {BANDAGE: "bleeding", SPLINT: "sprain"}


def chilled(life: Life) -> int:
    """Percent of their pace that the cold has taken."""
    if life.numb < SLOWS_AFTER:
        return 0
    return FIRST_SLOW + (MOST_SLOW - FIRST_SLOW) * (min(life.numb, SLOWEST_AFTER) - SLOWS_AFTER) // (SLOWEST_AFTER - SLOWS_AFTER)


def pace(life: Life, *others: int) -> int:
    """What is left of somebody's pace, of 10,000, with `others` in percent on top: what they pull, and what they carry."""
    left = 10_000 * (100 - chilled(life)) // 100 * (LIMPS if life.sprain else 100) // 100
    for each in others:
        left = left * each // 100
    return max(left, 100 * LEAST)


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
    life.sprain = max(life.sprain - 1, 0)
    if not life.bleeding:
        return 0
    life.bleeding -= 1
    lost = max(life.most_vigour // DRIPS, 1)
    return lost if life.survival else min(lost, max(life.vigour - POINT, 0))  # in the tutorial nobody bleeds to the end


def healed(life: Life) -> None:
    """Nothing is left of any of it."""
    life.bleeding = life.sprain = life.numb = 0
