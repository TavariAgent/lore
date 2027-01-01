"""What carries the load. Nobody walks far with a house on their back.

**Weight.** Everything weighs something (`WEIGHS`), and a person carries so much with ease, more of it the more Endurance they have. Beyond that every
step is slower, down to a quarter, and there is no running, no gliding and no jumping off slabs. Nothing is ever taken away for being too heavy.

**Wagons** are pieces like any other (works.py): outlined, brought to, locked with a row, stolen if they are not. But they roll. Whoever takes hold of
one pulls it along, with all that is in it, and the fuller it is the slower. They come in three:

- a **hand cart**, for wood and stone from round the corner;
- a **spring cart**, wound up like a clock, which pushes as one pulls. It takes the most, and one can run with it;
- an **air screw**, a sail wound round a mast that hangs in the air. It takes little, and it goes wherever its owner goes: over water, up a cliff, or beside
  somebody with wings.

Whoever gets into a boat, on an engine or into a blimp with one behind them has it aboard. It is out of the world until they get off, and nobody can reach
into it: see `aboard`.
"""

from dataclasses import replace
from functools import lru_cache
from math import isqrt
from typing import Final

from . import things, wards
from .confirm import Person
from .life import Life
from .planet import apart, home
from .ring import STEPS_PER_M
from .things import ARMOUR, GEAR, Bag, count, family_of, pairs, tier_of
from .works import Mark, Work

M: Final = STEPS_PER_M
# Kilograms times ten. What is not here weighs half a kilogram. What carries people folds up small enough not to matter: it is no fun otherwise.
WEIGHS: Final[dict[int, int]] = {
    things.WOOD: 60, things.PLANK: 25, things.STICK: 3, things.STONE: 40, things.EARTH: 40, things.BRICK: 30, things.VOLCANIC: 40, things.GLASS: 20, things.ICE: 30,
    things.COAL: 15, things.CHARCOAL: 5, **dict.fromkeys((things.COPPER_ORE, things.TIN_ORE, things.IRON_ORE, things.MITHRIL_ORE, things.ORTHRALITE_ORE, things.INSTRAL_ORE, things.RESONIUM_ORE, things.ASTRAL), 30),
    **dict.fromkeys((things.COPPER, things.BRONZE, things.IRON, things.STEEL, things.DARKSTEEL), 25), things.MITHRIL: 12, things.ORTHRALITE: 15, things.INSTRAL: 20, things.MISTRAL: 15, things.ORICHALCUM: 30, things.RESONIUM: 16, things.ASTRAL_STEEL: 22, things.VOID_DUST: 1, things.CANVAS: 12, things.LEATHER: 8, **dict.fromkeys((things.HIDE, *things.LININGS), 12), things.GREENS: 1, things.BANDAGE: 1, things.COTTON: 1, things.SEAWEED: 1, things.WOOL: 3, things.CLOTH: 3,
    things.MOLTEN: 100, things.CRUCIBLE: 30, things.FULL_FLASK: 10, things.ARROW: 1, things.FIBRE: 1, things.CORD: 2, things.HERB: 1, things.MUSHROOM: 1, things.BERRIES: 1,
    things.HAND_TORCH: 5, things.SLIME_LANTERN: 25, things.CRYSTAL_LANTERN: 30, things.FLINT: 2, **dict.fromkeys((things.BLASTING, things.FROST_BOMB, things.THERMITE, things.STORM_JAR), 20), **dict.fromkeys((things.STORM_FLUID, things.SULFUR_FLUID, things.CALCITE_FLUID, things.THERMITE_FLUID), 8), **dict.fromkeys((things.BOAT, things.ENGINE, things.BLIMP), 0)}
_GEAR: Final = (25, 45, 40, 38, 36, 18, 22, 30, 22, 45, 24, 32, 36)  # by what it is made of
_SOFT: Final = 8, 20  # and clothes, of cloth and of leather
EASILY: Final = 1500  # what anyone carries without noticing: 150 kg, since this is a legend
STRONGER: Final = 30  # and so much more with each level of Endurance
SLOWEST: Final = 25  # percent

HITCH: Final = 2 * M  # how far behind one it rolls
SLACK: Final = 5 * M // 2  # and how far it lets one go before it follows
LETS_GO: Final = 9 * M
HOVERS: Final = 5 * M // 4


@lru_cache(maxsize=4096)
def weight(bag: Bag) -> int:
    """All of it, in tenths of a kilogram."""
    return sum(many * (WEIGHS.get(thing, 5) if thing < GEAR else (_SOFT if family_of(thing) in ARMOUR and tier_of(thing) < 2 else _GEAR)[tier_of(thing)]) for thing, many in pairs(bag))


def carries(life: Life) -> int:
    """What somebody has on them with ease."""
    return (EASILY + STRONGER * life.able("endurance")) * (100 + life.brawn) // 100


def burden(life: Life) -> int:
    """Percent of their usual pace that is left under what they carry."""
    much, most = weight(life.bag), carries(life)
    return 100 if much <= most or life.safe else max(100 * most // much, SLOWEST)


def hauling(who: Person) -> int:
    """The same for whoever pulls something, or 100 if they do not. A body is as heavy as one oneself."""
    work = who.ground.works.all.get(who.life.dragging) if who.life.dragging else None
    if work is None:
        return 100
    if not work.piece.rolls:
        return 50
    return 100 - work.piece.drags * weight(work.bag) // max(work.piece.bears * 10, 1)


def light(who: Person) -> bool:
    """Can they run, for all that hangs on them?"""
    work = who.ground.works.all.get(who.life.dragging) if who.life.dragging else None
    return burden(who.life) == 100 and (work is None or work.piece.rolls > 1)


def fits(work: Work, thing: int, many: int) -> int:
    """How many of so many go into it."""
    each = WEIGHS.get(thing, 5) if thing < GEAR else _GEAR[tier_of(thing)]
    many = min(many, (work.piece.bears * 10 - weight(work.bag)) // each) if each else many
    return many if room(work, thing, many) and many > 0 else 0


def room(work: Work, thing: int, many: int) -> bool:
    """Does so much more go into it? Whatever does not roll takes anything."""
    if not work.piece.rolls or many <= 0:
        return True
    more = things.with_more(work.bag, thing, many)
    return more is not None and len(more) // 2 <= work.piece.slots and weight(more) <= work.piece.bears * 10


def can_pull(who: Person, work: Work) -> bool:
    return bool(work.piece.rolls) and work.stands and not work.aboard and (not work.locked or work.number in who.life.keys)


def follow(who: Person) -> None:
    """What they hold on to comes along, whatever it is."""
    work = who.ground.works.all.get(who.life.dragging)
    if work is not None and work.piece.rolls:
        pull(who, work)
    else:
        wards.pull(who)


def pull(who: Person, work: Work) -> None:
    """It rolls after whoever holds on to it."""
    life, body = who.life, who.body
    dx, dy = apart(body.x, body.y, work.x, work.y)
    far = isqrt(dx * dx + dy * dy)
    flies = work.piece.rolls == 3
    if far > LETS_GO or abs(work.z - body.z) > (3 * LETS_GO if flies else LETS_GO) or work.aboard:
        life.dragging = 0
    elif far > SLACK or flies and abs(work.z - _height(who, work.x, work.y, True)) > M:
        long = max(far, 1)
        x, y, _ = home(body.x + dx * min(HITCH, far) // long, body.y + dy * min(HITCH, far) // long)
        turn = (0 if dy < 0 else 2) if abs(dy) > abs(dx) else (1 if dx < 0 else 3)
        who.do(Mark(work.number, replace(work, x=x, y=y, z=_height(who, x, y, flies), turn=turn), work))


def _height(who: Person, x: int, y: int, flies: bool) -> int:
    """Wheels stand on whatever there is, and wood swims. What flies stays by whoever it belongs to."""
    ground, z = who.ground, who.body.z
    floor = ground.footing(x, y, z + M // 2)
    floor = max(floor, ground.water(x, y)) if ground.height(x, y) < ground.water(x, y) and z > ground.water(x, y) - 2 * M else floor
    return max(floor + HOVERS, z + M // 4) if flies else floor


def stow(who: Person) -> None:
    """They got on something with a wagon behind them, so that comes along."""
    life = who.life
    work, life.dragging = who.ground.works.all.get(life.dragging), 0
    if work is not None and can_pull(who, work):
        who.do(Mark(work.number, replace(work, aboard=True), work))
        life.hitched = work.number


def unload(who: Person) -> None:
    """And here they got off."""
    life, body = who.life, who.body
    work, life.hitched = who.ground.works.all.get(life.hitched), 0
    if work is not None and work.aboard:
        x, y, _ = home(body.x - HITCH, body.y)
        who.do(Mark(work.number, replace(work, x=x, y=y, z=_height(who, x, y, work.piece.rolls == 3), aboard=False), work))
        if not life.down:
            life.dragging = work.number


assert all(count((thing, 1), thing) for thing in WEIGHS)
