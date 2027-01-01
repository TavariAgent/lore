"""What becomes of somebody's things when they fall, and the spirits in the few that stay.

Nothing in this world is ever locked to anyone. Whoever falls leaves a **body** where it happened, with all they carried on it, and that is whoever's
who takes it. It has to be undone strap by strap, so it takes time, coats most of all. A body can be dragged away, and its guardian comes along.

It stays, and it rots: after an hour it shows, after five it is bones, and after twenty-four the ground begins to close over them. What was on it goes too, wood
and leather first, then iron and steel. What was made to last does not, nor do stone, glass, gems and crystals, and nothing mythic ever. So old bones may
be worth a look. Which thing goes when follows from the body's number.

Only what is **mythic** stays with whoever fell, since whatever made it that will not be parted from its owner. In some of those pieces lives a spirit:

- one that **guards** steps out and stands over the body until its owner is back, or somebody has beaten it, or the body is bones. Then it lets go of it, and what
  is there serves whoever comes and takes it. Until then it fights whoever it sees. It has only two eyes, and looks round when something burns or bursts
  nearby, so it can be drawn away. See `guard` in fiends.py. It belongs to the body and is written down with it, so it outlasts the server being shut.
- one that **raises** does not let them go. They lie where they fell for ten seconds, and are up again. Then it has to rest.

Which spirit is in a piece, and of which nature, follows from the piece itself, so everyone who looks at it sees the same.
"""

from __future__ import annotations

from dataclasses import replace
from hashlib import blake2b
from math import isqrt
from typing import TYPE_CHECKING, Final, NamedTuple

from .kinds import KINDS
from .ring import STEPS_PER_M
from .heavens import DAY
from .mods import CRYSTALS
from .planet import apart, home
from .things import (AMBER, BERRIES, BONE, BOOTS, BRICK, BRONZE, COAL, COAT, COPPER, COPPER_ORE, CRUCIBLE, DIAMOND, EMBER_GLASS, EMERALD, ENGINE, FLINT, GEAR, GLASS, HELM, HERB, ICE, IRON,
                     IRON_ORE, LAMP, LEGGINGS, MITHRIL, MITHRIL_ORE, MOLTEN, MOSS_GLASS, ORTHRALITE_ORE, DARKSTEEL, MUSHROOM, MYTHIC, QUARTZ, RAW_MEAT, ROAST_MEAT, RUBY, SAPPHIRE, SEAWEED, SPIRIT_LAMP, STEEL, STEW, STONE,
                     SULFUR, TIDE_GLASS, TIN_ORE, VOLCANIC, family_of, lasts, make_of, pairs, rank_of, unworn)
from .works import BY_NAME, Mark, Work, numbered

if TYPE_CHECKING:
    from .confirm import Person
    from .life import Life

SLEEPS, GUARDS, RAISES = range(3)  # natures
LIES: Final = 640  # ticks somebody lies there before they are raised
TIRED: Final = 600  # seconds until it can be done again
ARM: Final = 2 * STEPS_PER_M  # how far behind a body may fall before it is pulled on
BEHIND: Final = 11 * STEPS_PER_M // 10
LETS_GO: Final = 5 * STEPS_PER_M
HOURS: Final = 0.5  # that a day of the world takes
STAGES: Final = (1.0, 5.0, 24.0)  # in hours
BONES: Final = 2  # the stage from which nobody guards it any more
GONE: Final = 48.0  # when bones with nothing on them are dust
SOUND: Final = 2400  # uses. What has more in it when new outlasts everything
SPOILS_SOON: Final = (HERB, MUSHROOM, BERRIES, SEAWEED, RAW_MEAT, ROAST_MEAT, STEW, ICE, MOLTEN)
METAL: Final = (COPPER, BRONZE, IRON, STEEL, DARKSTEEL, LAMP, SPIRIT_LAMP, ENGINE)
FOR_GOOD: Final = (STONE, FLINT, BONE, COAL, COPPER_ORE, TIN_ORE, IRON_ORE, MITHRIL_ORE, MITHRIL, *range(ORTHRALITE_ORE, DARKSTEEL), BRICK, EMBER_GLASS, TIDE_GLASS, MOSS_GLASS, VOLCANIC, GLASS, CRUCIBLE,
                   DIAMOND, RUBY, SAPPHIRE, EMERALD, AMBER, QUARTZ, SULFUR, *CRYSTALS)
PILE: Final = BY_NAME["pile"]


class Ward(NamedTuple):
    """The spirit in a piece."""

    kind: int  # see kinds.py
    nature: int
    level: int


def spirit_in(thing: int) -> Ward | None:
    """Who lives in a piece, if anyone does."""
    if make_of(thing).quality != MYTHIC:
        return None
    luck = blake2b(str(unworn(thing)).encode(), digest_size=2).digest()
    nature = SLEEPS if luck[0] < 90 else GUARDS if luck[0] < 180 else RAISES
    return Ward(luck[1] % len(KINDS), nature, 10 + 5 * rank_of(thing))


def says(thing: int) -> str:
    ward = spirit_in(thing)
    if ward is None:
        return ""
    name = KINDS[ward.kind].name
    return (f"A spirit of {name} sleeps in it.", f"A spirit of {name} guards what you drop when you fall.",
            f"A spirit of {name} raises you where you fell, once in ten minutes.")[ward.nature]


def watching(life: Life) -> Ward | None:
    """The one that acts when they fall: one that raises, if it can, before one that guards."""
    awake = [ward for thing, _ in pairs(life.bag) for ward in (spirit_in(thing),) if ward and (
        ward.nature == GUARDS or ward.nature == RAISES and life.lived >= life.spared)]
    return max(awake, key=lambda ward: (ward.nature, ward.level, ward.kind), default=None)


def sworn(ward: Ward | None) -> int:
    """A guardian as one number, for a body to carry. 0 is none."""
    return 1 + ward.level * len(KINDS) + ward.kind if ward is not None and ward.nature == GUARDS else 0


def guardian(work: Work, age: int) -> tuple[int, int] | None:
    """What kind of spirit still guards this, and of which level. None does once there is nothing left on it, or it is bones."""
    if not work.ward or not work.bag or stage(work, age) >= BONES:
        return None
    level, kind = divmod(work.ward - 1, len(KINDS))
    return kind, level


def scatter(who: Person, ward: Ward | None = None) -> None:
    """Leave everything that can be left where they are: on their body, or in a heap beside them if a spirit has hold of them. Near a start they keep it."""
    held = ward is not None and ward.nature == RAISES
    life, body = who.life, who.body
    if who.ground.haven(body.x, body.y):
        return  # this near a start nobody loses anything
    stays = tuple(part for thing, many in pairs(life.bag) if spirit_in(thing) for part in (thing, many))
    drops = tuple(part for thing, many in pairs(life.bag) if not spirit_in(thing) for part in (thing, many))
    life.bag, life.worn = stays, tuple(thing for thing in life.worn if spirit_in(thing))
    if drops or not held:
        who.do(heap(drops, body.x, body.y, who.ground.footing(body.x, body.y, body.z), who.tick, who.mark, 0 if held else 1 + life.species, ward=sworn(ward)))


def heap(bag: tuple[int, ...], x: int, y: int, z: int, tick: int, owner: int, look: int = 0, size: int = 0, ward: int = 0) -> Mark:
    """A body with things on it, or only a heap of them. It is open, so that nobody stumbles over it."""
    number = numbered(PILE, x, y, z, tick)
    return Mark(number, Work(number, PILE, x, y, z, number % 4, owner, bag, stands=True, open=True, poured=True, look=look, size=size, ward=ward), None)


def near_heaps(who: Person, reach: int = 2000 * STEPS_PER_M) -> list[Work]:
    """What this player dropped and nobody has taken yet, to be shown the way."""
    return [work for work in who.ground.works.in_sight(who.body.x, who.body.y, reach) if work.kind == PILE and work.owner == who.mark and work.bag]


# Undoing the straps, and moving a body.


def steps(thing: int, look: int) -> int:
    """How many tugs it takes to get something off a body, each three eighths of a second. From a heap everything comes at once."""
    if not look:
        return 1
    family = family_of(thing)
    return {COAT: 9, LEGGINGS: 7, HELM: 4, BOOTS: 5}.get(family, 3) if family >= 0 else 2


def pull(who: Person) -> None:
    """A body goes where whoever holds on to it goes, a little behind them. It stays the same one."""
    life, body = who.life, who.body
    work = who.ground.works.all.get(life.dragging)
    if work is None or work.kind != PILE:
        life.dragging = 0
        return
    dx, dy = apart(body.x, body.y, work.x, work.y)
    far = isqrt(dx * dx + dy * dy)
    if far > LETS_GO or abs(work.z - body.z) > LETS_GO:
        life.dragging = 0
    elif far > ARM:
        x, y, _ = home(body.x + dx * BEHIND // far, body.y + dy * BEHIND // far)
        turn = (0 if dy < 0 else 2) if abs(dy) > abs(dx) else (1 if dx < 0 else 3)
        who.do(Mark(work.number, replace(work, x=x, y=y, z=who.ground.footing(x, y, body.z + STEPS_PER_M // 2), turn=turn), work))


# What time does to it. Only the server sees to that.


def hours(thing: int) -> float | None:
    """How long something lasts on a body, in hours, or nothing if it lasts for good."""
    if thing >= GEAR:
        return None if make_of(thing).quality == MYTHIC or lasts(thing) >= SOUND else lasts(thing) / 20
    return None if thing in FOR_GOOD else 1.0 if thing in SPOILS_SOON else 30.0 if thing in METAL else 6.0


def decayed(work: Work, age: int) -> Work | None:
    """What is left of a body or a heap by now, or nothing. What goes first follows from the body and the thing, so it is no use asking twice."""
    old = (age - work.fell) / DAY * HOURS
    kept: list[int] = []
    for thing, many in pairs(work.bag):
        most = hours(thing)
        luck = blake2b(repr((work.number, unworn(thing))).encode(), digest_size=2).digest()[0]
        if most is None or old < most * (0.6 + luck / 320):
            kept += [thing, many]
    if not kept and (not work.look or old > GONE):
        return None
    return work if tuple(kept) == work.bag else replace(work, bag=tuple(kept))


def stage(work: Work, age: int) -> int:
    """How a body looks by now: 0 as if asleep, 1 not so fresh, 2 bones, 3 bones that the ground is closing over."""
    old = (age - work.fell) / DAY * HOURS if work.fell else 0.0
    return sum(old >= each for each in STAGES)
