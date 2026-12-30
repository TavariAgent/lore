"""What raises a skill for a while: draughts, and a clear head.

A **draught** raises a few skills that belong together, by `MORE` levels for `LASTS` seconds. Only the last one works, so one chooses what for.

**Focus** makes wise. The fuller it is, the more of Wisdom one has, up to `CLEAR` percent on top, and it lasts until it is spent. So whoever plays
the meditation game before a hard place has more mana in it.

What gear adds is in mods.py, and `Life.able` puts all of it together.
"""

from typing import TYPE_CHECKING, Final

from .things import FORGE_DRAUGHT, HUNT_DRAUGHT, MIND_DRAUGHT, WAR_DRAUGHT, WORK_DRAUGHT

if TYPE_CHECKING:
    from .life import Life

RAISES: Final = {
    WAR_DRAUGHT: ("attacking", "defending"), HUNT_DRAUGHT: ("ranging", "trapping"), MIND_DRAUGHT: ("magics", "meditation"),
    WORK_DRAUGHT: ("gathering", "woodcutting", "mining"), FORGE_DRAUGHT: ("smithing", "crafting")}
MORE: Final = 6  # levels
LASTS: Final = 900  # seconds
CLEAR: Final = 50  # percent


def left(life: "Life") -> int:
    """For how many seconds it still works."""
    return max(life.tonic_to - life.lived, 0) if life.tonic else 0


def gives(life: "Life", attribute: str) -> int:
    return MORE if left(life) and attribute in RAISES[life.tonic] else 0


def clarity(life: "Life") -> int:
    """Percent that a clear head adds to Wisdom."""
    from .bars import most_focus  # bars read skills, which read lives
    most = most_focus(life) if life.focus else 0
    return min(CLEAR * life.focus // most, CLEAR) if most else 0
