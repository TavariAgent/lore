"""What an admin may do: skip to the part that is to be tried out.

An order is an action like any other. Both sides run it, it is under the seal, and it is refused
for anyone the server has not made an admin, whatever their own game believes. The server makes
admins: `python -m world_base.view --dev` does it for whoever plays.

To add an order, write a function here and put it in `ORDERS`. It gets three whole numbers. What the
words for it are is in view/console.py. What reaches past the player goes through a `Rite`.
"""

from collections.abc import Callable
from typing import Final

from . import bars, guardians
from .combat import Event, Felt, Rite
from .confirm import Person, confirm
from .creatures import KINDS as CREATURES
from .duelists import RANKS, STYLES
from .guardians import LEGEND, TOP, Oath
from .kinds import KINDS, PULLS
from .life import ATTRIBUTES, NAMES, POINT, SPECIES, Life, born, asks
from .planet import home
from .skills import SKILLS
from .things import MOST, real, receive
from .weather import KINDS as WEATHERS

LEARNED: Final = (*ATTRIBUTES, *(skill.name for skill in SKILLS))  # everything that has levels
MOST_LEVEL: Final = 1000
MOST_SPAWNED: Final = 60

# Enough of every deed for each quest to be done, and so for each skill to be awake.
DEEDS: Final = {"cornered": 10, "countered": 10, "blocked": 1, "cuts": 20, "burst": 10, "casts": 3, "rested": 5 * 64,
                "stillness": 30 * 64, "touches": 5, "best": 20, "cleansed": 1}


def _level(who: Person, which: int, level: int, _: int) -> bool:
    if not (0 <= which < len(LEARNED) and 0 <= level <= MOST_LEVEL):
        return False
    if which >= len(ATTRIBUTES):  # a skill sleeps until its quest is done, and its first level is having it
        _wake(who.life, LEARNED[which])
        level = max(level - 1, 0)
    setattr(who.life, LEARNED[which], asks(LEARNED[which], level) * POINT)
    return True


def _wake(life: Life, skill: str) -> None:
    for name in {"fleeting": ("countered",), "predation": ("cuts", "burst"), "wisdom": ("rested", "stillness")}[skill]:
        setattr(life, name, max(getattr(life, name), DEEDS[name]))


def _unlock(who: Person, _: int, __: int, ___: int) -> bool:
    for name, enough in DEEDS.items():
        setattr(who.life, name, max(getattr(who.life, name), enough))
    return True


def _fill(who: Person, _: int, __: int, ___: int) -> bool:
    who.life.winded = 0
    for bar in reversed(bars.BARS):  # focus before mana, since a clear head holds more of it
        if not bar.open:
            setattr(who.life, bar.field, bar.most(who.life))
    return True


def _give(who: Person, which: int, points: int, _: int) -> bool:
    """So much of a bar, up to what it holds."""
    if not (0 <= which < len(bars.BARS) and 0 <= points <= 10**9):
        return False
    bar = bars.BARS[which]
    setattr(who.life, bar.field, points * POINT if bar.open else min(points * POINT, bar.most(who.life)))
    return True


def _guardian(who: Person, kind: int, rank: int, _: int) -> bool:
    if not (0 <= kind < len(KINDS) and 0 <= rank <= LEGEND):
        return False
    guardians.swear(who.life, Oath(who.tick, kind, rank))
    who.felt.append(Felt(Event.SWORN, 1 + kind * 4 + rank))
    return True


def _drawn(who: Person, kind: int, amount: int, clicks: int) -> bool:
    """How much of a kind has been drawn, or with `clicks` how many of it were ever touched."""
    if not (0 <= kind < len(KINDS) and 0 <= amount <= TOP):
        return False
    setattr(who.life, f"met_{kind}" if clicks else PULLS[kind], amount)
    return True


def _go(who: Person, x: int, y: int, above: int) -> bool:
    """Be somewhere else: on the ground there, or so many steps over it, or under it with a cave."""
    who.body.x, who.body.y, turn = home(x, y)
    who.body.turn = (who.body.turn + turn) % 4
    ground = who.ground
    top = ground.top(who.body.x, who.body.y)
    who.body.z = ground.footing(who.body.x, who.body.y, top + above) if above < 0 else top + above
    who.body.rise, who.body.grounded, who.life.sitting, who.life.riding = 0, above <= 0, 0, 0
    return True


def _spawn(who: Person, kind: int, count: int, size: int) -> bool:
    if not (0 <= kind < len(CREATURES) and CREATURES[kind].manner != "guards" and 0 < count <= MOST_SPAWNED and 0 <= size <= 8):
        return False
    who.rites.append(Rite("spawn", count, kind, size))
    return True


def _elite(who: Person, kind: int, level: int, boss: int) -> bool:
    """One with a name, a level and something to leave behind."""
    if not (0 <= kind < len(CREATURES) and CREATURES[kind].manner not in ("", "guards", "roams") and 0 < level <= MOST_LEVEL):
        return False
    who.rites.append(Rite("elite", level, kind, int(bool(boss))))
    return True


def _duel(who: Person, style: int, rating: int, _: int) -> bool:
    """A skeleton to fence with, of a class and a rating, or below nothing whoever lies nearest."""
    if not (-1 <= style < len(STYLES) and 1 <= rating <= len(RANKS)):
        return False
    who.rites.append(Rite("duel", rating, style))
    return True


def _pool(who: Person, wide: int, seconds: int, _: int) -> bool:
    if not (3 <= wide <= 7 and 0 < seconds <= 7 * 86400):
        return False
    who.rites.append(Rite("pool", seconds, wide))
    return True


def _clear(who: Person, _: int, __: int, ___: int) -> bool:
    who.rites.append(Rite("clear", 0))
    return True


def _safe(who: Person, on: int, _: int, __: int) -> bool:
    """Nothing hurts, and nothing runs out."""
    who.life.safe = int(bool(on))
    return True


def _anew(who: Person, species: int, _: int, __: int) -> bool:
    """A new life, on the spot."""
    if not 0 <= species < len(SPECIES):
        return False
    body = who.body
    fresh = born(species, (body.x, body.y, body.z), bool(who.life.survival))
    for name in NAMES:
        setattr(who.life, name, getattr(fresh, name))
    who.ready = who.tick
    return True


def _thing(who: Person, thing: int, many: int, _: int) -> bool:
    return real(thing) and 0 < many <= MOST and receive(who.life, thing, many) > 0


def _hour(who: Person, part: int, _: int, __: int) -> bool:
    """Go on to the next time it is so late here, of 256 parts of a day from midnight on."""
    if not 0 <= part < 256:
        return False
    who.rites.append(Rite("hour", 0, part))
    return True


def _weather(who: Person, kind: int, seconds: int, _: int) -> bool:
    """Some kilometres of one kind of weather, or with no time at all, whatever there would be."""
    if not (0 <= kind < len(WEATHERS) and 0 <= seconds <= 7 * 86400):
        return False
    who.rites.append(Rite("omen", seconds, kind))
    return True


ORDERS: Final[tuple[Callable[[Person, int, int, int], bool], ...]] = (
    _level, _unlock, _fill, _give, _guardian, _drawn, _go, _spawn, _pool, _clear, _safe, _anew, _thing, _hour, _weather, _elite, _duel)
LEVEL, UNLOCK, FILL, GIVE, GUARDIAN, DRAWN, GO, SPAWN, POOL, CLEAR, SAFE, ANEW, THING, HOUR, WEATHER, ELITE, DUEL = range(len(ORDERS))


@confirm
def order(who: Person, what: int, first: int, second: int, third: int) -> bool:
    """Do as an admin says."""
    return who.admin and 0 <= what < len(ORDERS) and ORDERS[what](who, first, second, third)
