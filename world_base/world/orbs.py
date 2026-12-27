"""Navigation orbs: what flies a blimp for whoever is not at the helm, or not even awake.

An orb is made magical or better, and that settles how far it can see (`RANGE`): ten kilometres, a hundred, a thousand, or ten thousand. That is also all
it can hold. A full orb takes a blimp that far and no farther, whoever fills it and whatever with.

- **It runs on spirits.** One spirit out of a lamp is good for 700 km, as at the helm, but nothing goes in beyond the brim. Whoever sits down to meditate at the
  helm fills it as well.
- **What it holds is time.** Going at 1,000 km/h empties a mythic one in ten hours. Slower, it lasts longer. Even at rest it uses some (`IDLE`). So it may take somebody
  less far than it could, and never farther.
- **It goes where it was told,** to a place on the map within its reach: up to where the air is thin, there, and down again to a rope's length over the ground, where it waits.

A hand on the helm goes before the orb. As soon as the hand is gone, the orb goes on. When its owner leaves the world, it does as well: they lie asleep in
the basket (sleepers.py), and `far_on` moves them in longer steps while nobody is near to see.
"""

from math import isqrt
from random import Random
from typing import TYPE_CHECKING, Final

from .body import TICKS, UNIT
from .life import Life
from .planet import apart, home
from .ring import STEPS_PER_M
from .things import GEAR, LEGENDARY, MAGICAL, MYTHIC, ORB, RARE, UNIQUE, count, family_of, make_of, plain, Make

if TYPE_CHECKING:
    from .confirm import Person

M: Final = STEPS_PER_M
KM: Final = 1000 * M
RANGE: Final = {MAGICAL: 10, RARE: 100, UNIQUE: 100, LEGENDARY: 1000, MYTHIC: 10_000}  # kilometres
SPIRIT: Final = 700 * KM  # what one spirit is good for
IDLE: Final = 16 * M // TICKS  # steps that a tick of hanging still costs
SITS: Final = 8  # times as much as at the helm of an engine, for whoever meditates
CRUISES: Final = 1700 * M  # how high it goes
LANDS: Final = 60 * M  # and how low it comes in the end
DOWN_FROM: Final = 9 * KM  # so far before the end it begins to
THERE: Final = 25 * M
GOING, WAITING = 1, 2  # what `course` can be


def fine(thing: int) -> bool:
    return family_of(thing) == ORB and make_of(thing).quality in RANGE


def reach(thing: int) -> int:
    """How far an orb goes on one filling, in steps."""
    return RANGE.get(make_of(thing).quality, 0) * KM if family_of(thing) == ORB else 0


def made(thing: int, level: int, dice: Random) -> int:
    """What comes of making one: never less than magical, and the rest is luck and skill."""
    luck = dice.randrange(1000)
    mythic, legendary, rare = 3 + level // 10, 40 + level, 250 + 3 * level
    quality = MYTHIC if luck < mythic else LEGENDARY if luck < mythic + legendary else RARE if luck < mythic + legendary + rare else MAGICAL
    return Make(plain(thing), quality).number if thing >= GEAR else thing


def set_in(life: Life) -> int:
    """The orb in their blimp, or 0. It has to be on them."""
    return life.orb if life.orb and count(life.bag, life.orb) and fine(life.orb) else 0


def far_to(x: int, y: int, to_x: int, to_y: int) -> int:
    """Steps from one place to another, straight over the ground."""
    dx, dy = apart(x, y, to_x, to_y)
    return isqrt(dx * dx + dy * dy)


def spend(life: Life, steps: int) -> None:
    life.charge = max(life.charge - max(steps, IDLE), 0)


def helm(who: "Person", over: int) -> tuple[int, int, int, int] | None:
    """What it does this tick: a push east and north, up or down, and the pace it wants in steps a tick. Nothing if it has nothing to say."""
    life, body = who.life, who.body
    if not life.course or not set_in(life):
        return None
    dx, dy = apart(body.x, body.y, life.goal_x, life.goal_y)
    far = isqrt(dx * dx + dy * dy)
    if life.course == GOING and far < THERE:
        life.course = WAITING
    if life.course == WAITING or life.charge <= 0:
        return 0, 0, 0, 0
    low = far < DOWN_FROM
    up = (UNIT if over < LANDS // 2 else -UNIT if over > LANDS else 0) if low else UNIT if over < CRUISES else -UNIT if over > CRUISES + 500 * M else 0
    return dx * UNIT // far, dy * UNIT // far, up, max(min(far, life.charge) // (40 * TICKS), 2 * M // TICKS)  # slower as it comes near, or as it runs dry


def far_on(who: "Person", seconds: int) -> None:
    """The same in one long step, for a blimp that nobody is near enough to see. Only the server does this."""
    from .rides import BLIMP_CRUISE, PART
    life, body, ground = who.life, who.body, who.ground
    dx, dy = apart(body.x, body.y, life.goal_x, life.goal_y)
    far = isqrt(dx * dx + dy * dy)
    if life.course != GOING or not set_in(life) or life.charge <= 0 or far < THERE:
        return
    over = body.z - ground.top(body.x, body.y)
    climbs = over < CRUISES
    pace = min(BLIMP_CRUISE // PART * (max(over, 0) if climbs else CRUISES) // CRUISES + 15 * M // TICKS, BLIMP_CRUISE // PART)
    step = min(pace * TICKS * seconds, max(far - DOWN_FROM // 2, 0), life.charge)
    spend(life, max(step, IDLE * TICKS * seconds))
    body.x, body.y, turn = home(body.x + dx * step // far, body.y + dy * step // far)
    body.turn = (body.turn + turn) % 4
    long = max(far, 1)
    from .planet import turned
    life.way_x, life.way_y = turned(dx * 65536 // long, dy * 65536 // long, turn)
    life.pace = pace * PART
    top = ground.top(body.x, body.y)
    body.z = max(min(body.z + 15 * M * seconds, top + CRUISES + 200 * M) if climbs else top + CRUISES, top + 100 * M)
