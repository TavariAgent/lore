"""Totems: something of one's own spirit, set up in a place. They ask for Wisdom and mana, each player has one at a time, and it stands for ten minutes.

- a **ward** takes a fifth off every blow near it, for anyone, asleep or awake. Whoever leaves at rest beside theirs has a larger shield, and it stays for a day.
- a **hearth** gives health and stamina back, slowly, to whoever is near.
- a **watch** gives light, and what hunts notices whoever is near only from half as far.

They are pieces that pass (`works.PASSING`), so anyone can break one. How they are set up is in crafts.py, and when they go in confirm.py.
"""

from typing import TYPE_CHECKING, Final

from .life import POINT
from .planet import apart
from .ring import STEPS_PER_M
from .works import BY_NAME

if TYPE_CHECKING:
    from .body import Body
    from .ground import Ground

WARD, HEARTH, WATCH = (BY_NAME[name] for name in ("ward totem", "hearth totem", "watch totem"))
TOTEMS: Final = (WARD, HEARTH, WATCH)
MANA: Final = 30 * POINT
REACH: Final = 8 * STEPS_PER_M
STANDS: Final = 600  # seconds
KEPT: Final = 86400  # and so many beside its owner, if they left at rest
WARDS: Final = 20  # percent of a blow
WARMS: Final = 1 * POINT  # health a second, and twice that of stamina


def near(ground: "Ground", body: "Body", kind: int) -> bool:
    """Does one of this kind stand in reach?"""
    return any(work.kind == kind and max(map(abs, (*apart(body.x, body.y, work.x, work.y), work.z - body.z))) <= REACH
               for work in ground.works.near(body.x, body.y, REACH))
