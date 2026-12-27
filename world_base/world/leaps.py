"""What can be done in the air by whoever wears the right rune: see the unique modifiers in mods.py.

- Boots with a **ghost slab** in them: a jump in the air is a jump off a slab of spirit force that comes to be under one's feet. It is a piece of the world like any
  other for as long as it stands, so anybody can jump on it, or fight on it. How long that is only the server knows: it draws it by lot, up to what the rune says.
- A coat with **wings**: whoever holds the jump key in the air glides, whatever species they are, and each press is a beat of the wings that lifts them. Both take
  stamina. The stronger the rune, the faster they go, the higher a beat lifts, and the less it costs. Going down, or running out of breath, folds the wings.

With both, the first press in the air is the slab, and holding it opens the wings. While they are open a press is a beat.
"""

from typing import Final

from . import mods, wagons
from .body import AFLOAT, TICKS
from .confirm import Person
from .life import POINT
from .ring import STEPS_PER_M
from .works import SLAB, Mark, Work, numbered

SLAB_STAMINA: Final = 7 * POINT
SLAB_REST: Final = TICKS // 2  # between two of them
AIRING: Final = 5 * POINT  # stamina a second under open wings, with a rune worth nothing
BEAT: Final = 7 * POINT  # and for one beat of them
LIFT: Final = 4 * STEPS_PER_M  # how fast that one goes up, a second
HIGHEST: Final = 9 * STEPS_PER_M


def pace(life_glide: int) -> int:
    """How fast wings are, in percent of an Avian's."""
    return min(85 + life_glide // 3, 200)


def cost(amount: int, life_glide: int) -> int:
    return amount * 100 // (100 + life_glide)


def leap(who: Person, jump: bool, down: bool) -> None:
    """One tick of it, before they move. Everything here follows from what both sides know."""
    life, body = who.life, who.body
    pressed, life.leapt = jump and not life.leapt, int(jump)
    if body.grounded or life.riding:
        life.wings = 0
        return
    if not (life.wings or jump):
        return
    glide = mods.unique(life, "glide")
    if life.wings:
        if not glide or life.winded or down or _wet(who):
            life.wings = 0
            return
        airing = cost(AIRING, glide)
        life.spend(airing * (who.tick + 1) // TICKS - airing * who.tick // TICKS)
        if pressed and not life.winded:
            body.rise = min(max(body.rise, 0) + LIFT + glide * STEPS_PER_M // 80, HIGHEST)
            life.spend(cost(BEAT, glide))
            life.learn("endurance", 8)
        return
    if wagons.burden(life) < 100:
        return
    slab = mods.unique(life, "ghost slab")
    if pressed and slab and not life.winded and who.tick - life.slab >= SLAB_REST and not _wet(who):
        _slab(who)
    elif glide and not life.winded and (pressed and not slab or body.rise < 0) and not _wet(who):
        life.wings = 1


def _wet(who: Person) -> bool:
    body = who.body
    water = who.ground.water(body.x, body.y)
    return body.z <= water + AFLOAT and who.ground.height(body.x, body.y) < water


def _slab(who: Person) -> None:
    """There is something to jump off. `advance` does the rest."""
    life, body = who.life, who.body
    z = body.z - STEPS_PER_M // 8
    number = numbered(SLAB, body.x, body.y, z, who.tick)
    if number not in who.ground.works.all:
        who.do(Mark(number, Work(number, SLAB, body.x, body.y, z, 0, who.mark, stands=True, poured=True), None))
        life.spend(SLAB_STAMINA)
        life.slab, body.grounded, body.rise = who.tick, True, 0
