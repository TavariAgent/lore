"""What a swing or a shot is worth, for players and for whatever fights as they do (duelists.py)."""

from typing import Final

from . import injuries, mods, skills
from .combat import BOW, EMBER_STAFF, MELEE, MOSS_STAFF, TIDE_STAFF, WAND
from .energy import FORCE, HEAT
from .life import Life
from .magic import ENERGY, LEAST_HURT, MOST_HURT
from .things import WAR_HAMMER, worth

STAB: Final = 192  # of 256: what a stab has of a whole blow. A swing has half of one and more, by how hard it is
DRAW: Final = 48  # ticks to bend a bow all the way
SHARE: Final = {WAND: 100, BOW: 90, EMBER_STAFF: 125, TIDE_STAFF: 80, MOSS_STAFF: 70}  # percent of what a wand would do


def swung(life: Life, force: int, stab: bool = False, flow: int = 0) -> tuple[tuple[int, int, int, int], int]:
    """What a swing of so much force does with what they hold: the parts its weapon has in it, by kind of energy, and the harm of all of them, in 64ths of a point."""
    parts = mods.honed(life, MELEE[life.held].damage * worth(life, life.held) // 100, FORCE)
    blow = max(sum(parts), 1) * (STAB if stab and life.held != WAR_HAMMER else 128 + force * 5 // 4) // 256  # a hammer has no point
    return parts, (blow * (20 + life.able("attacking")) * (20 + skills.level(life, skills.PREDATION)) * (20 + 3 * flow)
                   * life.kind.strength // 800_000) * (injuries.WEAK if life.arm else 100) // 100


def shot(life: Life, power: int) -> int:
    """And what they let fly does to whatever is in the middle of it."""
    kind = life.held
    hurt = (LEAST_HURT + (MOST_HURT - LEAST_HURT) * power // 256) * SHARE[kind] // 100 * (20 + life.able("ranging" if kind == BOW else "magics")) // 20
    return sum(mods.honed(life, hurt * worth(life, kind) // 100, ENERGY.get(kind, HEAT)))
